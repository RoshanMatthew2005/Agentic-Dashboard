import { Lightbulb } from "lucide-react";
import type { InsightCard as InsightCardType } from "@/types/api";
import { InsightCard } from "./InsightCard";

interface InsightPanelProps {
  insights: InsightCardType[];
  /** data_table: two-column card grid; other widgets keep a single column */
  widgetType?: string;
}

export function InsightPanel({ insights, widgetType }: InsightPanelProps) {
  const insightGridClass =
    widgetType === "data_table"
      ? "grid grid-cols-1 gap-3 sm:grid-cols-2"
      : "grid grid-cols-1 gap-3";
  return (
    <div className="flex h-full flex-col gap-3">
      <div className="flex items-center gap-2">
        <Lightbulb className="h-4 w-4 text-amber-500" />
        <span className="text-sm font-semibold text-gray-700">AI Insights</span>
        {insights.length > 0 && (
          <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700">
            {insights.length}
          </span>
        )}
      </div>

      {insights.length === 0 ? (
        <p className="py-4 text-center text-xs text-gray-400">
          No insights for this result
        </p>
      ) : (
        <div className={insightGridClass}>
          {insights.map((insight, index) => (
            <InsightCard key={`${insight.title}-${index}`} insight={insight} />
          ))}
        </div>
      )}
    </div>
  );
}
