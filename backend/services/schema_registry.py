"""Schema registry: dynamic schema discovery, join hints, and live introspection.

Entity-to-table resolution is handled by the LLM-powered Agent 03.
This module provides:
- discover_all_schemas(): auto-discover tables, columns, FKs, sample values at startup
- get_table_schema(): fetch single table metadata (cached)
- get_discovered_schema_text(): formatted schema text for LLM prompts
- get_discovered_nlu_hints(): table/column names for NLU entity extraction
- get_discovered_join_hints(): auto-discovered foreign key relationships
"""

import json
from typing import Any

import asyncpg
import structlog

from backend.config import settings
from backend.models.query_plan import TableSchema
from backend.services.cache import cache_get, cache_set

logger = structlog.get_logger()


# ---------------------------------------------------------------------------
# Module-level state — populated by discover_all_schemas() at startup
# ---------------------------------------------------------------------------

_discovered_schemas: dict[str, dict[str, TableSchema]] = {}
# { "leads": {"leads": TableSchema(...), "lead_interactions": TableSchema(...)}, ... }

_discovered_join_hints: list[dict] = []
# Auto-discovered from foreign keys

_discovered_sample_values: dict[str, dict[str, dict[str, list]]] = {}
# { "leads": {"leads": {"status": ["new","contacted",...], "source": [...]}} }

_schema_text_cache: str = ""
_nlu_hints_cache: dict[str, Any] = {}


# ---------------------------------------------------------------------------
# Database URL helpers
# ---------------------------------------------------------------------------

def _get_all_db_configs() -> list[dict[str, str]]:
    """Return all configured database name→URL pairs."""
    return [
        {"name": "leads", "url": settings.leads_db_url},
        {"name": "operations", "url": settings.operations_db_url},
        {"name": "risk", "url": settings.risk_db_url},
        {"name": "audit", "url": settings.audit_db_url},
    ]


def _to_asyncpg_url(url: str) -> str:
    """Convert SQLAlchemy-style URL to plain asyncpg-compatible URL."""
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _canonical_db_keys() -> frozenset[str]:
    """Names from settings (same keys used by asyncpg URL map)."""
    return frozenset(cfg["name"] for cfg in _get_all_db_configs())


def normalize_db_key(db: str | None) -> str:
    """
    Map LLM or human aliases to the canonical database key used in code.

    Examples: leads_db -> leads, Leads -> leads, operations_db -> operations.
    Unknown strings are lowercased and returned as-is.
    """
    if not db or not isinstance(db, str):
        return ""
    keys = _canonical_db_keys()
    s = db.strip().lower().replace(" ", "_")
    if s in keys:
        return s
    # Common LLM mistake: suffix from connection labels (leads_db, etc.)
    if s.endswith("_db"):
        base = s[:-3]
        if base in keys:
            return base
    # Explicit aliases when base name differs from label
    alias_map = {f"{k}_db": k for k in keys}
    if s in alias_map:
        return alias_map[s]
    return s


_DB_URLS: dict[str, str] = {}


def _get_db_url(db: str) -> str:
    """Get the asyncpg-compatible connection URL for a database."""
    if not _DB_URLS:
        for cfg in _get_all_db_configs():
            _DB_URLS[cfg["name"]] = _to_asyncpg_url(cfg["url"])
    return _DB_URLS[db]


# ---------------------------------------------------------------------------
# Schema discovery (called once at startup)
# ---------------------------------------------------------------------------

_SKIP_TABLES = {"alembic_version"}
_MAX_DISTINCT_VALUES = 50   # Only sample columns with <= this many distinct values
_LOW_CARDINALITY_THRESHOLD = 30  # Columns with <= this many distinct values get sampled


