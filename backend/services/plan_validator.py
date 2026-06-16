"""Post-LLM validators for column existence and plan completeness."""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.models.query_plan import QueryExecutionPlan, SchemaInfo


@dataclass(frozen=True)
class ColumnIssue:
    subquery_id: str
    db: str
    table: str
    column: str
    available: list[str]


@dataclass(frozen=True)
class PlanIssue:
    subquery_id: str
    kind: str
    detail: str


_SQL_KEYWORDS = frozenset({
    "select", "sum", "avg", "count", "min", "max", "as", "date_trunc",
    "coalesce", "case", "when", "then", "end", "else", "between", "and",
    "or", "not", "null", "is", "in", "any", "all", "asc", "desc", "by",
    "from", "where", "group", "order", "having", "limit", "nullif",
    "distinct", "true", "false", "over", "partition", "row_number",
    "rank", "dense_rank", "lag", "lead", "first_value", "last_value",
    "with", "on", "join", "left", "right", "inner", "outer", "cross",
    "union", "intersect", "except", "exists", "like", "ilike",
    "cast", "interval", "extract", "epoch", "year", "quarter",
    "day", "hour", "minute", "second", "week",
})

_IDENT_RE = re.compile(r"\b([a-z_][a-z0-9_]*)\b")
_QUOTED_RE = re.compile(r"'[^']*'|\"[^\"]*\"")
_ALIAS_RE = re.compile(r"\bAS\s+([a-z_][a-z0-9_]*)\b", re.IGNORECASE)
_AGG_RE = re.compile(r"\b(?:SUM|AVG|COUNT|MIN|MAX)\s*\(", re.IGNORECASE)


def _collect_aliases(metrics: list[str]) -> set[str]:
    """Collect alias names defined via AS in metric expressions."""
    aliases: set[str] = set()
    for m in metrics:
        aliases.update(a.lower() for a in _ALIAS_RE.findall(m))
    return aliases


def _extract_column_refs(texts: list[str], aliases: set[str] | None = None) -> set[str]:
    """Extract column identifiers, skipping keywords, aliases, and quoted literals."""
    big = " ".join(texts)
    cleaned = _QUOTED_RE.sub("", big.lower())
    identifiers = set(_IDENT_RE.findall(cleaned))
    exclude = _SQL_KEYWORDS
    if aliases:
        exclude = exclude | aliases
    return identifiers - exclude


def validate_columns_exist(
    query_plan: QueryExecutionPlan,
    schema_info: SchemaInfo,
) -> list[ColumnIssue]:
    """Check that every column referenced in the plan exists in the schema."""
    available: dict[tuple[str, str], set[str]] = {}
    for ts in schema_info.relevant_tables:
        available[(ts.db, ts.table)] = {c["name"].lower() for c in ts.columns}

    issues: list[ColumnIssue] = []

    for sq in query_plan.subqueries:
        sq_cols: set[str] = set()
        for table in sq.tables:
            sq_cols |= available.get((sq.db, table), set())

        aliases = _collect_aliases(sq.metrics)

        texts: list[str] = list(sq.metrics) + list(sq.group_by)
        if sq.order_by:
            texts.append(sq.order_by)
        for f in sq.filters:
            if isinstance(f, dict) and "field" in f:
                texts.append(str(f["field"]))
        if sq.temporal and isinstance(sq.temporal, dict) and "column" in sq.temporal:
            texts.append(str(sq.temporal["column"]))

        refs = _extract_column_refs(texts, aliases)

        for ref in sorted(refs):
            if ref not in sq_cols:
                issues.append(
                    ColumnIssue(
                        subquery_id=sq.id,
                        db=sq.db,
                        table=sq.tables[0] if sq.tables else "",
                        column=ref,
                        available=sorted(sq_cols),
                    )
                )

    return issues


def validate_plan_completeness(
    query_plan: QueryExecutionPlan,
    intent: str,
) -> list[PlanIssue]:
    """Check that the plan satisfies structural requirements for the given intent."""
    issues: list[PlanIssue] = []

    for sq in query_plan.subqueries:
        if intent == "trend":
            if not sq.temporal:
                issues.append(
                    PlanIssue(sq.id, "missing_temporal", "Trend intent requires a temporal filter")
                )

        elif intent == "ranking":
            if not sq.order_by:
                issues.append(
                    PlanIssue(sq.id, "missing_order_by", "Ranking intent requires order_by")
                )
            if sq.limit is None:
                issues.append(
                    PlanIssue(sq.id, "limit_missing_for_intent", "Ranking intent requires a limit")
                )
            if sq.metrics and all(_AGG_RE.search(m) for m in sq.metrics):
                issues.append(
                    PlanIssue(
                        sq.id,
                        "ranking_uses_aggregate_only",
                        "Ranking metrics should include named columns, not just aggregates",
                    )
                )

        elif intent == "detail":
            if sq.limit is None:
                issues.append(
                    PlanIssue(sq.id, "limit_missing_for_intent", "Detail intent requires a limit")
                )

        elif intent in ("distribution", "comparison"):
            if not sq.group_by:
                issues.append(
                    PlanIssue(
                        sq.id,
                        "missing_group_by",
                        f"{intent.title()} intent requires group_by",
                    )
                )

        elif intent in ("summary", "kpi"):
            metrics_text = " ".join(sq.metrics).lower()
            if not _AGG_RE.search(metrics_text):
                issues.append(
                    PlanIssue(
                        sq.id,
                        "summary_missing_aggregate",
                        f"{intent.upper()} intent requires at least one aggregate in metrics",
                    )
                )

    return issues
