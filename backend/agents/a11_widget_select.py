"""Agent 11: Widget Selector -- scored rule engine for widget type selection."""

from dataclasses import dataclass
from typing import Any

import structlog

from backend.models.data_quality import DataMetadata
from backend.models.state import LoanState
from backend.models.widget import WidgetSpec
from backend.services.formatters import snake_to_title
from backend.services.widget_preference import (
    normalize_widget_type,
    resolve_preferred_widget,
)

logger = structlog.get_logger()

_WIDGET_TYPES = (
    "kpi_card", "bar_chart", "line_chart", "pie_chart",
    "stacked_bar", "data_table", "scatter", "heatmap",
)

_INTENT_AFFINITY: dict[str, dict[str, float]] = {
    "kpi":          {"kpi_card": 0.9, "bar_chart": 0.1, "line_chart": 0.0, "pie_chart": 0.0, "stacked_bar": 0.0, "data_table": 0.2, "scatter": 0.0, "heatmap": 0.0},
    "summary":      {"kpi_card": 0.6, "bar_chart": 0.3, "line_chart": 0.1, "pie_chart": 0.1, "stacked_bar": 0.1, "data_table": 0.3, "scatter": 0.0, "heatmap": 0.0},
    "trend":        {"kpi_card": 0.0, "bar_chart": 0.1, "line_chart": 0.9, "pie_chart": 0.0, "stacked_bar": 0.1, "data_table": 0.1, "scatter": 0.0, "heatmap": 0.0},
    "comparison":   {"kpi_card": 0.1, "bar_chart": 0.6, "line_chart": 0.2, "pie_chart": 0.2, "stacked_bar": 0.4, "data_table": 0.2, "scatter": 0.3, "heatmap": 0.3},
    "distribution": {"kpi_card": 0.0, "bar_chart": 0.4, "line_chart": 0.0, "pie_chart": 0.7, "stacked_bar": 0.1, "data_table": 0.1, "scatter": 0.0, "heatmap": 0.0},
    "ranking":      {"kpi_card": 0.0, "bar_chart": 0.7, "line_chart": 0.0, "pie_chart": 0.0, "stacked_bar": 0.0, "data_table": 0.4, "scatter": 0.0, "heatmap": 0.0},
    "detail":       {"kpi_card": 0.0, "bar_chart": 0.1, "line_chart": 0.0, "pie_chart": 0.0, "stacked_bar": 0.0, "data_table": 0.9, "scatter": 0.0, "heatmap": 0.0},
}

_DEFAULT_AFFINITY: dict[str, float] = {
    "kpi_card": 0.1, "bar_chart": 0.3, "line_chart": 0.1, "pie_chart": 0.1,
    "stacked_bar": 0.1, "data_table": 0.3, "scatter": 0.0, "heatmap": 0.0,
}


@dataclass
class WidgetSignals:
    intent: str
    row_count: int
    num_metrics: int
    num_dimensions: int
    has_time: bool
    num_columns: int
    max_dimension_cardinality: int
    has_negative_values: bool
    multi_table_result: bool


def _extract_signals(
    intent: str,
    metadata: DataMetadata,
    row_count: int,
    data: list[dict[str, Any]] | None = None,
    query_plan: Any | None = None,
) -> WidgetSignals:
    has_time = metadata.time_column is not None
    num_metrics = sum(1 for c in metadata.columns if c.is_metric)
    num_dimensions = sum(1 for c in metadata.columns if c.is_dimension)
    num_columns = len(metadata.columns)

    max_dim_card = max(metadata.dimension_cardinalities.values(), default=0) if metadata.dimension_cardinalities else 0

    has_negative = False
    if data:
        metric_names = {c.name for c in metadata.columns if c.is_metric}
        for row in data:
            for mn in metric_names:
                val = row.get(mn)
                if isinstance(val, (int, float)) and not isinstance(val, bool) and val < 0:
                    has_negative = True
                    break
            if has_negative:
                break

    multi_table = False
    if query_plan and hasattr(query_plan, "subqueries"):
        multi_table = len(query_plan.subqueries) > 1

    return WidgetSignals(
        intent=intent,
        row_count=row_count,
        num_metrics=num_metrics,
        num_dimensions=num_dimensions,
        has_time=has_time,
        num_columns=num_columns,
        max_dimension_cardinality=max_dim_card,
        has_negative_values=has_negative,
        multi_table_result=multi_table,
    )


