import { useId, useMemo } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { WidgetSpec } from "@/types/widget";
import { CHART_COLORS } from "@/utils/colors";
import { formatCompactNumber } from "@/utils/formatters";

interface Props {
  data: Record<string, unknown>[];
  dataKey: string;
  nameKey: string;
  layout?: "vertical" | "horizontal";
  label?: string;
  xLabel?: string;
  yLabel?: string;
  colorScheme: string[];
  spec: WidgetSpec;
}

interface TooltipPayloadEntry {
  color?: string;
  value?: number;
  name?: string;
  payload?: Record<string, unknown>;
}

interface HorizontalBarListProps {
  data: Record<string, unknown>[];
  dataKey: string;
  nameKey: string;
  actualValueKey: string;
  colors: string[];
  metricLabel?: string;
  categoryLabel: string;
  spec: WidgetSpec;
}

function CustomTooltip({
  active,
  payload,
  label,
  metricLabel,
  nameKey,
  dataKey,
  actualValueKey,
}: {
  active?: boolean;
  payload?: TooltipPayloadEntry[];
  label?: string;
  metricLabel?: string;
  nameKey?: string;
  dataKey?: string;
  actualValueKey?: string;
}) {
  if (!active || !payload?.length) return null;
  const entry = payload[0];
  const row = entry?.payload;
  const displayKey = nameKey ? `__${nameKey}__display` : undefined;
  const preferredKeys = [displayKey, nameKey, "name", "label"].filter(
    (key): key is string => Boolean(key),
  );

  let categoryName = "";
  for (const key of preferredKeys) {
    const value = row?.[key];
    if (value != null && String(value).trim() !== "") {
      categoryName = String(value).replace(/​\d+$/u, "").trim();
      break;
    }
  }

  if (!categoryName && row) {
    for (const [key, value] of Object.entries(row)) {
      if (key === dataKey) continue;
      if (value != null && typeof value !== "object" && String(value).trim() !== "") {
        categoryName = String(value).trim();
        break;
      }
    }
  }

  // Recharts can pass the bar index as `label` when <Cell> is used, so treat a
  // purely numeric label as a last resort rather than the primary tooltip title.
  if (!categoryName && label != null && String(label).trim() !== "") {
    categoryName = String(label).trim();
  }

  if (!categoryName && entry?.name != null && String(entry.name).trim() !== "") {
    categoryName = String(entry.name).trim();
  }

  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-lg">
      <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        {categoryName}
      </p>
      <div className="flex items-center gap-2">
        <span
          className="h-2 w-2 rounded-full"
          style={{ backgroundColor: entry?.color }}
        />
        <span className="text-xs text-slate-600">{metricLabel ?? "Value"}</span>
        <span className="ml-3 text-sm font-semibold tabular-nums text-slate-900">
          {formatCompactNumber(
            Number(
              (actualValueKey && row?.[actualValueKey] != null
                ? row[actualValueKey]
                : entry?.value) ?? 0,
            ),
          )}
        </span>
      </div>
    </div>
  );
}

