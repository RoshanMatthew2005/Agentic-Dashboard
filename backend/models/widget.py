"""Widget specification and payload models."""

from pydantic import BaseModel
from typing import Any, Optional


class WidgetSpec(BaseModel):
    type: str                # "line_chart", "bar_chart", "stacked_bar", "pie_chart",
                             # "kpi_card", "data_table", "scatter", "heatmap"
    title: str               # Auto-generated title
    subtitle: Optional[str] = None
    layout: str = "full"     # "full", "half", "third"
    show_legend: bool = True
    show_grid: bool = True
    animate: bool = True


class WidgetPayload(BaseModel):
    widget_type: str
    props: dict[str, Any]    # Widget-specific props
    color_scheme: list[str]  # Hex colors
    empty: bool = False


DEFAULT_COLORS = [
    "#3B82F6", "#10B981", "#F59E0B", "#EF4444",
    "#8B5CF6", "#EC4899", "#06B6D4", "#84CC16",
]
