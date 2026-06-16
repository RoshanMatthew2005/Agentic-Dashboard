"""Agent 12: Data Mapper -- transform normalized data into widget-specific React props."""

from datetime import datetime
import math
import re
from typing import Any, Optional

import structlog

from backend.models.data_quality import ColumnMeta, DataMetadata
from backend.models.state import LoanState
from backend.models.widget import DEFAULT_COLORS, WidgetPayload
from backend.services.formatters import (
    format_currency_indian,
    format_date_display,
    format_number,
    format_percentage,
    format_value,
    snake_to_title,
)

logger = structlog.get_logger()


def _get_column_meta(
    metadata: DataMetadata,
    col_name: str,
) -> Optional[ColumnMeta]:
    for cm in metadata.columns:
        if cm.name == col_name:
            return cm
    return None


def _map_line_chart(
    data: list[dict[str, Any]],
    metadata: DataMetadata,
) -> dict[str, Any]:
    time_col = metadata.time_column
    if not time_col:
        for cm in metadata.columns:
            if cm.is_dimension:
                time_col = cm.name
                break

    if not time_col and metadata.columns:
        time_col = metadata.columns[0].name

    x_key = time_col or "x"

    metric_cols = [cm for cm in metadata.columns if cm.is_metric]
    non_time_dims = [
        cm for cm in metadata.columns if cm.is_dimension and cm.name != time_col
    ]

    def _series_label(dim_col: str, raw_value: Any) -> str:
        s = str(raw_value).strip()
        if not s:
            s = "Unknown"
        lower_dim = dim_col.lower()
        if "branch" in lower_dim and re.fullmatch(r"\d+", s):
            return f"Branch {s}"
        return snake_to_title(s)

    def _series_key(dim_col: str, raw_value: Any) -> str:
        raw = str(raw_value).strip() or "unknown"
        safe = re.sub(r"[^a-zA-Z0-9]+", "_", raw).strip("_").lower() or "unknown"
        return f"{dim_col}__{safe}"

    if len(metric_cols) == 1 and non_time_dims:
        metric = metric_cols[0]
        series_col = metadata.primary_dimension
        if not series_col or series_col == time_col:
            series_col = non_time_dims[0].name

        point_order: list[str] = []
        points_by_x: dict[str, dict[str, Any]] = {}
        lines: list[dict[str, Any]] = []
        line_lookup: dict[str, dict[str, Any]] = {}

        for row in data:
            raw_x = row.get(time_col) if time_col else row.get(x_key)
            x_val = format_date_display(raw_x) if time_col else str(raw_x or "")
            if x_val not in points_by_x:
                points_by_x[x_val] = {x_key: x_val}
                point_order.append(x_val)

            series_raw = row.get(series_col, "Unknown")
            key = _series_key(series_col, series_raw)
            if key not in line_lookup:
                line = {
                    "dataKey": key,
                    "name": _series_label(series_col, series_raw),
                    "color": DEFAULT_COLORS[len(lines) % len(DEFAULT_COLORS)],
                }
                lines.append(line)
                line_lookup[key] = line

            points_by_x[x_val][key] = row.get(metric.name, 0)

        chart_data = [points_by_x[x] for x in point_order]
        x_label = snake_to_title(x_key) if x_key else ""
        y_label = metric.display_label if metric_cols else "Value"
        return {
            "data": chart_data,
            "lines": lines,
            "xKey": x_key,
            "xLabel": x_label,
            "yLabel": y_label,
        }

    lines = []
    for i, cm in enumerate(metric_cols):
        lines.append({
            "dataKey": cm.name,
            "name": cm.display_label,
            "color": DEFAULT_COLORS[i % len(DEFAULT_COLORS)],
        })

    chart_data = []
    for row in data:
        point = dict(row)
        if time_col and time_col in point:
            point[x_key] = format_date_display(point[time_col])
        for cm in metadata.columns:
            if cm.is_dimension and cm.name != time_col and cm.name in point:
                point[cm.name] = snake_to_title(str(point[cm.name]))
        chart_data.append(point)

    x_label = snake_to_title(x_key) if x_key else ""
    y_label = metric_cols[0].display_label if metric_cols else "Value"

    return {
        "data": chart_data,
        "lines": lines,
        "xKey": x_key,
        "xLabel": x_label,
        "yLabel": y_label,
    }


