"""Intent-aware SQL template builder for deterministic fallback queries.

Pure Python — no LLM, no DB. Builds parameterized PostgreSQL from a SubquerySpec
using structural skeletons for each of the 7 intents.
"""

from __future__ import annotations

import re
from typing import Any

from backend.models.query_plan import SubquerySpec
from backend.models.sql import GeneratedQuery
from backend.models.state import LoanState
from backend.agents.a05_sql_gen import (
    _safe_ident,
    _time_column_for_table,
    _effective_intent,
    _known_columns_lower,
    _spec_is_row_level,
)

_AVG_HINTS = frozenset({
    "score", "rate", "ratio", "average", "avg", "percentage", "pct",
    "days", "duration", "time", "months", "tenure",
})

_SUM_HINTS = frozenset({
    "amount", "total", "sum", "disbursed", "outstanding", "recovery",
    "exposure", "provision", "npa_amount",
})


def _resolve_agg(metric: str, known_cols: frozenset[str]) -> tuple[str, str]:
    """Return (sql_expression, alias) for a metric string.

    Rules:
      - "*" or "count" → COUNT(*) AS count
      - column name matching _AVG_HINTS → AVG(col) AS avg_{col}
      - column name matching _SUM_HINTS → SUM(col) AS total_{col}
      - anything else in known_cols → SUM(col) AS total_{col}
      - unknown → COUNT(*) AS count
    """
    m = metric.strip().lower()
    if m in ("*", "count", "count(*)"):
        return "COUNT(*)", "count"

    if m in known_cols:
        if any(h in m for h in _AVG_HINTS):
            return f"COALESCE(AVG({m}), 0)", f"avg_{m}"
        if any(h in m for h in _SUM_HINTS):
            return f"COALESCE(SUM({m}), 0)", f"total_{m}"
        return f"COALESCE(SUM({m}), 0)", f"total_{m}"

    return "COUNT(*)", "count"


def _build_where_clause(
    spec: SubquerySpec,
    *,
    include_temporal: bool = True,
    time_col: str = "created_at",
    start_param_index: int = 1,
) -> tuple[str, list[Any], int]:
    """Build a WHERE clause from spec.temporal + spec.filters.

    Returns (clause_with_WHERE_prefix_or_empty, params, next_param_index).
    """
    conditions: list[str] = []
    params: list[Any] = []
    idx = start_param_index

    if include_temporal and spec.temporal and isinstance(spec.temporal, dict):
        start = spec.temporal.get("start")
        end = spec.temporal.get("end")
        if start and end:
            conditions.append(f"{time_col} >= ${idx}")
            params.append(start)
            idx += 1
            conditions.append(f"{time_col} < ${idx}")
            params.append(end)
            idx += 1

    for f in spec.filters or []:
        field = f.get("field", "")
        value = f.get("value", "")
        op = f.get("operator", "=")
        if not field or not _safe_ident(field):
            continue
        if op == "in" and isinstance(value, list):
            conditions.append(f"{field} = ANY(${idx})")
            params.append(value)
        else:
            conditions.append(f"{field} {op} ${idx}")
            params.append(value)
        idx += 1

    if not conditions:
        return "", params, idx
    return " WHERE " + " AND ".join(conditions), params, idx


def _build_trend(
    spec: SubquerySpec,
    table: str,
    time_col: str,
    known_cols: frozenset[str],
) -> GeneratedQuery:
    grain = "month"
    if spec.temporal and isinstance(spec.temporal, dict):
        grain = spec.temporal.get("granularity", "month") or "month"

    metric_col = "count"
    agg_expr = "COUNT(*)"
    alias = "count"
    if spec.metrics and spec.metrics[0] not in ("*", "count", "count(*)"):
        agg_expr, alias = _resolve_agg(spec.metrics[0], known_cols)
        metric_col = alias

    where, params, _ = _build_where_clause(
        spec, include_temporal=True, time_col=time_col
    )

    sql = (
        f"SELECT DATE_TRUNC('{grain}', {time_col}) AS period, "
        f"{agg_expr} AS {alias} "
        f"FROM {table}{where} "
        f"GROUP BY period ORDER BY period ASC"
    )
    return GeneratedQuery(
        subquery_id=spec.id,
        db=spec.db or "operations",
        sql=sql,
        params=params,
        expected_columns=["period", metric_col],
    )


