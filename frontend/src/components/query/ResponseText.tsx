import { CheckCircle2, Clock, Sparkles } from "lucide-react";
import type { QualitySummary } from "@/types/api";
import { getQualityColor } from "@/utils/colors";
import { formatDuration } from "@/utils/formatters";

interface ResponseTextProps {
  text: string;
  qualitySummary: unknown;
  durationMs: number;
  /** When false, hides quality/duration row (e.g. archived turns from server history). */
  showMeta?: boolean;
}

function getOverallQuality(summary: unknown): string {
  if (
    summary &&
    typeof summary === "object" &&
    "overall_quality" in summary &&
    typeof (summary as QualitySummary).overall_quality === "string"
  ) {
    return (summary as QualitySummary).overall_quality;
  }
  return "unknown";
}

export function ResponseText({
  text,
  qualitySummary,
  durationMs,
  showMeta = true,
}: ResponseTextProps) {
  const quality = getOverallQuality(qualitySummary);
  const qualityColor = getQualityColor(quality);

  return (
    <div className="rounded-2xl border border-gray-100 bg-white p-5 shadow-sm">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-blue-500 to-violet-500">
          <Sparkles className="h-3.5 w-3.5 text-white" />
        </div>
        <div className="flex-1 space-y-2">
          <p className="text-sm leading-relaxed text-gray-700">{text}</p>
          {showMeta && (
            <div className="flex items-center gap-3 text-[11px] text-gray-400">
              <span className="inline-flex items-center gap-1">
                <CheckCircle2 className="h-3 w-3" style={{ color: qualityColor }} />
                <span
                  className="capitalize"
                  style={{ color: qualityColor }}
                >
                  {quality}
                </span>
                <span className="text-gray-400">quality</span>
              </span>
              <span className="inline-flex items-center gap-1">
                <Clock className="h-3 w-3" />
                {formatDuration(durationMs)}
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