def _map_bar_chart(
    data: list[dict[str, Any]],
    metadata: DataMetadata,
    intent: str,
) -> dict[str, Any]:
    dim_col = metadata.primary_dimension
    metric_col = metadata.primary_metric

    if not dim_col:
        for cm in metadata.columns:
            if cm.is_dimension:
                dim_col = cm.name
                break

    if not metric_col:
        for cm in metadata.columns:
            if cm.is_metric:
                metric_col = cm.name
                break

    name_key = dim_col or "name"
    data_key = metric_col or "value"

    dim_meta = _get_column_meta(metadata, name_key) if name_key else None
    metric_meta = _get_column_meta(metadata, data_key) if data_key else None
    metric_label = metric_meta.display_label if metric_meta else snake_to_title(data_key)
    dim_label = dim_meta.display_label if dim_meta else snake_to_title(name_key)

    chart_data = []
    for row in data:
        chart_data.append({
            "name": snake_to_title(str(row.get(name_key, ""))),
            "value": row.get(data_key, 0),
        })

    layout = "horizontal" if intent == "ranking" else "vertical"

    return {
        "data": chart_data,
        "dataKey": "value",
        "nameKey": "name",
        "layout": layout,
        "label": metric_label,
        "xLabel": dim_label,
        "yLabel": metric_label,
    }


def _map_stacked_bar(
    data: list[dict[str, Any]],
    metadata: DataMetadata,
) -> dict[str, Any]:
    dim_col = metadata.primary_dimension
    if not dim_col:
        for cm in metadata.columns:
            if cm.is_dimension:
                dim_col = cm.name
                break

    name_key = dim_col or "name"

    metric_cols = [cm for cm in metadata.columns if cm.is_metric]
    bars = []
    for i, cm in enumerate(metric_cols):
        bars.append({
            "dataKey": cm.name,
            "name": cm.display_label,
            "color": DEFAULT_COLORS[i % len(DEFAULT_COLORS)],
        })

    chart_data = []
    for row in data:
        point = {name_key: snake_to_title(str(row.get(name_key, "")))}
        for cm in metric_cols:
            point[cm.name] = row.get(cm.name, 0)
        chart_data.append(point)

    return {
        "data": chart_data,
        "bars": bars,
        "nameKey": name_key,
    }


def _map_pie_chart(
    data: list[dict[str, Any]],
    metadata: DataMetadata,
) -> dict[str, Any]:
    dim_col = metadata.primary_dimension
    metric_col = metadata.primary_metric

    if not dim_col:
        for cm in metadata.columns:
            if cm.is_dimension:
                dim_col = cm.name
                break

    if not metric_col:
        for cm in metadata.columns:
            if cm.is_metric:
                metric_col = cm.name
                break

    chart_data = []
    for row in data:
        chart_data.append({
            "name": snake_to_title(str(row.get(dim_col, ""))) if dim_col else "",
            "value": row.get(metric_col, 0) if metric_col else 0,
        })

    return {
        "data": chart_data,
        "nameKey": "name",
        "valueKey": "value",
    }


def _map_kpi_card(
    data: list[dict[str, Any]],
    metadata: DataMetadata,
    insights: list | None = None,
) -> dict[str, Any]:
    metric_cols = [cm for cm in metadata.columns if cm.is_metric]
    if not metric_cols:
        metric_cols = [
            cm for cm in metadata.columns if cm.type in ("number", "currency", "percentage")
        ]

    cards = []
    row = data[0] if data else {}

    insight_deltas: dict[str, tuple[float | None, str | None]] = {}
    if insights:
        for ins in insights:
            if ins.metric:
                insight_deltas[ins.metric] = (ins.delta, ins.delta_direction)

    for cm in metric_cols[:4]:
        raw_value = row.get(cm.name)
        formatted_value = format_value(raw_value, cm.type, cm.name)

        delta = None
        delta_direction = None
        if cm.name in insight_deltas:
            d, dd = insight_deltas[cm.name]
            if d is not None:
                delta = f"{d:+.1f}%"
            delta_direction = dd

        cards.append({
            "title": cm.display_label,
            "value": formatted_value,
            "delta": delta,
            "deltaDirection": delta_direction,
        })

    return {"cards": cards}


