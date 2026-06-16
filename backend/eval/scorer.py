"""Per-layer scoring functions and PAS aggregation for the evaluation harness."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from backend.eval.benchmark import BenchmarkCase
    from backend.models.state import LoanState

# Intent pairs that are "close enough" for partial credit
_CLOSE_INTENT_PAIRS: set[frozenset[str]] = {
    frozenset({"summary", "kpi"}),
    frozenset({"comparison", "distribution"}),
    frozenset({"detail", "summary"}),
    frozenset({"ranking", "comparison"}),
    frozenset({"kpi", "distribution"}),
}

# Widget pairs that are acceptable alternatives for partial credit
_CLOSE_WIDGET_PAIRS: set[frozenset[str]] = {
    frozenset({"bar_chart", "stacked_bar"}),
    frozenset({"pie_chart", "bar_chart"}),
    frozenset({"kpi_card", "data_table"}),
    frozenset({"line_chart", "bar_chart"}),
    frozenset({"scatter", "data_table"}),
    frozenset({"heatmap", "stacked_bar"}),
    frozenset({"heatmap", "bar_chart"}),
    frozenset({"scatter", "bar_chart"}),
}

PAS_WEIGHTS: dict[str, float] = {
    "nlu": 0.20,
    "schema": 0.25,
    "sql": 0.25,
    "widget": 0.15,
    "data": 0.15,
}


@dataclass
class PromptScore:
    id: int
    prompt: str
    tier: int
    role: str
    tags: list[str]
    nlu: float
    schema: float
    sql: float
    widget: float
    data: float
    pas: float
    actual_intent: str | None
    actual_tables: list[str]
    actual_widget: str | None
    actual_rows: int
    pipeline_status: str
    duration_ms: float
    error: str | None = None


def score_nlu(case: "BenchmarkCase", state: "LoanState") -> float:
    if case.expected_status == "any":
        return 1.0
    if case.expected_status == "security_block":
        return 0.5  # intent parsing is irrelevant when blocked
    if state.nlu is None:
        return 0.0
    actual = state.nlu.intent
    expected = case.expected_intent
    if actual == expected:
        return 1.0
    if frozenset({actual, expected}) in _CLOSE_INTENT_PAIRS:
        return 0.7
    return 0.0


def score_schema(case: "BenchmarkCase", state: "LoanState") -> float:
    if not case.expected_tables:
        return 1.0
    if case.expected_status in ("security_block", "any"):
        return 1.0
    if state.query_plan is None:
        return 0.0
    actual: set[str] = set()
    for sq in state.query_plan.subqueries:
        actual.update(sq.tables)
    expected = set(case.expected_tables)
    if not actual:
        return 0.0
    # Perfect if expected is a subset of actual
    if expected <= actual:
        return 1.0
    # Partial via Jaccard similarity
    intersection = expected & actual
    union = expected | actual
    return round(len(intersection) / len(union), 4) if union else 1.0


def score_sql(case: "BenchmarkCase", state: "LoanState", pipeline_status: str) -> float:
    if case.expected_status == "any":
        return 1.0
    if case.expected_status == "security_block":
        return 1.0 if pipeline_status == "security_block" else 0.0
    if case.expected_status == "empty_result":
        return 1.0 if len(state.normalized_data) == 0 else 0.5
    # expected_status == "success"
    if not (pipeline_status in ("success", "partial") and len(state.raw_results) > 0):
        if pipeline_status == "partial" and len(state.raw_results) == 0:
            return 0.5
        return 0.0

    # Outcome passed — now apply semantic deductions
    base = 1.0

    result_cols: set[str] = set()
    for r in state.raw_results:
        result_cols.update(c.lower() for c in r.columns)

    # Check: expected metric column appears in result columns
    if case.expected_metric_column and result_cols:
        metric_lower = case.expected_metric_column.lower()
        if not any(metric_lower in c for c in result_cols):
            base -= 0.3

    # Check: expected group_by columns appear in results
    if case.expected_group_by and case.expected_intent not in ("kpi", "detail", "summary"):
        for gb in case.expected_group_by:
            if gb.lower() not in result_cols:
                base -= 0.15

    return round(max(base, 0.0), 4)


def score_widget(case: "BenchmarkCase", state: "LoanState") -> float:
    if case.expected_status != "success":
        return 1.0
    if state.widget_spec is None:
        return 0.0
    actual = state.widget_spec.type
    expected = case.expected_widget_type
    if actual == expected:
        return 1.0
    if frozenset({actual, expected}) in _CLOSE_WIDGET_PAIRS:
        return 0.5
    return 0.0


def score_data(case: "BenchmarkCase", state: "LoanState") -> float:
    if case.expected_row_count_min == -1:
        return 1.0
    if case.expected_status != "success":
        return 1.0
    row_count = len(state.normalized_data)
    lo = case.expected_row_count_min
    hi = case.expected_row_count_max
    if hi == -1:
        hi = max(lo, row_count)
    if lo <= row_count <= hi:
        return 1.0
    # Within 2× of expected range
    if row_count <= hi * 2 and (lo == 0 or row_count >= lo // 2):
        return 0.5
    return 0.0


def aggregate_pas(nlu: float, schema: float, sql: float, widget: float, data: float) -> float:
    w = PAS_WEIGHTS
    return round(w["nlu"] * nlu + w["schema"] * schema + w["sql"] * sql + w["widget"] * widget + w["data"] * data, 4)


def score_case(
    case: "BenchmarkCase",
    state: "LoanState",
    pipeline_status: str,
    duration_ms: float,
    error: str | None = None,
) -> PromptScore:
    nlu = score_nlu(case, state)
    schema = score_schema(case, state)
    sql = score_sql(case, state, pipeline_status)
    widget = score_widget(case, state)
    data = score_data(case, state)
    pas = aggregate_pas(nlu, schema, sql, widget, data)

    actual_tables: list[str] = []
    if state.query_plan:
        for sq in state.query_plan.subqueries:
            actual_tables.extend(sq.tables)

    return PromptScore(
        id=case.id,
        prompt=case.prompt,
        tier=case.tier,
        role=case.role,
        tags=case.tags,
        nlu=nlu,
        schema=schema,
        sql=sql,
        widget=widget,
        data=data,
        pas=pas,
        actual_intent=state.nlu.intent if state.nlu else None,
        actual_tables=list(dict.fromkeys(actual_tables)),  # deduplicate, preserve order
        actual_widget=state.widget_spec.type if state.widget_spec else None,
        actual_rows=len(state.normalized_data),
        pipeline_status=pipeline_status,
        duration_ms=duration_ms,
        error=error,
    )
