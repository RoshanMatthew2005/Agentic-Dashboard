import { useMemo } from "react";

interface Props {
  data: Record<string, unknown>[];
  xKey: string;
  yKey: string;
  valueKey: string;
  xLabel?: string;
  yLabel?: string;
  colorScheme: string[];
}

function interpolateColor(value: number, min: number, max: number): string {
  if (max === min) return "rgb(219, 234, 254)";
  const t = (value - min) / (max - min);
  const r = Math.round(239 + (37 - 239) * t);
  const g = Math.round(246 + (99 - 246) * t);
  const b = Math.round(255 + (235 - 255) * t);
  return `rgb(${r}, ${g}, ${b})`;
}

export function HeatmapWidget({
  data,
  xKey,
  yKey,
  valueKey,
  xLabel: _xl,
  yLabel: _yl,
  colorScheme: _cs,
}: Props) {
  void _xl;
  void _yl;
  void _cs;
  const { xLabels, yLabels, grid, min, max } = useMemo(() => {
    const xs = new Set<string>();
    const ys = new Set<string>();
    const map = new Map<string, number>();
    let lo = Infinity;
    let hi = -Infinity;

    for (const row of data) {
      const x = String(row[xKey] ?? "");
      const y = String(row[yKey] ?? "");
      const v = Number(row[valueKey] ?? 0);
      xs.add(x);
      ys.add(y);
      map.set(`${x}__${y}`, v);
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }

    return {
      xLabels: Array.from(xs),
      yLabels: Array.from(ys),
      grid: map,
      min: lo === Infinity ? 0 : lo,
      max: hi === -Infinity ? 0 : hi,
    };
  }, [data, xKey, yKey, valueKey]);

  if (xLabels.length === 0 || yLabels.length === 0) {
    return (
      <p className="py-8 text-center text-sm text-gray-400">No heatmap data</p>
    );
  }

  return (
    <div className="space-y-4">
      <div className="overflow-x-auto rounded-xl border border-gray-100 bg-white/80 p-3 shadow-sm backdrop-blur-sm">
        <table
          className="w-full table-fixed border-separate"
          style={{ borderSpacing: 3 }}
        >
          <colgroup>
            <col className="w-24" />
            {xLabels.map((x) => (
              <col key={`col-${x}`} />
            ))}
          </colgroup>
          <thead>
            <tr>
              {/* Empty corner cell */}
              <th className="px-2 py-1.5 text-right text-[11px] text-gray-300" />
              {xLabels.map((x) => (
                <th
                  key={x}
                  className="rounded-md bg-slate-50 px-2 py-1.5 text-center text-[11px] font-semibold uppercase leading-tight tracking-wide text-gray-500"
                >
                  <span className="block whitespace-normal break-words">{x}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {yLabels.map((y) => (
              <tr key={y}>
                <td className="rounded-md bg-slate-50 px-2.5 py-1.5 text-right text-[11px] font-semibold text-gray-500">
                  <span className="block truncate" title={y}>
                    {y}
                  </span>
                </td>
                {xLabels.map((x) => {
                  const val = grid.get(`${x}__${y}`) ?? 0;
                  const bg = interpolateColor(val, min, max);
                  const intensity = (val - min) / (max - min || 1);
                  const textColor = intensity > 0.5 ? "#fff" : "#1e40af";
                  return (
                    <td
                      key={x}
                      className="cursor-default rounded-lg px-2 py-2.5 text-center text-[11px] font-semibold shadow-sm transition-transform duration-100 hover:scale-110 hover:shadow-md"
                      style={{ backgroundColor: bg, color: textColor }}
                      title={`${y} / ${x}: ${val.toLocaleString()}`}
                    >
                      {typeof val === "number" ? val.toLocaleString() : val}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Gradient legend */}
      <div className="flex items-center justify-center gap-3">
        <span className="text-[11px] font-medium text-gray-400">
          {min.toLocaleString()}
        </span>
        <div
          className="h-2.5 w-40 rounded-full shadow-sm"
          style={{
            background: `linear-gradient(to right, ${interpolateColor(min, min, max)}, ${interpolateColor(max, min, max)})`,
          }}
        />
        <span className="text-[11px] font-medium text-gray-400">
          {max.toLocaleString()}
        </span>
      </div>
    </div>
  );
}