def _map_data_table(
    data: list[dict[str, Any]],
    metadata: DataMetadata,
) -> dict[str, Any]:
    columns = []
    for cm in metadata.columns:
        col_def: dict[str, Any] = {
            "header": cm.display_label,
            "accessorKey": cm.name,
        }
        if cm.type in ("currency", "percentage", "date"):
            col_def["format"] = cm.type
        columns.append(col_def)

    return {
        "columns": columns,
        "rows": data,
        "sortable": True,
        "paginate": len(data) > 25,
        "pageSize": 25,
    }


def _map_scatter(
    data: list[dict[str, Any]],
    metadata: DataMetadata,
) -> dict[str, Any]:
    def _to_float(value: Any) -> Optional[float]:
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            f = float(value)
            return f if math.isfinite(f) else None
        if isinstance(value, str):
            s = value.strip().replace(",", "")
            if not s:
                return None
            try:
                f = float(s)
                return f if math.isfinite(f) else None
            except ValueError:
                return None
        return None

    def _is_id_like(col_name: str) -> bool:
        lower = col_name.lower()
        return lower == "id" or lower.endswith("_id")

    def _is_json_like_string(value: str) -> bool:
        s = value.strip()
        if not s:
            return False
        return (
            (s.startswith("{") and s.endswith("}"))
            or (s.startswith("[") and s.endswith("]"))
        )

    def _is_label_scalar(value: Any) -> bool:
        if value is None:
            return False
        if isinstance(value, (dict, list, tuple, set)):
            return False
        if isinstance(value, str):
            s = value.strip()
            if not s:
                return False
            if _is_json_like_string(s):
                return False
            return True
        return isinstance(value, (int, float, bool))

    def _label_col_priority(col_name: str) -> tuple[int, int]:
        lower = col_name.lower()
        if lower in {"application_id", "lead_id", "id"}:
            return (0, len(lower))
        if lower.endswith("_id"):
            return (1, len(lower))
        if "name" in lower or "category" in lower or "type" in lower:
            return (2, len(lower))
        if "model" in lower or "version" in lower or "recommendation" in lower:
            return (3, len(lower))
        return (4, len(lower))

    def _numeric_column_candidates() -> list[ColumnMeta]:
        candidates: list[tuple[ColumnMeta, int, float]] = []
        for cm in metadata.columns:
            values = [row.get(cm.name) for row in data]
            non_null = [
                v for v in values
                if v is not None and not (isinstance(v, str) and not v.strip())
            ]
            if not non_null:
                continue
            valid = sum(1 for v in non_null if _to_float(v) is not None)
            ratio = valid / len(non_null)
            if valid > 0 and ratio >= 0.5:
                candidates.append((cm, valid, ratio))

        metric_names = {cm.name for cm in metadata.columns if cm.is_metric}
        candidates.sort(
            key=lambda t: (
                _is_id_like(t[0].name),
                t[0].name not in metric_names,
                -t[1],
                -t[2],
            )
        )
        return [cm for cm, _, _ in candidates]

    axis_candidates = _numeric_column_candidates()
    x_col = axis_candidates[0] if len(axis_candidates) >= 1 else None
    y_col = axis_candidates[1] if len(axis_candidates) >= 2 else None

    if x_col and y_col:
        axis_by_name = {cm.name.lower(): cm for cm in axis_candidates}

        def _find_col(*tokens: str) -> Optional[ColumnMeta]:
            for name, cm in axis_by_name.items():
                if all(t in name for t in tokens):
                    return cm
            return None

        debt_to_income_col = _find_col("debt", "income")
        risk_score_col = _find_col("risk", "score")
        if debt_to_income_col and risk_score_col:
            x_col, y_col = debt_to_income_col, risk_score_col

    if x_col and y_col:
        cols = {x_col.name.lower(): x_col, y_col.name.lower(): y_col}
        tenure_col = next(
            (cm for name, cm in cols.items() if any(k in name for k in ("tenure", "month", "term", "duration"))),
            None,
        )
        interest_col = next(
            (cm for name, cm in cols.items() if any(k in name for k in ("interest", "rate", "apr"))),
            None,
        )
        if tenure_col and interest_col:
            x_col, y_col = tenure_col, interest_col

    axis_names = {c.name for c in (x_col, y_col) if c}

    def _choose_label_column() -> Optional[str]:
        candidates: list[str] = []
        if metadata.primary_dimension:
            candidates.append(metadata.primary_dimension)
        for cm in metadata.columns:
            if cm.name not in candidates and cm.name not in axis_names and (
                cm.is_dimension or cm.type == "string" or _is_id_like(cm.name)
            ):
                candidates.append(cm.name)
        if not candidates:
            return None

        candidates.sort(key=_label_col_priority)

        for col in candidates:
            values = [row.get(col) for row in data]
            non_null = [
                v for v in values
                if v is not None and not (isinstance(v, str) and not v.strip())
            ]
            if not non_null:
                continue
            scalar_count = sum(1 for v in non_null if _is_label_scalar(v))
            if scalar_count / len(non_null) >= 0.7:
                return col
        return None

    dim_col = _choose_label_column()

    chart_data = []
    for row in data:
        x_val = _to_float(row.get(x_col.name)) if x_col else None
        y_val = _to_float(row.get(y_col.name)) if y_col else None
        if x_val is None or y_val is None:
            continue
        point: dict[str, Any] = {"x": x_val, "y": y_val}
        if dim_col and _is_label_scalar(row.get(dim_col)):
            point["label"] = snake_to_title(str(row.get(dim_col, "")))
        chart_data.append(point)

    return {
        "data": chart_data,
        "xKey": "x",
        "yKey": "y",
        "xLabel": x_col.display_label if x_col else "X",
        "yLabel": y_col.display_label if y_col else "Y",
    }