def _build_ranking_grouped(
    spec: SubquerySpec,
    table: str,
    known_cols: frozenset[str],
    time_col: str,
) -> GeneratedQuery:
    group_col = spec.group_by[0] if spec.group_by else "id"
    if not _safe_ident(group_col):
        group_col = "id"

    limit = int(spec.limit) if spec.limit is not None else 10
    limit = max(1, min(limit, 10_000))

    agg_expr = "COUNT(*)"
    alias = "count"
    if spec.metrics and spec.metrics[0] not in ("*", "count", "count(*)"):
        agg_expr, alias = _resolve_agg(spec.metrics[0], known_cols)

    where, params, _ = _build_where_clause(
        spec, include_temporal=True, time_col=time_col
    )

    sql = (
        f"SELECT {group_col}, {agg_expr} AS {alias} "
        f"FROM {table}{where} "
        f"GROUP BY {group_col} ORDER BY {alias} DESC LIMIT {limit}"
    )
    return GeneratedQuery(
        subquery_id=spec.id,
        db=spec.db or "operations",
        sql=sql,
        params=params,
        expected_columns=[group_col, alias],
    )


def _build_ranking_row_level(
    spec: SubquerySpec,
    table: str,
    known_cols: frozenset[str],
    time_col: str,
) -> GeneratedQuery:
    limit = int(spec.limit) if spec.limit is not None else 25
    limit = max(1, min(limit, 10_000))

    order_col = spec.order_by or "id"
    if not _safe_ident(order_col.split()[0]):
        order_col = "id"
    if " " not in order_col:
        order_col = f"{order_col} DESC"

    where, params, _ = _build_where_clause(
        spec, include_temporal=True, time_col=time_col
    )

    sql = f"SELECT * FROM {table}{where} ORDER BY {order_col} LIMIT {limit}"
    return GeneratedQuery(
        subquery_id=spec.id,
        db=spec.db or "operations",
        sql=sql,
        params=params,
        expected_columns=["*"],
    )


def _build_distribution(
    spec: SubquerySpec,
    table: str,
    known_cols: frozenset[str],
    time_col: str,
) -> GeneratedQuery:
    dim_col = spec.group_by[0] if spec.group_by else None
    if not dim_col or not _safe_ident(dim_col):
        for col in sorted(known_cols):
            if col not in ("id", "created_at", "updated_at"):
                dim_col = col
                break
        if not dim_col:
            dim_col = "id"

    where, params, _ = _build_where_clause(
        spec, include_temporal=True, time_col=time_col
    )

    sql = (
        f"SELECT {dim_col}, COUNT(*) AS count "
        f"FROM {table}{where} "
        f"GROUP BY {dim_col} ORDER BY count DESC"
    )
    return GeneratedQuery(
        subquery_id=spec.id,
        db=spec.db or "operations",
        sql=sql,
        params=params,
        expected_columns=[dim_col, "count"],
    )


def _build_comparison(
    spec: SubquerySpec,
    table: str,
    known_cols: frozenset[str],
    time_col: str,
) -> GeneratedQuery:
    dim_col = spec.group_by[0] if spec.group_by else "id"
    if not _safe_ident(dim_col):
        dim_col = "id"

    agg_expr = "COUNT(*)"
    alias = "count"
    if spec.metrics and spec.metrics[0] not in ("*", "count", "count(*)"):
        agg_expr, alias = _resolve_agg(spec.metrics[0], known_cols)

    where, params, _ = _build_where_clause(
        spec, include_temporal=True, time_col=time_col
    )

    sql = (
        f"SELECT {dim_col}, {agg_expr} AS {alias} "
        f"FROM {table}{where} "
        f"GROUP BY {dim_col} ORDER BY {alias} DESC"
    )
    return GeneratedQuery(
        subquery_id=spec.id,
        db=spec.db or "operations",
        sql=sql,
        params=params,
        expected_columns=[dim_col, alias],
    )


