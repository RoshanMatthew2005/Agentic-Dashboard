import { AlertTriangle } from "lucide-react";
import type { ReactNode } from "react";
import type { WidgetPayload, WidgetSpec, WidgetType } from "@/types/widget";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorDisplay } from "@/components/common/ErrorDisplay";
import { BarChartWidget } from "@/components/widgets/BarChartWidget";
import { DataTableWidget } from "@/components/widgets/DataTableWidget";
import { HeatmapWidget } from "@/components/widgets/HeatmapWidget";
import { KPICardWidget } from "@/components/widgets/KPICardWidget";
import { LineChartWidget } from "@/components/widgets/LineChartWidget";
import { PieChartWidget } from "@/components/widgets/PieChartWidget";
import { ScatterWidget } from "@/components/widgets/ScatterWidget";
import { StackedBarWidget } from "@/components/widgets/StackedBarWidget";
import { CHART_COLORS } from "@/utils/colors";

interface WidgetRendererProps {
  type: string;
  spec: WidgetSpec | Record<string, unknown>;
  payload: WidgetPayload | Record<string, unknown>;
}

function isTopApprovedAmountTable(type: string, spec: WidgetSpec): boolean {
  if (type !== "data_table") return false;
  const title = spec.title ?? "";
  return /top\s*40/i.test(title) && /approved amount/i.test(title);
}

function normalizeWidgetSpec(raw: unknown): WidgetSpec {
  const d =
    raw && typeof raw === "object" ? (raw as Partial<WidgetSpec>) : {};
  const type = (d.type ?? "data_table") as WidgetType;
  return {
    type,
    title: typeof d.title === "string" ? d.title : "Results",
    subtitle: typeof d.subtitle === "string" ? d.subtitle : null,
    layout:
      d.layout === "half" || d.layout === "third" || d.layout === "full"
        ? d.layout
        : "full",
    show_legend: typeof d.show_legend === "boolean" ? d.show_legend : true,
    show_grid: typeof d.show_grid === "boolean" ? d.show_grid : true,
    animate: typeof d.animate === "boolean" ? d.animate : true,
  };
}

