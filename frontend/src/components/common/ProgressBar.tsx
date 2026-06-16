import { useQueryStore } from "@/store/queryStore";

const AGENT_LABELS: Record<string, string> = {
  nlu: "Understanding your question",
  context: "Enriching context",
  schema: "Looking up database schema",
  planner: "Planning query strategy",
  sql_gen: "Generating SQL",
  validator: "Validating security",
  executor: "Executing database queries",
  quality: "Checking data quality",
  normalizer: "Normalizing results",
  insight: "Generating insights",
  widget_select: "Selecting visualization",
  data_mapper: "Mapping data to chart",
  render_prep: "Preparing render",
  audit: "Logging audit trail",
  response: "Composing response",
};

export function ProgressBar() {
  const progress = useQueryStore((s) => s.progress);
  const isLoading = useQueryStore((s) => s.isLoading);

  if (!isLoading || !progress) return null;

  const percentage = progress.percentage ?? Math.round((progress.step / progress.total) * 100);
  const agentLabel = AGENT_LABELS[progress.agent] ?? progress.agent;
  const isFailed = progress.status === "failed";
  const isFirstStep = progress.step === 1 && progress.status === "running";

  return (
    <div className="space-y-2 rounded-xl border border-gray-100 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-gray-700">
          {isFailed ? `Step ${progress.step} failed` : `${agentLabel}...`}
        </span>
        <span className="text-xs tabular-nums text-gray-400">
          Step {progress.step}/{progress.total}
        </span>
      </div>

      <div className="relative h-2 w-full overflow-hidden rounded-full bg-gray-100">
        <div
          className={`h-full rounded-full transition-all duration-500 ease-out ${
            isFailed
              ? "bg-red-500"
              : "bg-gradient-to-r from-blue-500 to-violet-500"
          }`}
          style={{ width: `${percentage}%` }}
        />
        {isFirstStep && (
          <div className="absolute inset-0 -translate-x-full animate-shimmer rounded-full bg-gradient-to-r from-transparent via-white/40 to-transparent" />
        )}
      </div>

      <div className="flex items-center justify-between text-[11px] text-gray-400">
        <span>
          {isFailed
            ? "Check your query and try again"
            : progress.status === "running"
              ? "Processing"
              : "Completed"}
        </span>
        <span className="tabular-nums">{percentage}%</span>
      </div>
    </div>
  );
}