def _map_heatmap(
    data: list[dict[str, Any]],
    metadata: DataMetadata,
) -> dict[str, Any]:
    dim_cols = [cm for cm in metadata.columns if cm.is_dimension]
    metric_cols = [cm for cm in metadata.columns if cm.is_metric]

    x_col = dim_cols[0] if len(dim_cols) >= 1 else None
    y_col = dim_cols[1] if len(dim_cols) >= 2 else None
    val_col = metric_cols[0] if metric_cols else None

    chart_data = []
    for row in data:
        chart_data.append({
            "x": snake_to_title(str(row.get(x_col.name, ""))) if x_col else "",
            "y": snake_to_title(str(row.get(y_col.name, ""))) if y_col else "",
            "value": row.get(val_col.name, 0) if val_col else 0,
        })

    return {
        "data": chart_data,
        "xKey": "x",
        "yKey": "y",
        "valueKey": "value",
        "xLabel": x_col.display_label if x_col else "X",
        "yLabel": y_col.display_label if y_col else "Y",
    }


# ── Data-shape post-checks ────────────────────────────────────────────

def _validate_data_shape(
    widget_type: str,
    props: dict[str, Any],
    data: list[dict[str, Any]],
    metadata: DataMetadata,
) -> tuple[bool, str | None, str | None]:
    """Validate that mapped props are compatible with the widget type.

    Returns (valid, fallback_widget_or_None, reason_or_None).
    """
    num_metrics = sum(1 for c in metadata.columns if c.is_metric)
    prop_data = props.get("data", [])

    if widget_type == "bar_chart":
        if len(prop_data) < 2:
            if len(prop_data) == 1 and num_metrics >= 1:
                return False, "kpi_card", "Bar chart needs >=2 data points"
            return False, "data_table", "Bar chart needs >=2 data points"

    elif widget_type == "pie_chart":
        if len(prop_data) > 8:
            return False, "bar_chart", "Too many slices for pie chart"
        for item in prop_data:
            val = item.get("value", 0)
            if isinstance(val, (int, float)) and not isinstance(val, bool) and val < 0:
                return False, "bar_chart", "Pie chart cannot show negative values"

    elif widget_type == "line_chart":
        if len(prop_data) < 3:
            if len(prop_data) >= 2:
                return False, "bar_chart", "Line chart needs >=3 data points"
            if len(prop_data) == 1 and num_metrics >= 1:
                return False, "kpi_card", "Line chart needs >=3 data points"
            return False, "data_table", "Line chart needs >=3 data points"

    elif widget_type == "kpi_card":
        cards = props.get("cards", [])
        if len(cards) == 0:
            return False, "data_table", "No KPI cards generated"

    elif widget_type == "stacked_bar":
        bars = props.get("bars", [])
        if len(bars) < 2:
            return False, "bar_chart", "Single series — use bar chart"

    elif widget_type == "scatter":
        if len(prop_data) < 5:
            return False, "data_table", "Scatter needs >=5 data points"

    elif widget_type == "heatmap":
        if len(prop_data) < 4:
            return False, "data_table", "Heatmap needs >=4 cells"

    return True, None, None


