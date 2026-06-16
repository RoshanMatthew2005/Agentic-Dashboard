import { useMemo } from "react";
import { Lightbulb } from "lucide-react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorDisplay } from "@/components/common/ErrorDisplay";
import { ProgressBar } from "@/components/common/ProgressBar";
import { ChatThread } from "@/components/chat/ChatThread";
import { QueryInput } from "@/components/query/QueryInput";
import { useQueryStore } from "@/store/queryStore";
import { getLatestFollowUp } from "@/utils/latestFollowUp";

export function DashboardPage() {
  const messages = useQueryStore((s) => s.messages);
  const error = useQueryStore((s) => s.error);
  const isLoading = useQueryStore((s) => s.isLoading);
  const clearResult = useQueryStore((s) => s.clearResult);
  const applyFollowUp = useQueryStore((s) => s.applyFollowUp);

  const latestFollowUp = useMemo(
    () => getLatestFollowUp(messages, isLoading),
    [messages, isLoading],
  );

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Full-width scroll region so the scrollbar sits at the right viewport edge */}
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-6xl px-4 py-4 sm:px-6">
          {messages.length === 0 && !isLoading ? (
            <div className="flex min-h-[40vh] flex-col items-center justify-center px-2">
              <EmptyState
                title="Ask anything about your loan data"
                message="Your conversation stays in one thread. Use New Chat in the sidebar to start fresh."
              />
            </div>
          ) : (
            <ChatThread messages={messages} />
          )}
        </div>
      </div>

      {/* Bottom input bar — same max-width as content above */}
      <div className="shrink-0 border-t border-gray-200/60 bg-gradient-to-t from-white via-white to-transparent">
        <div className="mx-auto max-w-6xl px-4 pb-4 pt-3 sm:px-6">
          <div className="space-y-3">
            {error && !isLoading && (
              <ErrorDisplay message={error} onRetry={clearResult} />
            )}
            <ProgressBar />
            {latestFollowUp && (
              <div className="flex items-start gap-2 px-0.5">
                <Lightbulb className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" />
                <button
                  type="button"
                  onClick={() => applyFollowUp(latestFollowUp)}
                  className="text-left rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm leading-snug text-amber-800 transition-all duration-200 hover:border-amber-300 hover:bg-amber-100 active:scale-[0.99]"
                >
                  {latestFollowUp}
                </button>
              </div>
            )}
            <QueryInput />
          </div>
        </div>
      </div>
    </div>
  );
}
