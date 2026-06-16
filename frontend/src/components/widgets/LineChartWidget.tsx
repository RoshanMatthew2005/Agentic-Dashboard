import { useEffect, useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { WidgetSpec } from "@/types/widget";
import { CHART_COLORS } from "@/utils/colors";
import { formatCompactNumber } from "@/utils/formatters";

/** Max x-axis categories per page for line trends */
const LINE_CHART_POINTS_PER_PAGE = 6;

interface LineConfig {
  dataKey: string;
  name: string;
  color: string;
}

interface Props {
  data: Record<string, unknown>[];
  lines: LineConfig[];
  xKey: string;
  xLabel?: string;
  yLabel?: string;
  colorScheme: string[];
  spec: WidgetSpec;
}

interface TooltipPayloadEntry {
  color?: string;
  name?: string;
  value?: number;
}

function CustomTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: TooltipPayloadEntry[];
  label?: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border border-gray-100 bg-white/95 px-3.5 py-3 shadow-xl backdrop-blur-sm">
      <p className="mb-2 text-xs font-semibold text-gray-700">{label}</p>
      {payload.map((entry, i) => (
        <div key={i} className="flex items-center gap-2 text-xs">
          <span
            className="h-2.5 w-2.5 rounded-full ring-2 ring-white"
            style={{ backgroundColor: entry.color }}
          />
          <span className="text-gray-500">{entry.name}</span>
          <span className="ml-auto pl-4 font-semibold text-gray-900">
            {formatCompactNumber(Number(entry.value ?? 0))}
          </span>
        </div>
      ))}
    </div>
  );
}

/**
 * Split backend-style date labels ("Jan 2025", "January 2025") into month + year lines.
 * Falls back to a single line for non-matching labels.
 */
function splitLabelForAxis(label: unknown): { line1: string; line2?: string } {
  const s = String(label ?? "").trim();
  const abbrev = s.match(/^([A-Za-z]{3})\s+(\d{4})$/);
  const abM = abbrev?.[1];
  const abY = abbrev?.[2];
  if (abM && abY) return { line1: abM, line2: abY };
  const fullMonth = s.match(/^([A-Za-z][a-z]+)\s+(\d{4})$/);
  const fmM = fullMonth?.[1];
  const fmY = fullMonth?.[2];
  if (fmM && fmY) return { line1: fmM, line2: fmY };
  return { line1: s };
}

type XAxisTickProps = {
  x?: number;
  y?: number;
  payload?: { value?: unknown };
};

function LineXAxisTick({ x = 0, y = 0, payload }: XAxisTickProps) {
  const { line1, line2 } = splitLabelForAxis(payload?.value);
  if (line2 !== undefined) {
    return (
      <g transform={`translate(${x},${y})`}>
        <text
          textAnchor="middle"
          fill="#374151"
          fontSize={12}
          className="recharts-cartesian-axis-tick-value"
        >
          <tspan x={0} dy={10}>
            {line1}
          </tspan>
          <tspan x={0} dy={14}>
            {line2}
          </tspan>
        </text>
      </g>
    );
  }
  return (
    <g transform={`translate(${x},${y})`}>
      <text
        textAnchor="middle"
        fill="#374151"
        fontSize={12}
        dy={10}
        className="recharts-cartesian-axis-tick-value"
      >
        {line1}
      </text>
    </g>
  );
}