function HorizontalBarList({
  data,
  dataKey,
  nameKey,
  actualValueKey,
  colors,
  metricLabel,
  categoryLabel,
  spec,
}: HorizontalBarListProps) {
  const maxRendered = data.reduce((max, row) => {
    const value = Number(row[dataKey] ?? 0);
    return Number.isFinite(value) ? Math.max(max, value) : max;
  }, 0);
  const maxActual = data.reduce((max, row) => {
    const value = Number(row[actualValueKey] ?? row[dataKey] ?? 0);
    return Number.isFinite(value) ? Math.max(max, value) : max;
  }, 0);
  const scaleMax = Math.max(maxRendered, 1);
  const heightClass = data.length <= 5 ? "min-h-[340px]" : "min-h-[420px]";

  return (
    <div className="relative rounded-[28px] bg-gradient-to-b from-white via-white to-slate-50/80 px-4 pb-6 pt-5">
      <div className={`flex ${heightClass} flex-col`}>
        <div className="mb-4 grid grid-cols-[minmax(96px,140px)_1fr_minmax(56px,76px)] gap-3 px-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">
          <span>{categoryLabel}</span>
          <span>{metricLabel ?? "Value"}</span>
          <span className="text-right">Value</span>
        </div>

        <div className="relative flex-1 space-y-3">
          {spec.show_grid && (
            <div
              className="pointer-events-none absolute inset-y-0 hidden sm:block"
              style={{
                left: "calc(140px + 0.75rem)",
                right: "calc(76px + 0.75rem)",
              }}
            >
              {[0.25, 0.5, 0.75, 1].map((pct) => (
                <div
                  key={pct}
                  className="absolute top-0 h-full border-l border-dashed border-slate-200"
                  style={{ left: `${pct * 100}%` }}
                />
              ))}
            </div>
          )}

          {data.map((row, index) => {
            const rendered = Math.max(0, Number(row[dataKey] ?? 0));
            const actual = Number(row[actualValueKey] ?? row[dataKey] ?? 0);
            const widthPct = Math.max(0, Math.min(100, (rendered / scaleMax) * 100));
            const label = String(row[`__${nameKey}__display`] ?? row[nameKey] ?? "")
              .replace(/​\d+$/u, "")
              .trim();
            const color = colors[index] ?? CHART_COLORS[index % CHART_COLORS.length] ?? "#6366f1";
            const valueLabel = formatCompactNumber(Number.isFinite(actual) ? actual : 0);

            return (
              <div
                key={`${label}-${index}`}
                className="grid min-h-12 grid-cols-[minmax(96px,140px)_1fr_minmax(56px,76px)] items-center gap-3"
              >
                <div className="min-w-0 pr-1 text-xs font-semibold text-slate-700">
                  <span className="block truncate" title={label}>
                    {label}
                  </span>
                </div>

                <div className="group/track relative h-8 rounded-full bg-slate-100/90 shadow-inner">
                  <div className="absolute inset-y-1 left-1 right-1">
                    <div
                      className="relative h-full rounded-full shadow-sm transition-[filter,transform] duration-200 group-hover/track:brightness-105"
                      style={{
                        width: `${widthPct}%`,
                        minWidth: rendered > 0 ? 6 : 0,
                        background: `linear-gradient(90deg, ${darkenHex(color)}, ${color})`,
                      }}
                    />
                  </div>
                  <div className="pointer-events-none absolute right-2 top-1/2 z-10 hidden max-w-[min(240px,70%)] -translate-y-1/2 rounded-lg border border-slate-200 bg-white/95 px-3 py-2 text-xs shadow-lg backdrop-blur-sm group-hover/track:block">
                    <p className="mb-1 truncate font-semibold uppercase tracking-wide text-slate-500">
                      {label}
                    </p>
                    <div className="flex items-center gap-2 whitespace-nowrap">
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: color }}
                      />
                      <span className="truncate text-slate-600">{metricLabel ?? "Value"}</span>
                      <span className="font-semibold tabular-nums text-slate-900">
                        {valueLabel}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="text-right text-xs font-semibold tabular-nums text-slate-700">
                  {valueLabel}
                </div>
              </div>
            );
          })}
        </div>

        <div className="mt-4 grid grid-cols-[minmax(96px,140px)_1fr_minmax(56px,76px)] gap-3 px-1 text-[11px] text-slate-400">
          <span />
          <div className="flex justify-between tabular-nums">
            <span>0</span>
            <span>{formatCompactNumber(maxActual)}</span>
          </div>
          <span />
        </div>
      </div>
    </div>
  );
}

/**
 * Ensure each bar row has a non-empty category string for the X axis.
 * Handles API/nameKey drift (e.g. nameKey "branch_id" while rows only have "name")
 * and numeric dimensions like branch_id so Recharts' category scale does not collapse.
 */
function resolveBarCategoryLabel(
  row: Record<string, unknown>,
  nameKey: string,
  dataKey: string,
  index: number,
): string {
  const primary = row[nameKey];
  if (primary != null && String(primary).trim() !== "") {
    const s = String(primary).trim();
    if (/^branch_id$/i.test(nameKey) && /^\d+$/.test(s)) {
      return `Branch ${s}`;
    }
    return s;
  }
  const named = row.name;
  if (named != null && String(named).trim() !== "") {
    return String(named).trim();
  }
  const lbl = row.label;
  if (lbl != null && String(lbl).trim() !== "") {
    return String(lbl).trim();
  }
  for (const k of Object.keys(row)) {
    if (k === dataKey) continue;
    const v = row[k];
    if (typeof v === "string" && v.trim() !== "") {
      return v.trim();
    }
    if (typeof v === "number" && Number.isFinite(v)) {
      if (/branch/i.test(k)) {
        return `Branch ${v}`;
      }
      return String(v);
    }
  }
  return `Category ${index + 1}`;
}

