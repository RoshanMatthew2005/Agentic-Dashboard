"""Agent 07: DB Executor — route queries to correct engines, execute with parallelism and caching."""

import asyncio
import json
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import asyncpg
import structlog

from backend.config import settings
from backend.models.sql import QueryResult, ValidatedQuery
from backend.models.state import LoanState
from backend.services.cache import cache_get, cache_set, query_cache_key

logger = structlog.get_logger()


# Map DB names to their connection URL settings attribute names
_DB_URL_MAP: dict[str, str] = {
    "leads": "leads_db_url",
    "operations": "operations_db_url",
    "risk": "risk_db_url",
    "audit": "audit_db_url",
}

# Per-query timeout in seconds
_QUERY_TIMEOUT_SECONDS = 30


def _get_db_url(db_name: str) -> str:
    """
    Get asyncpg-compatible connection URL for a database.

    Converts SQLAlchemy-style URL (postgresql+asyncpg://) to
    plain asyncpg-style URL (postgresql://).
    """
    attr = _DB_URL_MAP.get(db_name)
    if not attr:
        raise ValueError(f"Unknown database: {db_name}")
    url = getattr(settings, attr)
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _serialize_value(value: Any) -> Any:
    """Convert non-JSON-serializable values to JSON-safe types."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    """Convert a row dict so all values are JSON-serializable."""
    return {k: _serialize_value(v) for k, v in row.items()}


def _coerce_param(value: Any) -> Any:
    """
    Coerce a query parameter to a type asyncpg accepts.

    asyncpg requires datetime.date / datetime.datetime objects for date
    columns — it rejects plain ISO-format strings like '2023-07-01'.
    This converts such strings while leaving all other types unchanged.
    """
    if isinstance(value, str):
        # Try YYYY-MM-DD date first, then full ISO datetime
        for fmt, converter in [
            ("%Y-%m-%d", lambda s: datetime.strptime(s, "%Y-%m-%d").date()),
            (None,       lambda s: datetime.fromisoformat(s)),
        ]:
            try:
                return converter(value)
            except ValueError:
                continue
    return value


def _coerce_params(params: list) -> list:
    """Apply _coerce_param to every element in a params list."""
    return [_coerce_param(p) for p in params]


async def _execute_single(query: ValidatedQuery) -> QueryResult:
    """
    Execute a single validated query against its target database.

    Checks Redis cache first. On miss, connects via asyncpg, executes
    with a 30-second timeout, caches the result, and returns.

    On any error (timeout, connection failure, SQL error), returns an
    empty QueryResult instead of raising — the pipeline continues with
    partial results.
    """
    # --- Check cache ---
    cache_key = query_cache_key(query.sql, query.params, db=query.db)
    cached = await cache_get(cache_key)
    if cached is not None:
        try:
            data = json.loads(cached)
            logger.info(
                "query_cache_hit",
                subquery_id=query.subquery_id,
                db=query.db,
            )
            return QueryResult(
                subquery_id=query.subquery_id,
                db=query.db,
                columns=data["columns"],
                rows=data["rows"],
                row_count=data["row_count"],
                execution_time_ms=0,
                from_cache=True,
            )
        except (json.JSONDecodeError, KeyError):
            logger.warning(
                "query_cache_corrupt",
                subquery_id=query.subquery_id,
            )

    # --- Execute query ---
    start_time = time.monotonic()
    dsn = _get_db_url(query.db)

    try:
        conn = await asyncio.wait_for(
            asyncpg.connect(dsn),
            timeout=_QUERY_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        duration = int((time.monotonic() - start_time) * 1000)
        logger.error(
            "query_connect_timeout",
            subquery_id=query.subquery_id,
            db=query.db,
            timeout_seconds=_QUERY_TIMEOUT_SECONDS,
        )
        return QueryResult(
            subquery_id=query.subquery_id,
            db=query.db,
            columns=query.expected_columns,
            rows=[],
            row_count=0,
            execution_time_ms=duration,
        )
    except Exception as e:
        duration = int((time.monotonic() - start_time) * 1000)
        logger.error(
            "query_connect_failed",
            subquery_id=query.subquery_id,
            db=query.db,
            error=str(e),
        )
        return QueryResult(
            subquery_id=query.subquery_id,
            db=query.db,
            columns=query.expected_columns,
            rows=[],
            row_count=0,
            execution_time_ms=duration,
        )

    try:
        coerced = _coerce_params(query.params)
        try:
            records = await asyncio.wait_for(
                conn.fetch(query.sql, *coerced),
                timeout=_QUERY_TIMEOUT_SECONDS,
            )
        except (asyncpg.exceptions.DataError, asyncpg.exceptions.InvalidTextRepresentationError):
            # Coercion may have converted a VARCHAR param to date — retry raw
            logger.warning(
                "query_coercion_retry",
                subquery_id=query.subquery_id,
                db=query.db,
            )
            records = await asyncio.wait_for(
                conn.fetch(query.sql, *query.params),
                timeout=_QUERY_TIMEOUT_SECONDS,
            )
        duration = int((time.monotonic() - start_time) * 1000)

        # Convert asyncpg Records to serializable dicts
        if records:
            columns = list(records[0].keys())
            rows = [_serialize_row(dict(r)) for r in records]
        else:
            columns = query.expected_columns
            rows = []

        result = QueryResult(
            subquery_id=query.subquery_id,
            db=query.db,
            columns=columns,
            rows=rows,
            row_count=len(rows),
            execution_time_ms=duration,
        )

        # --- Cache result ---
        try:
            cache_data = json.dumps({
                "columns": result.columns,
                "rows": result.rows,
                "row_count": result.row_count,
            })
            await cache_set(cache_key, cache_data)
        except Exception as e:
            logger.warning(
                "query_cache_store_failed",
                subquery_id=query.subquery_id,
                error=str(e),
            )

        logger.info(
            "query_executed",
            subquery_id=query.subquery_id,
            db=query.db,
            row_count=result.row_count,
            duration_ms=duration,
        )

        return result

    except asyncio.TimeoutError:
        duration = int((time.monotonic() - start_time) * 1000)
        logger.error(
            "query_timeout",
            subquery_id=query.subquery_id,
            db=query.db,
            timeout_seconds=_QUERY_TIMEOUT_SECONDS,
        )
        return QueryResult(
            subquery_id=query.subquery_id,
            db=query.db,
            columns=query.expected_columns,
            rows=[],
            row_count=0,
            execution_time_ms=duration,
        )

    except Exception as e:
        duration = int((time.monotonic() - start_time) * 1000)
        logger.error(
            "query_execution_failed",
            subquery_id=query.subquery_id,
            db=query.db,
            error=str(e),
        )
        return QueryResult(
            subquery_id=query.subquery_id,
            db=query.db,
            columns=query.expected_columns,
            rows=[],
            row_count=0,
            execution_time_ms=duration,
        )

    finally:
        await conn.close()


class ExecutorAgent:
    """Execute validated SQL against correct databases with parallelism and caching."""

    async def run(self, state: LoanState) -> LoanState:
        """
        Execute all validated queries respecting parallel groups and dependencies.

        Groups queries by parallel_group from the execution plan.
        Groups execute sequentially in ascending order (0, 1, 2, ...).
        Queries within the same group execute concurrently via asyncio.gather().

        Args:
            state: Pipeline state with validated_sql and query_plan populated.

        Returns:
            Updated state with raw_results populated.
        """
        if not state.validated_sql:
            logger.warning("executor_no_queries")
            state.raw_results = []
            return state

        # Build parallel group mapping from query_plan
        group_map: dict[str, int] = {}
        if state.query_plan:
            for sq in state.query_plan.subqueries:
                group_map[sq.id] = sq.parallel_group

        # Group validated queries by parallel_group
        groups: dict[int, list[ValidatedQuery]] = {}
        for vq in state.validated_sql:
            group_id = group_map.get(vq.subquery_id, 0)
            groups.setdefault(group_id, []).append(vq)

        all_results: list[QueryResult] = []

        # Execute groups in ascending order — group 0 first, then 1, etc.
        for group_id in sorted(groups.keys()):
            group_queries = groups[group_id]

            if len(group_queries) == 1:
                # Single query in group — execute directly
                result = await _execute_single(group_queries[0])
                all_results.append(result)
            else:
                # Multiple queries in group — execute in parallel
                tasks = [_execute_single(q) for q in group_queries]
                results = await asyncio.gather(
                    *tasks, return_exceptions=True
                )

                for i, result in enumerate(results):
                    if isinstance(result, Exception):
                        logger.error(
                            "query_gather_exception",
                            subquery_id=group_queries[i].subquery_id,
                            db=group_queries[i].db,
                            error=str(result),
                        )
                        all_results.append(
                            QueryResult(
                                subquery_id=group_queries[i].subquery_id,
                                db=group_queries[i].db,
                                columns=group_queries[i].expected_columns,
                                rows=[],
                                row_count=0,
                                execution_time_ms=0,
                            )
                        )
                    else:
                        all_results.append(result)

        state.raw_results = all_results

        total_rows = sum(r.row_count for r in all_results)
        cached_count = sum(1 for r in all_results if r.from_cache)
        total_time = sum(r.execution_time_ms for r in all_results)

        logger.info(
            "execution_complete",
            query_count=len(all_results),
            total_rows=total_rows,
            cached_count=cached_count,
            total_execution_ms=total_time,
            parallel_groups=sorted(groups.keys()),
        )

        return state


# Module-level convenience for flow integration
_agent = ExecutorAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Executor agent."""
    return await _agent.run(state)