export function LineChartWidget({
  data,
  lines,
  xKey,
  xLabel,
  yLabel,
  spec,
  colorScheme: _unusedColorScheme,
}: Props) {
  void _unusedColorScheme;

  const rows = useMemo(
    () => (Array.isArray(data) ? data : []),
    [data],
  );

  const totalPoints = rows.length;
  const pageCount = Math.max(
    1,
    Math.ceil(totalPoints / LINE_CHART_POINTS_PER_PAGE),
  );

  const [pageIndex, setPageIndex] = useState(0);

  const dataSignature = useMemo(() => {
    if (totalPoints === 0) return "0";
    const first = rows[0]?.[xKey];
    const last = rows[totalPoints - 1]?.[xKey];
    return `${totalPoints}:${String(first)}:${String(last)}`;
  }, [rows, totalPoints, xKey]);

  useEffect(() => {
    setPageIndex(0);
  }, [dataSignature]);

  useEffect(() => {
    if (pageIndex >= pageCount) {
      setPageIndex(Math.max(0, pageCount - 1));
    }
  }, [pageIndex, pageCount]);

  const start = pageIndex * LINE_CHART_POINTS_PER_PAGE;
  const visibleData = useMemo(
    () => rows.slice(start, start + LINE_CHART_POINTS_PER_PAGE),
    [rows, start],
  );

  const showPager = totalPoints > LINE_CHART_POINTS_PER_PAGE;
  const bottomMargin = xLabel ? 34 : 28;

  return (
    <div className="space-y-3 pt-2">
      <ResponsiveContainer width="100%" height={430}>
        <AreaChart
          data={visibleData}
          margin={{
            top: spec.show_legend ? 38 : 22,
            right: 28,
            left: yLabel ? 24 : 12,
            bottom: bottomMargin,
          }}
        >
          <defs>
            {lines.map((line, i) => {
              const color = line.color || CHART_COLORS[i % CHART_COLORS.length];
              return (
                <linearGradient
                  key={line.dataKey}
                  id={`lineGrad_${line.dataKey}`}
                  x1="0"
                  y1="0"
                  x2="0"
                  y2="1"
                >
                  <stop offset="5%" stopColor={color} stopOpacity={0.18} />
                  <stop offset="95%" stopColor={color} stopOpacity={0.01} />
                </linearGradient>
              );
            })}
          </defs>

          {spec.show_grid && (
            <CartesianGrid
              stroke="#e2e8f0"
              strokeDasharray="4 4"
              vertical={false}
            />
          )}

          <XAxis
            dataKey={xKey}
            axisLine={{ stroke: "#e5e7eb" }}
            tickLine={false}
            interval={0}
            tick={LineXAxisTick}
            height={60}
            label={
              xLabel
                ? {
                    value: xLabel,
                    position: "insideBottom",
                    offset: -2,
                    style: { fontSize: 11, fill: "#9ca3af" },
                  }
                : undefined
            }
          />
          <YAxis
            tick={{ fontSize: 11, fill: "#6b7280" }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v: number) => formatCompactNumber(Number(v))}
            label={
              yLabel
                ? {
                    value: yLabel,
                    angle: -90,
                    position: "insideLeft",
                    offset: 4,
                    style: { fontSize: 11, fill: "#9ca3af" },
                  }
                : undefined
            }
          />

          <Tooltip
            content={<CustomTooltip />}
            cursor={{ stroke: "#e2e8f0", strokeWidth: 1 }}
          />

          {spec.show_legend && (
            <Legend
              align="right"
              verticalAlign="top"
              layout="horizontal"
              iconType="circle"
              iconSize={8}
              height={20}
              wrapperStyle={{
                fontSize: 12,
                paddingTop: 0,
                color: "#6b7280",
              }}
            />
          )}

          {lines.map((line, i) => {
            const color = line.color || CHART_COLORS[i % CHART_COLORS.length];
            return (
              <Area
                key={line.dataKey}
                type="monotone"
                dataKey={line.dataKey}
                name={line.name}
                stroke={color}
                strokeWidth={2.5}
                fill={`url(#lineGrad_${line.dataKey})`}
                dot={{ r: 3.5, fill: color, strokeWidth: 2, stroke: "#fff" }}
                activeDot={{
                  r: 6,
                  strokeWidth: 2,
                  stroke: "#fff",
                  fill: color,
                }}
                animationDuration={spec.animate ? 900 : 0}
              />
            );
          })}
        </AreaChart>
      </ResponsiveContainer>

      {showPager && (
        <div className="flex flex-wrap items-center justify-center gap-3 px-1 text-sm text-gray-600">
          <button
            type="button"
            disabled={pageIndex <= 0}
            onClick={() => setPageIndex((p) => Math.max(0, p - 1))}
            className="rounded-lg border border-gray-200 bg-white px-3 py-1.5 font-medium text-gray-800 shadow-sm transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Previous
          </button>
          <span className="tabular-nums text-gray-500">
            Page {pageIndex + 1} of {pageCount}
            <span className="ml-1 text-xs text-gray-400">
              ({start + 1}
              {"\u2013"}
              {Math.min(start + visibleData.length, totalPoints)} of{" "}
              {totalPoints})
            </span>
          </span>
          <button
            type="button"
            disabled={pageIndex >= pageCount - 1}
            onClick={() =>
              setPageIndex((p) => Math.min(pageCount - 1, p + 1))
            }
            className="rounded-lg border border-gray-200 bg-white px-3 py-1.5 font-medium text-gray-800 shadow-sm transition hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
