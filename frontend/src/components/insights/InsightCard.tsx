import {
  AlertTriangle,
  CheckCircle2,
  Info,
  Minus,
  TrendingDown,
  TrendingUp,
  XCircle,
} from "lucide-react";
import type { InsightCard as InsightCardType } from "@/types/api";
import {
  DELTA_COLORS,
  getSeverityBgColor,
  getSeverityColor,
} from "@/utils/colors";

interface InsightCardProps {
  insight: InsightCardType;
}

function DeltaIcon({ direction }: { direction: string }) {
  if (direction === "up") return <TrendingUp className="h-3 w-3" />;
  if (direction === "down") return <TrendingDown className="h-3 w-3" />;
  return <Minus className="h-3 w-3" />;
}

function SeverityIcon({ severity }: { severity: string }) {
  const cls = "h-3.5 w-3.5 shrink-0";
  if (severity === "positive") return <CheckCircle2 className={cls} />;
  if (severity === "negative") return <XCircle className={cls} />;
  if (severity === "warning") return <AlertTriangle className={cls} />;
  return <Info className={cls} />;
}

function formatDelta(delta: number, direction: string | null): string {
  const abs = Math.abs(delta);
  const sign = direction === "up" ? "+" : direction === "down" ? "-" : "";
  return `${sign}${abs.toFixed(1)}%`;
}

export function InsightCard({ insight }: InsightCardProps) {
  const { title, body, severity, metric, delta, delta_direction } = insight;

  const borderColor = getSeverityColor(severity);
  const bgColor = getSeverityBgColor(severity);
  const deltaColor =
    DELTA_COLORS[delta_direction as keyof typeof DELTA_COLORS] ??
    DELTA_COLORS.flat;

  return (
    <div
      className="rounded-xl border bg-white p-4 shadow-sm transition-shadow duration-200 hover:shadow-md"
      style={{
        borderLeftWidth: "3px",
        borderLeftColor: borderColor,
        backgroundColor: bgColor,
      }}
    >
      <div className="space-y-1.5">
        <div className="flex items-start gap-1.5">
          <span style={{ color: borderColor }}>
            <SeverityIcon severity={severity} />
          </span>
          <p className="text-sm font-semibold leading-snug text-gray-900">
            {title}
          </p>
        </div>

        <p className="text-xs leading-relaxed text-gray-600">{body}</p>

        {metric && (
          <span
            className="inline-block rounded-md px-2 py-0.5 text-[11px] font-medium"
            style={{ color: borderColor, backgroundColor: `${borderColor}15` }}
          >
            {metric}
          </span>
        )}

        {delta != null && delta_direction != null && (
          <div
            className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium"
            style={{
              color: deltaColor,
              backgroundColor: `${deltaColor}18`,
            }}
          >
            <DeltaIcon direction={delta_direction} />
            <span>{formatDelta(delta, delta_direction)}</span>
          </div>
        )}
      </div>
    </div>
  );
}