async def _discover_db(db_name: str, dsn: str) -> tuple[
    dict[str, TableSchema],
    list[dict],
    dict[str, dict[str, list]],
]:
    """
    Discover all tables, columns, foreign keys, and sample values for one database.

    Returns:
        (table_schemas, join_hints, sample_values)
    """
    conn = await asyncpg.connect(dsn, timeout=15)
    try:
        # 1. Discover tables
        table_rows = await conn.fetch("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
            ORDER BY table_name
        """)
        table_names = [
            r["table_name"] for r in table_rows
            if r["table_name"] not in _SKIP_TABLES
        ]

        # 2. Discover columns per table
        table_schemas: dict[str, TableSchema] = {}
        for table in table_names:
            col_rows = await conn.fetch("""
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_name = $1
                ORDER BY ordinal_position
            """, table)
            columns = [
                {
                    "name": r["column_name"],
                    "type": r["data_type"],
                    "nullable": str(r["is_nullable"] == "YES").lower(),
                }
                for r in col_rows
            ]

            row_estimate = await conn.fetchval(
                "SELECT reltuples::bigint FROM pg_class WHERE relname = $1",
                table,
            )
            row_estimate = int(row_estimate) if row_estimate and row_estimate > 0 else 0

            table_schemas[table] = TableSchema(
                db=db_name, table=table, columns=columns, row_estimate=row_estimate,
            )

        # 3. Discover foreign keys → join hints
        fk_rows = await conn.fetch("""
            SELECT
                tc.table_name AS from_table,
                kcu.column_name AS from_column,
                ccu.table_name AS to_table,
                ccu.column_name AS to_column
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
                ON tc.constraint_name = kcu.constraint_name
                AND tc.table_schema = kcu.table_schema
            JOIN information_schema.constraint_column_usage ccu
                ON ccu.constraint_name = tc.constraint_name
                AND ccu.table_schema = tc.table_schema
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_schema = 'public'
        """)

        join_hints = []
        for fk in fk_rows:
            from_t = fk["from_table"]
            to_t = fk["to_table"]
            from_c = fk["from_column"]
            to_c = fk["to_column"]
            if from_t not in _SKIP_TABLES and to_t not in _SKIP_TABLES:
                join_hints.append({
                    "db": db_name,
                    "tables": [to_t, from_t],
                    "on": f"{to_t}.{to_c} = {from_t}.{from_c}",
                    "type": "LEFT JOIN",
                })

        # 4. Sample distinct values for low-cardinality columns
        sample_values: dict[str, dict[str, list]] = {}
        for table in table_names:
            sample_values[table] = {}
            for col_meta in table_schemas[table].columns:
                col_name = col_meta["name"]
                col_type = col_meta["type"]

                # Only sample text/varchar columns and small integer columns
                if col_type not in (
                    "character varying", "text", "USER-DEFINED",
                    "integer", "smallint",
                ):
                    continue

                # Skip known high-cardinality columns
                if col_name in ("id", "phone", "email", "notes", "password_hash",
                                "applicant_name", "lead_id", "application_id",
                                "run_id", "session_id", "ip_address",
                                "input_summary", "output_summary", "error_message",
                                "user_prompt"):
                    continue

                try:
                    distinct_count = await conn.fetchval(
                        f'SELECT COUNT(DISTINCT "{col_name}") FROM "{table}"'
                    )
                    if distinct_count and 1 < distinct_count <= _LOW_CARDINALITY_THRESHOLD:
                        rows = await conn.fetch(
                            f'SELECT DISTINCT "{col_name}" FROM "{table}" '
                            f'WHERE "{col_name}" IS NOT NULL '
                            f'ORDER BY "{col_name}" LIMIT {_MAX_DISTINCT_VALUES}'
                        )
                        values = [str(r[col_name]) for r in rows]
                        if values:
                            sample_values[table][col_name] = values
                except Exception:
                    pass  # Skip columns that error (e.g., JSONB)

        return table_schemas, join_hints, sample_values

    finally:
        await conn.close()


async def discover_all_schemas() -> None:
    """
    Discover schemas for ALL configured databases. Call once at startup.

    Populates module-level _discovered_schemas, _discovered_join_hints,
    _discovered_sample_values, and builds the cached text representations.
    """
    global _discovered_schemas, _discovered_join_hints, _discovered_sample_values
    global _schema_text_cache, _nlu_hints_cache

    all_schemas: dict[str, dict[str, TableSchema]] = {}
    all_hints: list[dict] = []
    all_samples: dict[str, dict[str, dict[str, list]]] = {}

    for cfg in _get_all_db_configs():
        db_name = cfg["name"]
        dsn = _to_asyncpg_url(cfg["url"])
        try:
            schemas, hints, samples = await _discover_db(db_name, dsn)
            all_schemas[db_name] = schemas
            all_hints.extend(hints)
            all_samples[db_name] = samples

            table_count = len(schemas)
            col_count = sum(len(ts.columns) for ts in schemas.values())
            hint_count = len(hints)
            sample_count = sum(
                len(cols) for cols in samples.values()
            )
            logger.info(
                "schema_discovered",
                db=db_name,
                tables=table_count,
                columns=col_count,
                foreign_keys=hint_count,
                sampled_columns=sample_count,
            )
        except Exception as e:
            logger.error("schema_discovery_failed", db=db_name, error=str(e))

    _discovered_schemas = all_schemas
    _discovered_join_hints = all_hints
    _discovered_sample_values = all_samples

    # Build cached text representations
    _schema_text_cache = _build_schema_text()
    _nlu_hints_cache = _build_nlu_hints()

    total_tables = sum(len(db) for db in all_schemas.values())
    logger.info(
        "schema_discovery_complete",
        databases=len(all_schemas),
        total_tables=total_tables,
        total_join_hints=len(all_hints),
    )


# ---------------------------------------------------------------------------
# Text builders (cached after discovery)
# ---------------------------------------------------------------------------

def _build_schema_text() -> str:
    """Build the full schema text for injection into LLM prompts."""
    lines = []
    keys = ", ".join(f'`"{k}"`' for k in sorted(_canonical_db_keys()))
    lines.append("### Canonical `db` values for JSON output (use EXACTLY one of these strings)")
    lines.append(f"- Allowed: {keys}")
    lines.append("- Do NOT use suffixes like `_db` or connection URL hostnames as `db`.")
    lines.append("")

    for db_name, tables in _discovered_schemas.items():
        lines.append(f'### Database: db="{db_name}"')

        for table_name, ts in tables.items():
            col_parts = []
            for c in ts.columns:
                col_parts.append(f"{c['name']} ({c['type']})")
            cols_str = ", ".join(col_parts)
            lines.append(f"- **{table_name}** (~{ts.row_estimate} rows): {cols_str}")

            # Add sample values for this table
            samples = _discovered_sample_values.get(db_name, {}).get(table_name, {})
            if samples:
                for col, vals in samples.items():
                    lines.append(f"  - `{col}` values: {', '.join(vals)}")

        lines.append("")

    # Join relationships
    if _discovered_join_hints:
        lines.append("### Foreign Key Relationships (same-database JOINs)")
        for hint in _discovered_join_hints:
            lines.append(
                f"- {hint['db']}: {hint['tables'][0]} {hint['type']} "
                f"{hint['tables'][1]} ON {hint['on']}"
            )
        lines.append("")

    # Cross-database logical links (these need to be manually defined or
    # derived from naming conventions)
    cross_db = _detect_cross_db_links()
    if cross_db:
        lines.append("### Cross-Database Logical Links (NOT SQL JOINs — require app-level merge)")
        for link in cross_db:
            lines.append(f"- {link}")
        lines.append("")

    return "\n".join(lines)


def _detect_cross_db_links() -> list[str]:
    """
    Detect potential cross-database links by finding columns with the same name
    across different databases (e.g., lead_id in both leads and operations).
    """
    # Build column→(db, table) index
    col_locations: dict[str, list[tuple[str, str]]] = {}
    for db_name, tables in _discovered_schemas.items():
        for table_name, ts in tables.items():
            for col in ts.columns:
                col_name = col["name"]
                # Only consider potential FK columns (ending in _id or named like known keys)
                if col_name.endswith("_id") or col_name in ("lead_id", "application_id", "run_id", "session_id", "user_id"):
                    col_locations.setdefault(col_name, []).append((db_name, table_name))

    links = []
    for col_name, locations in col_locations.items():
        # Only report if column appears in 2+ different databases
        dbs = set(loc[0] for loc in locations)
        if len(dbs) >= 2:
            parts = [f"{db}.{table}.{col_name}" for db, table in locations]
            links.append(" ↔ ".join(parts))

    return links


def _build_nlu_hints() -> dict[str, Any]:
    """
    Build entity hints for the NLU prompt from discovered schema.

    Returns dict with:
        - objects: list of table names (for object entities)
        - dimensions: list of columns that look like grouping fields
        - metrics: list of columns that look like numeric metrics
    """
    objects = set()
    dimensions = set()
    metrics = set()

    _DIMENSION_TYPES = {"character varying", "text", "USER-DEFINED"}
    _METRIC_TYPES = {"integer", "smallint", "bigint", "numeric", "real",
                     "double precision", "decimal"}
    _SKIP_COLS = {"id", "phone", "email", "notes", "password_hash",
                  "applicant_name", "lead_id", "application_id", "run_id",
                  "session_id", "ip_address", "input_summary", "output_summary",
                  "error_message", "user_prompt", "full_name", "username"}

    for db_name, tables in _discovered_schemas.items():
        for table_name, ts in tables.items():
            # Table names are objects
            objects.add(table_name)
            # Also add space-separated version
            objects.add(table_name.replace("_", " "))

            for col in ts.columns:
                col_name = col["name"]
                col_type = col["type"]

                if col_name in _SKIP_COLS:
                    continue

                # Columns ending in _id, _type, _category, _status are dimensions
                if (col_name.endswith("_id") or col_name.endswith("_type")
                        or col_name.endswith("_category") or col_name.endswith("_status")
                        or col_name in ("status", "source", "method", "outcome",
                                        "type", "recommendation", "model_version",
                                        "severity", "event_type", "role")):
                    dimensions.add(col_name)
                    dimensions.add(col_name.replace("_", " "))
                elif col_type in _METRIC_TYPES and not col_name.endswith("_id"):
                    metrics.add(col_name)
                    metrics.add(col_name.replace("_", " "))

    return {
        "objects": sorted(objects),
        "dimensions": sorted(dimensions),
        "metrics": sorted(metrics),
    }


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def get_discovered_schema_text() -> str:
    """Return the full discovered schema as formatted text for LLM prompts."""
    return _schema_text_cache


def get_discovered_join_hints() -> list[dict]:
    """Return all auto-discovered join hints."""
    return list(_discovered_join_hints)


def get_discovered_nlu_hints() -> dict[str, Any]:
    """Return entity hints for the NLU prompt."""
    return dict(_nlu_hints_cache)


def get_discovered_schemas() -> dict[str, dict[str, TableSchema]]:
    """Return the full discovered schema dict."""
    return _discovered_schemas


def get_discovered_sample_values() -> dict[str, dict[str, dict[str, list]]]:
    """Return the discovered sample values dict."""
    return _discovered_sample_values


def get_table_columns(db: str, table: str) -> set[str]:
    """Return column names for a discovered table. Empty set if unknown."""
    schemas = _discovered_schemas.get(db, {})
    ts = schemas.get(table)
    return {c["name"] for c in ts.columns} if ts else set()


def get_sample_values_for_table(db: str, table: str) -> dict[str, list]:
    """Return sample values for a discovered table's low-cardinality columns."""
    return _discovered_sample_values.get(db, {}).get(table, {})


async def get_table_schema(db: str, table: str) -> TableSchema:
    """
    Get schema for a specific table. Uses discovery cache first, falls back to live fetch.
    """
    # Check discovery cache first
    if db in _discovered_schemas and table in _discovered_schemas[db]:
        return _discovered_schemas[db][table]

    # Fall back to live fetch with Redis cache
    cache_key = f"schema:{db}:{table}"
    cached = await cache_get(cache_key)
    if cached:
        try:
            data = json.loads(cached)
            return TableSchema(**data)
        except Exception:
            pass

    dsn = _get_db_url(db)
    conn = await asyncpg.connect(dsn, timeout=10)
    try:
        rows = await conn.fetch("""
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_name = $1
            ORDER BY ordinal_position
        """, table)
        columns = [
            {
                "name": r["column_name"],
                "type": r["data_type"],
                "nullable": str(r["is_nullable"] == "YES").lower(),
            }
            for r in rows
        ]
        row_estimate_result = await conn.fetchval(
            "SELECT reltuples::bigint FROM pg_class WHERE relname = $1", table,
        )
        row_estimate = int(row_estimate_result) if row_estimate_result and row_estimate_result > 0 else 0
    finally:
        await conn.close()

    schema = TableSchema(db=db, table=table, columns=columns, row_estimate=row_estimate)
    await cache_set(cache_key, schema.model_dump_json(), ttl=settings.schema_cache_ttl_seconds)
    return schema
