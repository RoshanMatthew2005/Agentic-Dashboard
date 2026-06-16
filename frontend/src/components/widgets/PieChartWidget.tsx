import { useMemo } from "react";
import {
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import type { WidgetSpec } from "@/types/widget";
import { CHART_COLORS } from "@/utils/colors";
import { formatCompactNumber } from "@/utils/formatters";

interface PieDataItem {
  name: string;
  value: number;
}

interface PieSlicePayload extends PieDataItem {
  totalForPercentage?: number;
  fill?: string;
}

interface Props {
  /** Raw rows from the API — may use any key names. */
  data: Record<string, unknown>[];
  /** Key to use as the slice label (defaults to "name"). */
  nameKey?: string;
  /** Key to use as the slice value (defaults to "value"). */
  valueKey?: string;
  colorScheme: string[];
  spec: WidgetSpec;
}

function CustomTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { name?: string; value?: number; payload?: PieSlicePayload }[];
}) {
  if (!active || !payload?.length) return null;
  const entry = payload[0];
  if (!entry) return null;
  const total = entry.payload?.totalForPercentage ?? 0;
  const value = Number(entry.value ?? 0);
  const pct = total > 0 ? ((value / total) * 100).toFixed(1) : "0";
  return (
    <div className="rounded-xl border border-gray-100 bg-white/95 px-3.5 py-3 shadow-xl backdrop-blur-sm">
      <div className="flex items-center gap-2 text-xs">
        <span
          className="h-2.5 w-2.5 rounded-full ring-2 ring-white"
          style={{ backgroundColor: entry.payload?.fill }}
        />
        <span className="font-semibold text-gray-900">{entry.name}</span>
      </div>
      <p className="mt-1.5 text-xs text-gray-500">
        {formatCompactNumber(value)}{" "}
        <span className="font-medium text-gray-700">({pct}%)</span>
      </p>
    </div>
  );
}

function renderCustomLabel({
  cx,
  cy,
  midAngle,
  innerRadius,
  outerRadius,
  percent,
}: {
  cx: number;
  cy: number;
  midAngle: number;
  innerRadius: number;
  outerRadius: number;
  percent: number;
}) {
  if (percent < 0.05) return null;
  const RADIAN = Math.PI / 180;
  const radius = innerRadius + (outerRadius - innerRadius) * 0.5;
  const x = cx + radius * Math.cos(-midAngle * RADIAN);
  const y = cy + radius * Math.sin(-midAngle * RADIAN);
  return (
    <text
      x={x}
      y={y}
      fill="#fff"
      textAnchor="middle"
      dominantBaseline="central"
      fontSize={11}
      fontWeight={600}
    >
      {(percent * 100).toFixed(0)}%
    </text>
  );
}

export function PieChartWidget({
  data: rawData,
  colorScheme,
  spec,
  nameKey,
  valueKey,
}: Props) {
  // Remap raw data to {name, value} using nameKey/valueKey props when they
  // differ from the defaults, so the chart renders regardless of key names.
  const data: PieDataItem[] = useMemo(() => {
    const nk = nameKey ?? "name";
    const vk = valueKey ?? "value";
    return rawData.map((d) => {
      const raw = d as Record<string, unknown>;
      return {
        name: String(raw[nk] ?? raw["name"] ?? ""),
        value: Number(raw[vk] ?? raw["value"] ?? 0),
      };
    });
  }, [rawData, nameKey, valueKey]);

  const total = data.reduce((sum, d) => sum + (d.value ?? 0), 0);
  const enriched: PieSlicePayload[] = data.map((d) => ({
    ...d,
    totalForPercentage: total,
  }));
  const colors =
    colorScheme.length >= data.length
      ? colorScheme
      : [...CHART_COLORS];

  return (
    <ResponsiveContainer width="100%" height={400}>
      <PieChart>
        <Pie
          data={enriched}
          dataKey="value"
          nameKey="name"
          cx="42%"
          cy="48%"
          innerRadius={75}
          outerRadius={135}
          paddingAngle={3}
          label={renderCustomLabel}
          labelLine={false}
          animationDuration={spec.animate ? 800 : 0}
          stroke="none"
        >
          {enriched.map((_, i) => (
            <Cell key={i} fill={colors[i % colors.length]} />
          ))}
        </Pie>
        <Tooltip content={<CustomTooltip />} />
        {spec.show_legend && (
          <Legend
            iconType="circle"
            iconSize={8}
            layout="vertical"
            verticalAlign="middle"
            align="right"
            wrapperStyle={{ fontSize: 12, lineHeight: "24px" }}
          />
        )}
      </PieChart>
    </ResponsiveContainer>
  );
}
