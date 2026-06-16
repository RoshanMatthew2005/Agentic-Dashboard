"""Agent 13: Render Prep -- final validation and empty state handling for widget payload."""

from typing import Any

import structlog

from backend.models.data_quality import DataMetadata
from backend.models.state import LoanState
from backend.models.widget import DEFAULT_COLORS, WidgetPayload, WidgetSpec

logger = structlog.get_logger()

# Required props per widget type
_REQUIRED_PROPS: dict[str, list[str]] = {
    "line_chart": ["data", "lines", "xKey"],
    "bar_chart": ["data", "dataKey", "nameKey"],
    "stacked_bar": ["data", "bars", "nameKey"],
    "pie_chart": ["data", "nameKey", "valueKey"],
    "kpi_card": ["cards"],
    "data_table": ["columns", "rows"],
    "scatter": ["data", "xKey", "yKey"],
    "heatmap": ["data", "xKey", "yKey", "valueKey"],
}

# Props that must be non-empty lists (not just present)
_NON_EMPTY_LIST_PROPS: dict[str, list[str]] = {
    "line_chart": ["lines"],
    "stacked_bar": ["bars"],
    "kpi_card": ["cards"],
}


def _validate_props(widget_type: str, props: dict[str, Any]) -> list[str]:
    """
    Validate that all required props exist for the widget type.

    Returns list of validation error messages (empty = valid).
    """
    errors: list[str] = []

    required = _REQUIRED_PROPS.get(widget_type, [])
    for prop in required:
        if prop not in props:
            errors.append(f"Missing required prop: {prop}")
        elif props[prop] is None:
            errors.append(f"Required prop is None: {prop}")

    # Check non-empty list constraints
    non_empty = _NON_EMPTY_LIST_PROPS.get(widget_type, [])
    for prop in non_empty:
        if prop in props and isinstance(props[prop], list) and len(props[prop]) == 0:
            errors.append(f"Required prop is empty list: {prop}")

    return errors


def _build_fallback_table(
    data: list[dict[str, Any]],
    metadata: DataMetadata | None,
) -> dict[str, Any]:
    """
    Build a data_table prop structure from raw data.

    Used as fallback when the primary widget type validation fails.
    """
    if not data:
        return {
            "columns": [],
            "rows": [],
            "sortable": False,
            "paginate": False,
            "pageSize": 25,
        }

    # Derive columns from metadata or from data keys
    columns = []
    if metadata:
        for cm in metadata.columns:
            col_def: dict[str, Any] = {
                "header": cm.display_label,
                "accessorKey": cm.name,
            }
            if cm.type in ("currency", "percentage", "date"):
                col_def["format"] = cm.type
            columns.append(col_def)
    else:
        # Fall back to column names from first row
        for key in sorted(data[0].keys()):
            columns.append({
                "header": key.replace("_", " ").title(),
                "accessorKey": key,
            })

    return {
        "columns": columns,
        "rows": data,
        "sortable": True,
        "paginate": len(data) > 25,
        "pageSize": 25,
    }


class RenderPrepAgent:
    """Final validation and empty state handling for widget payload."""

    async def run(self, state: LoanState) -> LoanState:
        """
        Validate widget payload and prepare for rendering.

        Args:
            state: Pipeline state with widget_spec, widget_payload,
                   normalized_data, quality_report, and insights populated.

        Returns:
            Updated state with render_ready=True.
        """
        # Guard: no widget_payload at all
        if not state.widget_payload:
            logger.warning("render_prep_no_payload")
            state.widget_payload = WidgetPayload(
                widget_type="data_table",
                props=_build_fallback_table(
                    state.normalized_data,
                    state.data_metadata,
                ),
                color_scheme=list(DEFAULT_COLORS),
                empty=not state.normalized_data,
            )
            if not state.widget_spec:
                state.widget_spec = WidgetSpec(
                    type="data_table",
                    title="Query Results",
                )
            state.render_ready = True
            return state

        widget_type = state.widget_payload.widget_type
        props = state.widget_payload.props

        # --- Step 1: Handle empty data ---
        if not state.normalized_data or state.widget_payload.empty:
            props["emptyState"] = (
                "No results found for your query. "
                "Try broadening your date range or filters."
            )
            state.widget_payload.empty = True
            state.render_ready = True
            logger.info("render_prep_empty_state", widget_type=widget_type)
            return state

        # --- Step 2: Validate required props ---
        errors = _validate_props(widget_type, props)
        validation_failed = bool(errors)

        if errors:
            logger.warning(
                "render_prep_validation_failed",
                widget_type=widget_type,
                errors=errors,
            )
            # Fall back to data_table
            fallback_props = _build_fallback_table(
                state.normalized_data,
                state.data_metadata,
            )
            state.widget_payload = WidgetPayload(
                widget_type="data_table",
                props=fallback_props,
                color_scheme=list(DEFAULT_COLORS),
                empty=False,
            )
            # Update widget_spec to match
            if state.widget_spec:
                state.widget_spec.type = "data_table"
                if not state.widget_spec.title.endswith("(Table View)"):
                    state.widget_spec.title = (
                        state.widget_spec.title + " (Table View)"
                    )

            state.errors.append({
                "agent": "render_prep",
                "type": "validation",
                "original_widget": widget_type,
                "errors": errors,
                "fallback": "data_table",
            })

        # Active props (fallback replaces widget_payload)
        props = state.widget_payload.props

        # --- Step 3: Quality warning banner ---
        if (
            state.quality_report
            and state.quality_report.overall_quality == "poor"
        ):
            props["qualityWarning"] = (
                "Data quality is below expectations. "
                "Some values may have been imputed or outliers removed. "
                "Results should be interpreted with caution."
            )

        # --- Step 4: Set render_ready ---
        state.render_ready = True

        logger.info(
            "render_prep_complete",
            widget_type=state.widget_payload.widget_type,
            empty=state.widget_payload.empty,
            render_ready=True,
            had_validation_errors=validation_failed,
            has_quality_warning="qualityWarning" in props,
        )

        return state


# Module-level convenience for flow integration
_agent = RenderPrepAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Render Prep agent."""
    return await _agent.run(state)
