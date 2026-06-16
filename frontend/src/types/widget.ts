/**
 * Widget type definitions mirroring backend/models/widget.py.
 *
 * Keep in sync with:
 *   - backend/models/widget.py (WidgetSpec, WidgetPayload, DEFAULT_COLORS)
 *   - backend/agents/a12_data_mapper.py (per-widget prop shapes)
 */

export const WIDGET_TYPES = [
  "line_chart",
  "bar_chart",
  "stacked_bar",
  "pie_chart",
  "kpi_card",
  "data_table",
  "scatter",
  "heatmap",
] as const;

export type WidgetType = (typeof WIDGET_TYPES)[number];

export interface WidgetSpec {
  type: WidgetType;
  title: string;
  subtitle: string | null;
  layout: "full" | "half" | "third";
  show_legend: boolean;
  show_grid: boolean;
  animate: boolean;
}

export interface WidgetPayload {
  widget_type: WidgetType;
  props: Record<string, unknown>;
  color_scheme: string[];
  empty: boolean;
}

/** LineChartWidget props */
export interface LineChartProps {
  data: Record<string, unknown>[];
  lines: { dataKey: string; name: string; color: string }[];
  xKey: string;
  yLabel: string;
}

/** BarChartWidget props */
export interface BarChartProps {
  data: Record<string, unknown>[];
  dataKey: string;
  nameKey: string;
  layout: "vertical" | "horizontal";
  label: string;
}

/** StackedBarWidget props */
export interface StackedBarProps {
  data: Record<string, unknown>[];
  bars: { dataKey: string; name: string; color: string }[];
  nameKey: string;
}

/** PieChartWidget props */
export interface PieChartProps {
  data: { name: string; value: number; color: string }[];
  nameKey: string;
  valueKey: string;
}

/** KPICardWidget props — 1 to 4 cards */
export interface KPICardProps {
  cards: {
    title: string;
    value: string;
    delta: number | null;
    deltaDirection: "up" | "down" | "flat" | null;
  }[];
}

/** DataTableWidget props */
export interface DataTableProps {
  columns: { key: string; label: string; type: string; format: string | null }[];
  rows: Record<string, unknown>[];
}

/** ScatterWidget props */
export interface ScatterProps {
  data: Record<string, unknown>[];
  xKey: string;
  yKey: string;
  xLabel: string;
  yLabel: string;
}

/** HeatmapWidget props */
export interface HeatmapProps {
  data: Record<string, unknown>[];
  xKey: string;
  yKey: string;
  valueKey: string;
}

/** Empty state props (injected by Agent 13 when data is empty) */
export interface EmptyStateProps {
  emptyState: string;
}

/** Quality warning (injected by Agent 13 when quality is "poor") */
export interface QualityWarningProps {
  qualityWarning: string;
}
