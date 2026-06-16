import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useMemo } from "react";
import type { WidgetSpec } from "@/types/widget";
import { CHART_COLORS } from "@/utils/colors";
import { formatCompactNumber } from "@/utils/formatters";

interface Props {
  data: Record<string, unknown>[];
  xKey: string;
  yKey: string;
  xLabel?: string;
  yLabel?: string;
  colorScheme: string[];
  spec: WidgetSpec;
}

function CustomTooltip({
  active,
  payload,
  xAxisLabel,
  yAxisLabel,
  xKey,
  yKey,
}: {
  active?: boolean;
  payload?: { payload?: Record<string, unknown> }[];
  xAxisLabel?: string;
  yAxisLabel?: string;
  xKey: string;
  yKey: string;
}) {
  if (!active || !payload?.length) return null;
  const p = payload[0]?.payload;
  if (!p) return null;
  const rawLabel = p.label;
  const label =
    typeof rawLabel === "string"
      ? rawLabel.trim()
      : typeof rawLabel === "number"
        ? String(rawLabel)
        : undefined;
  const showLabel =
    Boolean(label) &&
    !(
      (label!.startsWith("{") && label!.endsWith("}")) ||
      (label!.startsWith("[") && label!.endsWith("]"))
    );
  const x = p[xKey];
  const y = p[yKey];
  return (
    <div className="rounded-xl border border-gray-100 bg-white/95 px-4 py-3 shadow-xl backdrop-blur-sm">
      {showLabel && (
        <p className="mb-2 text-xs font-semibold text-gray-900">{label}</p>
      )}
      <div className="space-y-1 text-xs text-gray-500">
        <p>
          {xAxisLabel ?? "X"}:{" "}
          <span className="font-semibold text-gray-900">
            {formatCompactNumber(Number(x ?? 0))}
          </span>
        </p>
        <p>
          {yAxisLabel ?? "Y"}:{" "}
          <span className="font-semibold text-gray-900">
            {formatCompactNumber(Number(y ?? 0))}
          </span>
        </p>
      </div>
    </div>
  );
}

export function ScatterWidget({
  data,
  xKey,
  yKey,
  xLabel,
  yLabel,
  colorScheme,
  spec,
}: Props) {
  const color = colorScheme[0] ?? CHART_COLORS[0];
  const sanitizedData = useMemo(() => {
    const toNumber = (value: unknown): number | null => {
      if (typeof value === "number" && Number.isFinite(value)) return value;
      if (typeof value === "string") {
        const parsed = Number(value.trim().replace(/,/g, ""));
        return Number.isFinite(parsed) ? parsed : null;
      }
      return null;
    };

    return data
      .map((row) => {
        const x = toNumber(row[xKey]);
        const y = toNumber(row[yKey]);
        if (x === null || y === null) return null;
        return { ...row, [xKey]: x, [yKey]: y };
      })
      .filter((row): row is Record<string, unknown> => row !== null);
  }, [data, xKey, yKey]);

  return (
    <ResponsiveContainer width="100%" height={400}>
      <ScatterChart margin={{ top: 12, right: 28, left: 12, bottom: 36 }}>
        {spec.show_grid && (
          <CartesianGrid stroke="#e2e8f0" strokeDasharray="4 4" />
        )}
        <XAxis
          type="number"
          dataKey={xKey}
          name={xLabel}
          tick={{ fontSize: 11, fill: "#9ca3af" }}
          axisLine={{ stroke: "#e5e7eb" }}
          tickLine={false}
          tickFormatter={(v: number) => formatCompactNumber(Number(v))}
          label={
            xLabel
              ? {
                  value: xLabel,
                  position: "insideBottom",
                  offset: -12,
                  style: { fontSize: 11, fill: "#9ca3af" },
                }
              : undefined
          }
        />
        <YAxis
          type="number"
          dataKey={yKey}
          name={yLabel}
          tick={{ fontSize: 11, fill: "#9ca3af" }}
          axisLine={false}
          tickLine={false}
          tickFormatter={(v: number) => formatCompactNumber(Number(v))}
          label={
            yLabel
              ? {
                  value: yLabel,
                  angle: -90,
                  position: "insideLeft",
                  style: { fontSize: 11, fill: "#9ca3af" },
                }
              : undefined
          }
        />
        <Tooltip
          content={
            <CustomTooltip
              xAxisLabel={xLabel}
              yAxisLabel={yLabel}
              xKey={xKey}
              yKey={yKey}
            />
          }
          cursor={{ strokeDasharray: "3 3" }}
        />
        <Scatter
          data={sanitizedData}
          fill={color}
          fillOpacity={0.75}
          animationDuration={spec.animate ? 900 : 0}
        />
      </ScatterChart>
    </ResponsiveContainer>
  );
}