_MAPPERS = {
    "line_chart": lambda d, m, i, intent: _map_line_chart(d, m),
    "bar_chart": lambda d, m, i, intent: _map_bar_chart(d, m, intent),
    "stacked_bar": lambda d, m, i, intent: _map_stacked_bar(d, m),
    "pie_chart": lambda d, m, i, intent: _map_pie_chart(d, m),
    "kpi_card": lambda d, m, i, intent: _map_kpi_card(d, m, i),
    "data_table": lambda d, m, i, intent: _map_data_table(d, m),
    "scatter": lambda d, m, i, intent: _map_scatter(d, m),
    "heatmap": lambda d, m, i, intent: _map_heatmap(d, m),
}


class DataMapperAgent:
    """Transform normalized data into widget-specific React props."""

    async def run(self, state: LoanState) -> LoanState:
        if not state.widget_spec:
            logger.warning("data_mapper_no_widget_spec")
            state.widget_payload = WidgetPayload(
                widget_type="data_table",
                props={
                    "columns": [],
                    "rows": [],
                    "sortable": False,
                    "paginate": False,
                    "pageSize": 25,
                },
                color_scheme=list(DEFAULT_COLORS),
                empty=True,
            )
            return state

        widget_type = state.widget_spec.type
        data = state.normalized_data
        metadata = state.data_metadata
        insights = state.insights or []

        intent = "summary"
        if state.enriched_context:
            intent = state.enriched_context.resolved_intent

        if not data or not metadata:
            logger.info("data_mapper_empty_data", widget_type=widget_type)
            state.widget_payload = WidgetPayload(
                widget_type=widget_type,
                props={
                    "emptyState": (
                        "No results found for your query. "
                        "Try broadening your date range or filters."
                    )
                },
                color_scheme=list(DEFAULT_COLORS),
                empty=True,
            )
            return state

        mapper = _MAPPERS.get(widget_type)
        if mapper:
            try:
                props = mapper(data, metadata, insights, intent)
            except Exception as e:
                logger.error(
                    "data_mapper_error",
                    widget_type=widget_type,
                    error=str(e),
                )
                props = _map_data_table(data, metadata)
                widget_type = "data_table"
                if state.widget_spec:
                    state.widget_spec.type = "data_table"
        else:
            logger.warning(
                "data_mapper_unknown_type",
                widget_type=widget_type,
            )
            props = _map_data_table(data, metadata)
            widget_type = "data_table"
            if state.widget_spec:
                state.widget_spec.type = "data_table"

        # Data-shape post-check: validate mapped props match widget requirements
        valid, fallback, reason = _validate_data_shape(widget_type, props, data, metadata)
        if not valid and fallback:
            logger.warning(
                "data_shape_validation_failed",
                original_widget=widget_type,
                fallback=fallback,
                reason=reason,
            )
            widget_type = fallback
            if state.widget_spec:
                state.widget_spec.type = widget_type
            fallback_mapper = _MAPPERS.get(widget_type)
            if fallback_mapper:
                try:
                    props = fallback_mapper(data, metadata, insights, intent)
                except Exception:
                    props = _map_data_table(data, metadata)
                    widget_type = "data_table"
                    if state.widget_spec:
                        state.widget_spec.type = "data_table"

        num_series = 1
        if "lines" in props:
            num_series = len(props["lines"])
        elif "bars" in props:
            num_series = len(props["bars"])
        elif "data" in props and widget_type in ("pie_chart", "bar_chart"):
            num_series = len(props["data"])

        color_scheme = [
            DEFAULT_COLORS[i % len(DEFAULT_COLORS)]
            for i in range(num_series)
        ]

        state.widget_payload = WidgetPayload(
            widget_type=widget_type,
            props=props,
            color_scheme=color_scheme,
            empty=False,
        )

        logger.info(
            "data_mapped",
            widget_type=widget_type,
            prop_keys=list(props.keys()),
            color_count=len(color_scheme),
            data_points=len(props.get("data", props.get("cards", []))),
        )

        return state


_agent = DataMapperAgent()


async def run(state: LoanState) -> LoanState:
    return await _agent.run(state)