def _build_kpi(
    spec: SubquerySpec,
    table: str,
    known_cols: frozenset[str],
    time_col: str,
) -> GeneratedQuery:
    agg_expr = "COUNT(*)"
    alias = "value"
    if spec.metrics and spec.metrics[0] not in ("*", "count", "count(*)"):
        agg_expr, alias = _resolve_agg(spec.metrics[0], known_cols)

    where, params, _ = _build_where_clause(
        spec, include_temporal=True, time_col=time_col
    )

    sql = f"SELECT {agg_expr} AS {alias} FROM {table}{where}"
    return GeneratedQuery(
        subquery_id=spec.id,
        db=spec.db or "operations",
        sql=sql,
        params=params,
        expected_columns=[alias],
    )


def _build_detail(
    spec: SubquerySpec,
    table: str,
    known_cols: frozenset[str],
    time_col: str,
) -> GeneratedQuery:
    limit = int(spec.limit) if spec.limit is not None else 50
    limit = max(1, min(limit, 10_000))

    order_col = spec.order_by or "id"
    if not _safe_ident(order_col.split()[0]):
        order_col = "id"
    if " " not in order_col:
        order_col = f"{order_col} DESC"

    where, params, _ = _build_where_clause(
        spec, include_temporal=True, time_col=time_col
    )

    sql = f"SELECT * FROM {table}{where} ORDER BY {order_col} LIMIT {limit}"
    return GeneratedQuery(
        subquery_id=spec.id,
        db=spec.db or "operations",
        sql=sql,
        params=params,
        expected_columns=["*"],
    )


def _build_summary(
    spec: SubquerySpec,
    table: str,
    known_cols: frozenset[str],
    time_col: str,
) -> GeneratedQuery:
    select_parts = ["COUNT(*) AS total"]
    expected = ["total"]

    if spec.metrics and spec.metrics[0] not in ("*", "count", "count(*)"):
        agg_expr, alias = _resolve_agg(spec.metrics[0], known_cols)
        select_parts.append(f"{agg_expr} AS {alias}")
        expected.append(alias)

    where, params, _ = _build_where_clause(
        spec, include_temporal=True, time_col=time_col
    )

    sql = f"SELECT {', '.join(select_parts)} FROM {table}{where}"
    return GeneratedQuery(
        subquery_id=spec.id,
        db=spec.db or "operations",
        sql=sql,
        params=params,
        expected_columns=expected,
    )


def build_template_query(
    spec: SubquerySpec, state: LoanState | None = None
) -> GeneratedQuery:
    """Dispatcher: build an intent-aware SQL query from a SubquerySpec."""
    table = spec.tables[0] if spec.tables else "loan_applications"
    if not _safe_ident(table):
        table = "loan_applications"

    known_cols = _known_columns_lower(spec, state)
    time_col = _time_column_for_table(table, spec)
    intent = _effective_intent(spec, state)

    if intent == "trend":
        return _build_trend(spec, table, time_col, known_cols)

    if intent in ("ranking", "detail"):
        if _spec_is_row_level(spec):
            if intent == "detail":
                return _build_detail(spec, table, known_cols, time_col)
            return _build_ranking_row_level(spec, table, known_cols, time_col)
        if spec.group_by:
            return _build_ranking_grouped(spec, table, known_cols, time_col)
        return _build_ranking_grouped(spec, table, known_cols, time_col)

    if intent == "distribution":
        return _build_distribution(spec, table, known_cols, time_col)

    if intent == "comparison":
        return _build_comparison(spec, table, known_cols, time_col)

    if intent == "kpi":
        return _build_kpi(spec, table, known_cols, time_col)

    if intent == "summary":
        return _build_summary(spec, table, known_cols, time_col)

    return _build_summary(spec, table, known_cols, time_col)