/** Slightly darken a hex color for the gradient top stop */
function darkenHex(hex: string): string {
  const n = parseInt(hex.replace("#", ""), 16);
  const r = Math.max(0, ((n >> 16) & 0xff) - 30);
  const g = Math.max(0, ((n >> 8) & 0xff) - 30);
  const b = Math.max(0, (n & 0xff) - 30);
  return `#${r.toString(16).padStart(2, "0")}${g.toString(16).padStart(2, "0")}${b.toString(16).padStart(2, "0")}`;
}

function getNiceTickStep(maxValue: number, targetTickCount = 5): number {
  if (!Number.isFinite(maxValue) || maxValue <= 0) return 1;

  const roughStep = maxValue / targetTickCount;
  const magnitude = 10 ** Math.floor(Math.log10(roughStep));
  const normalized = roughStep / magnitude;

  if (normalized <= 1) return magnitude;
  if (normalized <= 2) return 2 * magnitude;
  if (normalized <= 5) return 5 * magnitude;
  return 10 * magnitude;
}


function splitAxisLabel(label: string): string[] {
  const text = label.trim();
  if (!text) return [""];

  const words = text.split(/\s+/);
  if (words.length === 1) return [text];
  if (words.length === 2) return words;

  let bestIndex = 1;
  let bestDelta = Number.POSITIVE_INFINITY;

  for (let i = 1; i < words.length; i += 1) {
    const left = words.slice(0, i).join(" ");
    const right = words.slice(i).join(" ");
    const delta = Math.abs(left.length - right.length);
    if (delta < bestDelta) {
      bestDelta = delta;
      bestIndex = i;
    }
  }

  return [
    words.slice(0, bestIndex).join(" "),
    words.slice(bestIndex).join(" "),
  ];
}