def _score_candidates(s: WidgetSignals) -> dict[str, float]:
    affinity = _INTENT_AFFINITY.get(s.intent, _DEFAULT_AFFINITY)
    scores = {wt: affinity.get(wt, 0.0) for wt in _WIDGET_TYPES}

    # -- KPI card --
    if s.row_count == 1 and s.num_dimensions == 0:
        scores["kpi_card"] += 0.5
    if s.row_count <= 4 and 1 <= s.num_metrics <= 4:
        scores["kpi_card"] += 0.3
    if s.row_count > 4:
        scores["kpi_card"] -= 0.8
    if s.num_dimensions > 0 and s.row_count > 1:
        scores["kpi_card"] -= 0.4

    # -- Line chart --
    if s.has_time and s.row_count >= 3:
        scores["line_chart"] += 0.5
    if s.has_time and s.row_count >= 6:
        scores["line_chart"] += 0.2
    if not s.has_time:
        scores["line_chart"] -= 0.6
    if s.row_count < 3:
        scores["line_chart"] -= 0.4

    # -- Bar chart --
    if s.num_dimensions >= 1 and s.num_metrics >= 1 and 2 <= s.row_count <= 20:
        scores["bar_chart"] += 0.3
    if s.row_count == 1:
        scores["bar_chart"] -= 0.5
    if s.row_count > 30:
        scores["bar_chart"] -= 0.3

    # -- Pie chart --
    if s.row_count <= 8 and s.num_dimensions >= 1:
        scores["pie_chart"] += 0.3
    if s.row_count > 8:
        scores["pie_chart"] -= 0.6
    if s.has_negative_values:
        scores["pie_chart"] -= 1.0
    if s.max_dimension_cardinality > 10:
        scores["pie_chart"] -= 0.3
    # Strong preference for pie when intent is distribution with small categorical fan-out.
    # Skip if dimension cardinality is high (pie loses readability with many tiny slices
    # even when current page shows few rows).
    if (
        s.intent == "distribution"
        and 2 <= s.row_count <= 8
        and s.num_metrics == 1
        and s.max_dimension_cardinality <= 10
    ):
        scores["pie_chart"] += 0.4
        scores["stacked_bar"] -= 0.3
        scores["kpi_card"] -= 0.3

    # -- Stacked bar --
    if s.num_metrics > 1 and s.num_dimensions >= 1 and 2 <= s.row_count <= 20:
        scores["stacked_bar"] += 0.4
    if s.num_metrics <= 1:
        scores["stacked_bar"] -= 0.5

    # -- Data table --
    if s.num_columns > 6:
        scores["data_table"] += 0.3
    if s.row_count > 20:
        scores["data_table"] += 0.3
    if s.num_columns > 10:
        scores["data_table"] += 0.2
    if s.multi_table_result and s.num_columns > 4:
        scores["data_table"] += 0.2

    # -- Scatter --
    if s.num_metrics >= 2 and not s.has_time and s.row_count >= 5:
        scores["scatter"] += 0.5
    if s.num_metrics < 2:
        scores["scatter"] -= 1.0
    if s.row_count < 5:
        scores["scatter"] -= 0.3

    # -- Heatmap --
    if s.num_dimensions >= 2 and s.num_metrics >= 1:
        scores["heatmap"] += 0.4
    if s.num_dimensions < 2:
        scores["heatmap"] -= 1.0

    # -- Cross-cutting rules --
    if s.num_columns > 20:
        for wt in ("bar_chart", "line_chart", "pie_chart", "stacked_bar", "scatter", "heatmap"):
            scores[wt] -= 0.5
        scores["data_table"] += 0.5

    if s.intent == "ranking" and s.row_count > 50:
        scores["data_table"] += 0.3
        scores["bar_chart"] -= 0.2

    if s.intent == "comparison" and s.has_time and s.row_count >= 3:
        scores["line_chart"] += 0.2

    # Multi-metric: stacked_bar is better than plain bar, but not when time
    # column is present (line_chart is better for temporal multi-metric)
    if s.num_metrics > 1 and s.num_dimensions >= 1 and not s.has_time:
        scores["stacked_bar"] += 0.3
        scores["bar_chart"] -= 0.2

    # 2+ dimensions strongly favors heatmap over bar for comparison
    if s.num_dimensions >= 2 and s.num_metrics >= 1 and s.intent == "comparison":
        scores["heatmap"] += 0.3

    # Ranking/comparison with 4+ metrics is better as a table (was 3+)
    if s.num_metrics >= 4 and s.intent in ("ranking", "comparison"):
        scores["data_table"] += 0.4
        scores["bar_chart"] -= 0.3
        scores["stacked_bar"] -= 0.3

    # Multi-table cross-DB results prefer data_table
    if s.multi_table_result:
        scores["data_table"] += 0.3

    return scores


def select_widget(
    intent: str,
    metadata: DataMetadata,
    row_count: int,
    data: list[dict[str, Any]] | None = None,
    query_plan: Any | None = None,
) -> str:
    signals = _extract_signals(intent, metadata, row_count, data, query_plan)
    scores = _score_candidates(signals)
    best = max(scores, key=lambda k: scores[k])
    if scores[best] < 0.3:
        return "data_table"
    return best