function normalizePayload(raw: unknown): WidgetPayload {
  if (raw && typeof raw === "object") {
    const p = raw as Partial<WidgetPayload>;
    return {
      widget_type: (p.widget_type ?? "data_table") as WidgetType,
      props:
        p.props && typeof p.props === "object"
          ? (p.props as Record<string, unknown>)
          : {},
      color_scheme: Array.isArray(p.color_scheme)
        ? (p.color_scheme as string[])
        : [],
      empty: Boolean(p.empty),
    };
  }
  return {
    widget_type: "data_table",
    props: {},
    color_scheme: [],
    empty: true,
  };
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type PropsRecord = Record<string, any>;

export function WidgetRenderer({ type, spec, payload }: WidgetRendererProps) {
  const normSpec = normalizeWidgetSpec(spec);
  const normPayload = normalizePayload(payload);
  const topApprovedAmountTable = isTopApprovedAmountTable(type, normSpec);

  if (normPayload.empty) {
    const msg = normPayload.props.emptyState as string | undefined;
    return (
      <EmptyState
        title="No results"
        message={
          msg ?? "No data matched your query. Try broadening your filters."
        }
      />
    );
  }

  const qualityWarning = normPayload.props.qualityWarning as string | undefined;
  const props = normPayload.props as PropsRecord;
  const colorScheme = normPayload.color_scheme ?? [];
  const lineLegendItems =
    type === "line_chart" && Array.isArray(props.lines)
      ? (props.lines as Array<Record<string, unknown>>)
          .map((line, index) => ({
            name: String(line.name ?? ""),
            color:
              (typeof line.color === "string" && line.color.trim() !== ""
                ? line.color
                : CHART_COLORS[index % CHART_COLORS.length]) ?? CHART_COLORS[0],
          }))
          .filter((line) => line.name.length > 0)
      : [];
  const showSubtitleLegendRow =
    type === "line_chart" && normSpec.show_legend && lineLegendItems.length > 0;

  let widget: ReactNode;

  switch (type) {
    case "line_chart":
      widget = (
        <LineChartWidget
          data={props.data ?? []}
          lines={props.lines ?? []}
          xKey={props.xKey ?? "x"}
          xLabel={props.xLabel}
          yLabel={props.yLabel}
          colorScheme={colorScheme}
          spec={
            showSubtitleLegendRow
              ? { ...normSpec, show_legend: false }
              : normSpec
          }
        />
      );
      break;

    case "bar_chart":
      widget = (
        <BarChartWidget
          data={props.data ?? []}
          dataKey={props.dataKey ?? "value"}
          nameKey={props.nameKey ?? "name"}
          layout={props.layout}
          label={props.label}
          xLabel={props.xLabel}
          yLabel={props.yLabel}
          colorScheme={colorScheme}
          spec={normSpec}
        />
      );
      break;

    case "stacked_bar":
      widget = (
        <StackedBarWidget
          data={props.data ?? []}
          bars={props.bars ?? []}
          nameKey={props.nameKey ?? "name"}
          colorScheme={colorScheme}
          spec={normSpec}
        />
      );
      break;

    case "pie_chart":
      widget = (
        <PieChartWidget
          data={props.data ?? []}
          nameKey={props.nameKey}
          valueKey={props.valueKey}
          colorScheme={colorScheme}
          spec={normSpec}
        />
      );
      break;

    case "kpi_card":
      widget = (
        <KPICardWidget cards={props.cards ?? []} colorScheme={colorScheme} />
      );
      break;

    case "data_table":
      widget = (
        <DataTableWidget
          columns={props.columns ?? []}
          rows={props.rows ?? []}
          sortable={props.sortable}
          paginate={props.paginate}
          pageSize={topApprovedAmountTable ? 10 : props.pageSize}
          colorScheme={colorScheme}
        />
      );
      break;

    case "scatter":
      widget = (
        <ScatterWidget
          data={props.data ?? []}
          xKey={props.xKey ?? "x"}
          yKey={props.yKey ?? "y"}
          xLabel={props.xLabel}
          yLabel={props.yLabel}
          colorScheme={colorScheme}
          spec={normSpec}
        />
      );
      break;

    case "heatmap":
      widget = (
        <HeatmapWidget
          data={props.data ?? []}
          xKey={props.xKey ?? "x"}
          yKey={props.yKey ?? "y"}
          valueKey={props.valueKey ?? "value"}
          xLabel={props.xLabel}
          yLabel={props.yLabel}
          colorScheme={colorScheme}
        />
      );
      break;

    default:
      if (props.columns && props.rows) {
        widget = (
          <DataTableWidget
            columns={props.columns}
            rows={props.rows}
            sortable={props.sortable}
            paginate={props.paginate}
            pageSize={props.pageSize}
            colorScheme={colorScheme}
          />
        );
      } else {
        return <ErrorDisplay message={`Unknown widget type: ${type}`} />;
      }
  }

  const widgetTypeLabel: Record<string, string> = {
    line_chart: "Line chart",
    bar_chart: "Bar chart",
    stacked_bar: "Stacked bar",
    pie_chart: "Pie chart",
    kpi_card: "KPI cards",
    data_table: "Data table",
    scatter: "Scatter plot",
    heatmap: "Heatmap",
  };

  const typeLabel = widgetTypeLabel[type] ?? type.replace(/_/g, " ");

  return (
    <div className="space-y-3">
      {qualityWarning && (
        <div className="flex items-center gap-2 rounded-xl border border-amber-200/80 bg-amber-50/90 px-4 py-2.5 text-sm text-amber-900 shadow-sm backdrop-blur-sm">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-500" />
          {qualityWarning}
        </div>
      )}

      {/* Title row */}
      <div className="flex items-start gap-3">
        <div className="mt-1 h-5 w-1 flex-shrink-0 rounded-full bg-gradient-to-b from-blue-500 to-violet-500" />
        <div className="flex min-w-0 flex-1 flex-wrap items-baseline gap-2">
          <h2 className="text-base font-semibold tracking-tight text-gray-900">
            {normSpec.title}
          </h2>
          <span className="rounded-full border border-gray-200 bg-gray-50 px-2 py-0.5 text-[10px] font-medium capitalize text-gray-400">
            {typeLabel}
          </span>
        </div>
      </div>

      {(normSpec.subtitle || showSubtitleLegendRow) && (
        <div className="flex items-center justify-between gap-3 pl-4 pr-2">
          {normSpec.subtitle ? (
            <p className="text-xs text-gray-400">{normSpec.subtitle}</p>
          ) : (
            <span />
          )}
          {showSubtitleLegendRow && (
            <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-1 text-xs">
              {lineLegendItems.map((line) => (
                <span
                  key={`${line.name}-${line.color}`}
                  className="inline-flex items-center gap-1.5 text-blue-500"
                >
                  <span
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: line.color }}
                  />
                  {line.name}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {widget}
    </div>
  );
}