export function BarChartWidget({
  data,
  dataKey,
  nameKey,
  layout = "vertical",
  label,
  xLabel,
  yLabel,
  colorScheme,
  spec,
}: Props) {
  const isHorizontal = layout === "horizontal";
  const gradientIdPrefix = useId().replace(/:/g, "");

  const actualValueKey = `__actual_${dataKey}`;

  const chartData = useMemo(() => {
    const seen = new Map<string, number>();

    // First pass: parse actual numeric values so we can compute the domain max.
    const rowsWithActual = data.map((row, index) => {
      const raw = row[dataKey];
      const n =
        typeof raw === "number" && Number.isFinite(raw) ? raw : Number(raw);
      const actual = Number.isFinite(n) ? n : 0;
      let category = resolveBarCategoryLabel(row, nameKey, dataKey, index);
      if (
        /^\d+$/.test(category) &&
        ((xLabel && /branch/i.test(xLabel)) ||
          Object.keys(row).some((k) => /branch/i.test(k)))
      ) {
        category = `Branch ${category}`;
      }
      return { row, category, actual };
    });

    const maxActual = rowsWithActual.reduce(
      (max, r) => Math.max(max, r.actual),
      0,
    );
    // Sliver width for value=0 rows so the user can see every category in the
    // 5-records claim. Recharts' minPointSize prop only applies to positive
    // values — zero gets skipped — so we floor the rendered value here.
    const sliver = maxActual > 0 ? Math.max(maxActual * 0.012, 0.05) : 1;

    return rowsWithActual.map(({ row, category, actual }) => {
      // Ensure each row has a unique axis key so Recharts does not collapse
      // duplicate display labels (e.g. two rows that both render as "Other").
      const count = seen.get(category) ?? 0;
      seen.set(category, count + 1);
      const axisKey = count === 0 ? category : `${category}​${count}`;
      const rendered = actual > 0 ? actual : sliver;
      return {
        ...row,
        [nameKey]: axisKey,
        [`__${nameKey}__display`]: category,
        [dataKey]: rendered,
        [actualValueKey]: actual,
      };
    });
  }, [data, dataKey, nameKey, xLabel, actualValueKey]);

  const colors: string[] = chartData.map((_, i) => {
    const fromScheme =
      colorScheme.length > 0 ? colorScheme[i % colorScheme.length] : undefined;
    return (
      fromScheme ??
      CHART_COLORS[i % CHART_COLORS.length] ??
      "#6366f1"
    );
  });

  // Derive axis widths from content so labels stay readable without overflow.
  const maxLabelLen = chartData.reduce((max, row) => {
    const val = String(row[nameKey] ?? "");
    return Math.max(max, val.length);
  }, 0);
  const maxMetricTickLen = chartData.reduce((max, row) => {
    const value = formatCompactNumber(Number(row[dataKey] ?? 0));
    return Math.max(max, value.length);
  }, 0);
  const categoryAxisWidth = isHorizontal
    ? Math.max(90, Math.min(200, 24 + maxLabelLen * 7))
    : undefined;
  const valueAxisWidth = isHorizontal
    ? undefined
    : Math.max(54, Math.min(96, 20 + maxMetricTickLen * 7));
  const metricLabel = yLabel ?? label;
  const categoryLabel = xLabel ?? "Category";
  const chartTopMargin = 16;
  const chartRightMargin = 28;
  // Margin is OUTSIDE the YAxis (Recharts reserves YAxis.width separately),
  // so a small buffer is enough; otherwise the bar plot area gets squeezed
  // and labels appear to vanish at the chart edge.
  const chartLeftMargin = isHorizontal ? 8 : Math.max(10, (valueAxisWidth ?? 54) + 8);
  const chartBottomMargin = isHorizontal ? (metricLabel ? 52 : 36) : (categoryLabel ? 74 : 60);

  const valueDomainMax = useMemo(() => {
    const maxVal = chartData.reduce((max, row) => {
      const actual = Number(row[actualValueKey] ?? row[dataKey] ?? 0);
      return Math.max(max, actual);
    }, 0);
    if (!Number.isFinite(maxVal) || maxVal <= 0) return 1;
    return Math.ceil(maxVal * 1.08);
  }, [chartData, dataKey, actualValueKey]);

  const yTickValues = useMemo(() => {
    if (isHorizontal) return [];

    const maxValue = chartData.reduce((max, row) => {
      const actual = Number(row[actualValueKey] ?? row[dataKey] ?? 0);
      return Math.max(max, actual);
    }, 0);

    const step = getNiceTickStep(maxValue);
    const upperBound = Math.max(step, Math.ceil(maxValue / step) * step);
    const ticks: number[] = [];

    for (let tick = 0; tick <= upperBound; tick += step) {
      ticks.push(tick);
    }

    return ticks.reverse();
  }, [chartData, dataKey, actualValueKey, isHorizontal]);

  if (isHorizontal) {
    return (
      <HorizontalBarList
        data={chartData}
        dataKey={dataKey}
        nameKey={nameKey}
        actualValueKey={actualValueKey}
        colors={colors}
        metricLabel={metricLabel}
        categoryLabel={categoryLabel}
        spec={spec}
      />
    );
  }

  return (
    <div className="relative rounded-[28px] bg-gradient-to-b from-white via-white to-slate-50/80 px-4 pb-6 pt-5">
      <div className="h-[400px] w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartData}
            layout={isHorizontal ? "vertical" : "horizontal"}
            margin={{
              top: chartTopMargin,
              right: chartRightMargin,
              left: chartLeftMargin,
              bottom: chartBottomMargin,
            }}
          >
            {/* Per-bar gradient defs */}
            <defs>
              {colors.map((color, i) => (
                <linearGradient
                  key={i}
                  id={`${gradientIdPrefix}_barGrad_${i}`}
                  x1={isHorizontal ? "0" : "0"}
                  y1={isHorizontal ? "0" : "0"}
                  x2={isHorizontal ? "1" : "0"}
                  y2={isHorizontal ? "0" : "1"}
                >
                  <stop offset="0%" stopColor={darkenHex(color)} stopOpacity={1} />
                  <stop offset="100%" stopColor={color} stopOpacity={0.85} />
                </linearGradient>
              ))}
            </defs>

            {spec.show_grid && (
              <CartesianGrid
                stroke="#e2e8f0"
                strokeDasharray="4 4"
                horizontal={!isHorizontal}
                vertical={isHorizontal}
              />
            )}

            {isHorizontal ? (
              <>
                <YAxis
                  type="category"
                  dataKey={nameKey}
                  tickFormatter={(v) => String(v ?? "").replace(/​\d+$/u, "")}
                  tick={{ fontSize: 12, fill: "#334155", fontWeight: 500 }}
                  axisLine={{ stroke: "#cbd5e1", strokeWidth: 1 }}
                  tickLine={false}
                  width={categoryAxisWidth}
                  tickMargin={8}
                  interval={0}
                />
                <XAxis
                  type="number"
                  domain={[0, valueDomainMax]}
                  allowDecimals={false}
                  tick={{ fontSize: 11, fill: "#64748b" }}
                  axisLine={{ stroke: "#cbd5e1", strokeWidth: 1 }}
                  tickLine={{ stroke: "#cbd5e1" }}
                  tickMargin={8}
                  tickFormatter={(v) => formatCompactNumber(Number(v))}
                  label={
                    metricLabel
                      ? {
                          value: metricLabel,
                          position: "insideBottom",
                          offset: -8,
                          style: {
                            fontSize: 11,
                            fill: "#64748b",
                            letterSpacing: "0.14em",
                            textTransform: "uppercase",
                            fontWeight: 600,
                          },
                        }
                      : undefined
                  }
                />
              </>
            ) : (
              <>
                <XAxis
                  type="category"
                  dataKey={nameKey}
                  height={58}
                  tickMargin={10}
                  tick={false}
                  axisLine={{ stroke: "#cbd5e1", strokeWidth: 1 }}
                  tickLine={false}
                  interval={0}
                  label={
                    categoryLabel
                      ? {
                          value: categoryLabel,
                          position: "insideBottom",
                          offset: -12,
                          style: {
                            fontSize: 10,
                            fill: "#94a3b8",
                            letterSpacing: "0.14em",
                            textTransform: "uppercase",
                          },
                        }
                      : undefined
                  }
                />
                <YAxis
                  width={valueAxisWidth}
                  tick={false}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v) => formatCompactNumber(Number(v))}
                  label={
                    metricLabel
                      ? {
                          value: metricLabel,
                          angle: -90,
                          position: "insideLeft",
                          offset: 2,
                          style: {
                            fontSize: 10,
                            fill: "#94a3b8",
                            letterSpacing: "0.14em",
                            textTransform: "uppercase",
                          },
                        }
                      : undefined
                  }
                />
              </>
            )}

            <Tooltip
              content={
                <CustomTooltip
                  metricLabel={metricLabel}
                  nameKey={nameKey}
                  dataKey={dataKey}
                  actualValueKey={actualValueKey}
                />
              }
              cursor={false}
            />

            {spec.show_legend && metricLabel && (
              <Legend
                payload={[
                  {
                    value: metricLabel,
                    type: "rect",
                    color: colors[0] ?? CHART_COLORS[0],
                  },
                ]}
                iconSize={10}
                wrapperStyle={{ fontSize: 12, paddingTop: 8, color: "#6b7280" }}
              />
            )}

            <Bar
              dataKey={dataKey}
              radius={isHorizontal ? [0, 6, 6, 0] : [6, 6, 0, 0]}
              animationDuration={spec.animate ? 900 : 0}
              maxBarSize={isHorizontal ? 36 : 52}
              minPointSize={3}
            >
              {chartData.map((row, i) => (
                <Cell
                  key={String(row[nameKey] ?? i)}
                  fill={`url(#${gradientIdPrefix}_barGrad_${i})`}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
        {!isHorizontal && (
          <>
            <div
              className="pointer-events-none absolute text-[11px] font-medium text-slate-500"
              style={{
                top: chartTopMargin,
                bottom: chartBottomMargin,
                left: 10,
                width: Math.max(52, chartLeftMargin - 18),
              }}
            >
              <div className="flex h-full flex-col justify-between">
                {yTickValues.map((tick) => (
                  <div
                    key={tick}
                    className="flex justify-end pr-3 leading-none tabular-nums"
                  >
                    {formatCompactNumber(tick)}
                  </div>
                ))}
              </div>
            </div>

            <div
              className="pointer-events-none absolute"
              style={{
                left: chartLeftMargin,
                right: chartRightMargin,
                bottom: categoryLabel ? 30 : 36,
              }}
            >
              <div className="flex items-start justify-between gap-2">
                {chartData.map((row, index) => (
                  <div
                    key={String(row[nameKey] ?? index)}
                    className="flex min-w-0 flex-1 justify-center px-1 text-center"
                  >
                    <div
                      className="max-w-[110px] text-[11px] font-medium leading-tight text-slate-500"
                      title={String(row[nameKey] ?? "")}
                    >
                      {splitAxisLabel(String(row[nameKey] ?? "")).map((part) => (
                        <div key={part} className="truncate">
                          {part}
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
