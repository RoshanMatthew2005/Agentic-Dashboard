import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { WidgetSpec } from "@/types/widget";
import { formatCompactNumber } from "@/utils/formatters";

interface BarConfig {
  dataKey: string;
  name: string;
  color: string;
}

interface Props {
  data: Record<string, unknown>[];
  bars: BarConfig[];
  nameKey: string;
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
  const total = payload.reduce((s, e) => s + (e.value ?? 0), 0);
  return (
    <div className="rounded-xl border border-gray-100 bg-white/95 px-3.5 py-3 shadow-xl backdrop-blur-sm">
      <p className="mb-2 text-xs font-semibold text-gray-700">{label}</p>
      {payload.map((entry, i) => (
        <div key={i} className="flex items-center gap-2 text-xs">
          <span
            className="h-2.5 w-2.5 rounded-full"
            style={{ backgroundColor: entry.color }}
          />
          <span className="text-gray-500">{entry.name}</span>
          <span className="ml-auto pl-4 font-semibold text-gray-900">
            {formatCompactNumber(Number(entry.value ?? 0))}
          </span>
        </div>
      ))}
      {payload.length > 1 && (
        <div className="mt-2 border-t border-gray-100 pt-1.5 text-xs">
          <span className="text-gray-400">Total: </span>
          <span className="font-semibold text-gray-900">
            {formatCompactNumber(total)}
          </span>
        </div>
      )}
    </div>
  );
}

export function StackedBarWidget({
  data,
  bars,
  nameKey,
  spec,
  colorScheme: _unusedColorScheme,
}: Props) {
  void _unusedColorScheme;
  return (
    <ResponsiveContainer width="100%" height={400}>
      <BarChart data={data} margin={{ top: 12, right: 28, left: 12, bottom: 36 }}>
        {spec.show_grid && (
          <CartesianGrid
            stroke="#e2e8f0"
            strokeDasharray="4 4"
            vertical={false}
          />
        )}
        <XAxis
          dataKey={nameKey}
          tick={{ fontSize: 12, fill: "#374151" }}
          axisLine={{ stroke: "#e5e7eb" }}
          tickLine={false}
          interval={0}
        />
        <YAxis
          tick={{ fontSize: 11, fill: "#6b7280" }}
          axisLine={false}
          tickLine={false}
          tickFormatter={(v: number) => formatCompactNumber(v)}
        />
        <Tooltip content={<CustomTooltip />} cursor={{ fill: "#f8fafc" }} />
        {spec.show_legend && (
          <Legend
            iconType="circle"
            iconSize={8}
            wrapperStyle={{ fontSize: 12, paddingTop: 14, color: "#6b7280" }}
          />
        )}
        {bars.map((bar, i) => (
          <Bar
            key={bar.dataKey}
            dataKey={bar.dataKey}
            name={bar.name}
            stackId="stack"
            fill={bar.color}
            radius={i === bars.length - 1 ? [6, 6, 0, 0] : [0, 0, 0, 0]}
            animationDuration={spec.animate ? 900 : 0}
            maxBarSize={52}
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
