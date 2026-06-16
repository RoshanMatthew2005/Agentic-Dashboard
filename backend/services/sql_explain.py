"""Pre-execution SQL validation via EXPLAIN (no data read)."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime
from typing import Any

import asyncpg
import structlog

from backend.config import settings

logger = structlog.get_logger()

_DB_URL_MAP: dict[str, str] = {
    "leads": "leads_db_url",
    "operations": "operations_db_url",
    "risk": "risk_db_url",
    "audit": "audit_db_url",
}


def _get_db_url(db_name: str) -> str:
    attr = _DB_URL_MAP.get(db_name)
    if not attr:
        raise ValueError(f"Unknown database: {db_name}")
    url = getattr(settings, attr)
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _coerce_param(value: Any) -> Any:
    """Match executor behavior so EXPLAIN uses the same types as execution."""
    if isinstance(value, str):
        try:
            return datetime.strptime(value, "%Y-%m-%d").date()
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    return value


def _coerce_params(params: list[Any]) -> list[Any]:
    return [_coerce_param(p) for p in params]


def _sql_starts_with_select_or_with(sql: str) -> bool:
    s = sql.strip()
    if not s:
        return False
    # Strip leading comments (validator blocks comments; LLM might still emit)
    head = re.sub(r"^\s*(--[^\n]*\n|/\*.*?\*/\s*)+", "", s, flags=re.DOTALL).strip()
    low = head.lower()
    return low.startswith("select") or low.startswith("with")


async def explain_check_sql(db: str, sql: str, params: list[Any]) -> tuple[bool, str | None]:
    """
    Run EXPLAIN (FORMAT JSON) to validate SQL against the live catalog.

    Returns:
        (True, None) on success, or if validation is skipped (connect failure).
        (False, error_message) when PostgreSQL rejects the statement.
    """
    if not _sql_starts_with_select_or_with(sql):
        return False, "SQL must be a single SELECT or WITH statement"

    try:
        dsn = _get_db_url(db)
    except ValueError as e:
        return False, str(e)

    try:
        conn = await asyncio.wait_for(asyncpg.connect(dsn, timeout=5), timeout=6)
    except Exception as e:
        logger.warning("explain_connect_failed", db=db, error=str(e))
        return True, None

    try:
        coerced = _coerce_params(list(params))
        await asyncio.wait_for(
            conn.fetch(f"EXPLAIN (FORMAT JSON) {sql}", *coerced),
            timeout=10,
        )
        return True, None
    except Exception as e:
        return False, str(e)
    finally:
        await conn.close()