def _generate_title(
    intent: str,
    metadata: DataMetadata,
    row_count: int,
    limit: int | None = None,
    temporal_start: str | None = None,
    temporal_end: str | None = None,
) -> str:
    metric_label = "Data"
    if metadata.primary_metric:
        metric_label = snake_to_title(metadata.primary_metric)

    dimension_label = ""
    if metadata.primary_dimension:
        dimension_label = snake_to_title(metadata.primary_dimension)

    if intent == "trend":
        if temporal_start and temporal_end:
            return f"{metric_label} Trend ({temporal_start} to {temporal_end})"
        return f"{metric_label} Trend"

    if intent == "ranking":
        n = limit or row_count
        if dimension_label:
            return f"Top {n} {dimension_label} by {metric_label}"
        return f"Top {n} by {metric_label}"

    if intent == "comparison":
        if dimension_label:
            return f"{metric_label} by {dimension_label}"
        return f"{metric_label} Comparison"

    if intent == "kpi":
        return f"{metric_label} Summary"

    if intent == "distribution":
        if dimension_label:
            return f"{metric_label} Distribution by {dimension_label}"
        return f"{metric_label} Distribution"

    if intent == "detail":
        return f"{metric_label} Details"

    if intent == "summary":
        if dimension_label:
            return f"{metric_label} by {dimension_label}"
        return f"{metric_label} Summary"

    if dimension_label:
        return f"{metric_label} by {dimension_label}"
    return f"{metric_label} Analysis"


def _generate_subtitle(
    widget_type: str,
    row_count: int,
    quality_grade: str | None = None,
) -> str | None:
    if row_count == 0:
        return "No data available"
    parts = [f"{row_count} record{'s' if row_count != 1 else ''}"]
    if quality_grade and quality_grade not in ("excellent", "good"):
        parts.append(f"data quality: {quality_grade}")
    return " | ".join(parts)


class WidgetSelectorAgent:
    """Scored rule engine for widget type selection from intent + data shape."""

    async def run(self, state: LoanState) -> LoanState:
        intent = "summary"
        limit = None
        temporal_start = None
        temporal_end = None
        if state.enriched_context:
            intent = state.enriched_context.resolved_intent
            limit = state.enriched_context.resolved_limit
            if state.enriched_context.resolved_temporal:
                temporal_start = state.enriched_context.resolved_temporal.start
                temporal_end = state.enriched_context.resolved_temporal.end

        row_count = len(state.normalized_data)
        if not state.data_metadata:
            logger.warning("widget_selector_no_metadata")
            state.widget_spec = WidgetSpec(
                type="data_table",
                title="Query Results",
                subtitle=_generate_subtitle("data_table", row_count),
                layout="full",
            )
            return state

        metadata = state.data_metadata

        preferred: str | None = None
        if state.enriched_context:
            preferred = normalize_widget_type(
                state.enriched_context.resolved_preferred_widget
            )
        if preferred is None:
            preferred = resolve_preferred_widget(None, state.prompt)

        if preferred:
            widget_type = preferred
            logger.info(
                "widget_user_preference_applied",
                widget_type=widget_type,
                intent=intent,
                row_count=row_count,
            )
        else:
            widget_type = select_widget(
                intent, metadata, row_count,
                data=state.normalized_data,
                query_plan=state.query_plan,
            )

        title = _generate_title(
            intent, metadata, row_count,
            limit=limit,
            temporal_start=temporal_start,
            temporal_end=temporal_end,
        )

        quality_grade = None
        if state.quality_report:
            quality_grade = state.quality_report.overall_quality

        subtitle = _generate_subtitle(widget_type, row_count, quality_grade)

        layout = "half" if widget_type == "kpi_card" else "full"

        show_legend = widget_type in (
            "line_chart", "stacked_bar", "pie_chart", "scatter",
        )

        state.widget_spec = WidgetSpec(
            type=widget_type,
            title=title,
            subtitle=subtitle,
            layout=layout,
            show_legend=show_legend,
            show_grid=widget_type not in ("kpi_card", "pie_chart"),
            animate=True,
        )

        logger.info(
            "widget_selected",
            widget_type=widget_type,
            intent=intent,
            row_count=row_count,
            num_metrics=sum(1 for c in metadata.columns if c.is_metric),
            num_dimensions=sum(1 for c in metadata.columns if c.is_dimension),
            has_time=metadata.time_column is not None,
            title=title,
            layout=layout,
        )

        return state


_agent = WidgetSelectorAgent()


async def run(state: LoanState) -> LoanState:
    return await _agent.run(state)
