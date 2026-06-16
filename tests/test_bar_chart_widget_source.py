"""Regression checks for the frontend bar chart rendering contract."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BAR_CHART = ROOT / "frontend" / "src" / "components" / "widgets" / "BarChartWidget.tsx"


def test_horizontal_bar_chart_uses_custom_renderer_without_recharts_cursor_band() -> None:
    source = BAR_CHART.read_text(encoding="utf-8")

    assert "function HorizontalBarList" in source
    assert "if (isHorizontal)" in source
    assert "<HorizontalBarList" in source
    assert "cursor={false}" in source


def test_bar_chart_gradient_ids_are_scoped_per_component_instance() -> None:
    source = BAR_CHART.read_text(encoding="utf-8")

    assert "useId" in source
    assert "gradientIdPrefix" in source


def test_horizontal_tooltip_stays_inside_chart_track() -> None:
    source = BAR_CHART.read_text(encoding="utf-8")

    assert "group-hover/track:block" in source
    assert "right-2" in source
    assert "left-full" not in source
