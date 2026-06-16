import {
  ChevronRight,
  Clock,
  History,
  Loader2,
  MessageSquare,
  MessagesSquare,
  Sparkles,
} from "lucide-react";
import { useMemo } from "react";
import { useHistorySessions } from "@/api/queries";
import { useQueryStore } from "@/store/queryStore";
import type { HistorySessionSummary } from "@/types/api";
import { formatRelativeTime } from "@/utils/formatters";

interface HistoryPageProps {
  onOpenSession: () => void;
}

function groupSessionsByRecency(
  sessions: HistorySessionSummary[],
): { label: string; items: HistorySessionSummary[] }[] {
  const now = Date.now();
  const ONE_DAY = 86_400_000;
  const ONE_WEEK = 7 * ONE_DAY;

  const today: HistorySessionSummary[] = [];
  const yesterday: HistorySessionSummary[] = [];
  const thisWeek: HistorySessionSummary[] = [];
  const earlier: HistorySessionSummary[] = [];

  for (const s of sessions) {
    const ts = s.last_activity_at ? new Date(s.last_activity_at).getTime() : 0;
    const age = now - ts;
    if (age < ONE_DAY) today.push(s);
    else if (age < 2 * ONE_DAY) yesterday.push(s);
    else if (age < ONE_WEEK) thisWeek.push(s);
    else earlier.push(s);
  }

  const groups = [
    { label: "Today", items: today },
    { label: "Yesterday", items: yesterday },
    { label: "This week", items: thisWeek },
    { label: "Earlier", items: earlier },
  ];

  return groups.filter((g) => g.items.length > 0);
}

function SessionCard({
  session,
  onOpen,
}: {
  session: HistorySessionSummary;
  onOpen: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className="group flex w-full items-start gap-4 px-5 py-4 text-left transition-all duration-150 hover:bg-blue-50/50 active:bg-blue-50/80"
    >
      {/* Avatar */}
      <div className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-blue-100 to-violet-100 transition-all duration-200 group-hover:from-blue-200 group-hover:to-violet-200">
        <MessageSquare className="h-4 w-4 text-blue-600" />
      </div>

      {/* Content */}
      <div className="min-w-0 flex-1">
        <p className="line-clamp-1 text-sm font-medium text-gray-900 group-hover:text-blue-800">
          {session.first_prompt || "Untitled conversation"}
        </p>
        <div className="mt-1 flex items-center gap-3">
          <span className="inline-flex items-center gap-1 text-xs text-gray-400">
            <MessagesSquare className="h-3 w-3" />
            {session.turn_count} message{session.turn_count === 1 ? "" : "s"}
          </span>
          {session.last_activity_at && (
            <span className="inline-flex items-center gap-1 text-xs text-gray-400">
              <Clock className="h-3 w-3" />
              {formatRelativeTime(new Date(session.last_activity_at))}
            </span>
          )}
        </div>
      </div>

      {/* Arrow */}
      <ChevronRight className="mt-1 h-4 w-4 shrink-0 text-gray-300 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-blue-400" />
    </button>
  );
}

function GroupLabel({ label }: { label: string }) {
  return (
    <div className="sticky top-0 z-10 border-b border-gray-100 bg-white/95 px-5 py-2 backdrop-blur-sm">
      <span className="text-[11px] font-semibold uppercase tracking-widest text-gray-400">
        {label}
      </span>
    </div>
  );
}

export function HistoryPage({ onOpenSession }: HistoryPageProps) {
  const loadSession = useQueryStore((s) => s.loadSession);
  const { data, isLoading, isError, error, refetch } = useHistorySessions(100);

  const groups = useMemo(
    () => (data ? groupSessionsByRecency(data.sessions) : []),
    [data],
  );

  const totalMessages = useMemo(
    () => data?.sessions.reduce((sum, s) => sum + s.turn_count, 0) ?? 0,
    [data],
  );

  const handleOpen = async (sessionId: string) => {
    await loadSession(sessionId);
    onOpenSession();
  };

  return (
    /* Full-width scroll container — scrollbar at right viewport edge */
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto max-w-4xl px-4 py-6 sm:px-6">
        {/* Header */}
        <div className="mb-6">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-600 to-violet-600 shadow-md shadow-blue-500/20">
              <History className="h-5 w-5 text-white" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-gray-900">
                Chat History
              </h1>
              <p className="text-sm text-gray-500">
                Open any conversation to continue where you left off
              </p>
            </div>
          </div>

          {/* Stats pills */}
          {data && data.sessions.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-100 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700">
                <MessagesSquare className="h-3.5 w-3.5" />
                {data.sessions.length} conversation
                {data.sessions.length === 1 ? "" : "s"}
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-violet-100 bg-violet-50 px-3 py-1 text-xs font-medium text-violet-700">
                <Sparkles className="h-3.5 w-3.5" />
                {totalMessages} message{totalMessages === 1 ? "" : "s"} total
              </span>
            </div>
          )}
        </div>

        {/* Session list card */}
        <div className="overflow-hidden rounded-2xl border border-gray-100/80 bg-white/90 shadow-sm backdrop-blur-sm">
          {/* Loading */}
          {isLoading && (
            <div className="flex flex-col items-center justify-center gap-3 py-20">
              <Loader2 className="h-7 w-7 animate-spin text-blue-400" />
              <p className="text-sm text-gray-400">Loading conversations…</p>
            </div>
          )}

          {/* Error */}
          {isError && (
            <div className="flex flex-col items-center gap-3 px-6 py-16 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-red-50">
                <History className="h-6 w-6 text-red-400" />
              </div>
              <div>
                <p className="text-sm font-medium text-red-700">
                  Failed to load history
                </p>
                <p className="mt-0.5 text-xs text-red-400">
                  {error instanceof Error ? error.message : "Unknown error"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => void refetch()}
                className="mt-1 rounded-xl border border-gray-200 bg-white px-4 py-2 text-sm font-medium text-gray-700 shadow-sm transition-colors hover:bg-gray-50"
              >
                Retry
              </button>
            </div>
          )}

          {/* Empty state */}
          {!isLoading && !isError && data && data.sessions.length === 0 && (
            <div className="flex flex-col items-center justify-center gap-4 py-20 text-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-50 to-violet-50 ring-1 ring-gray-200/60">
                <MessageSquare className="h-8 w-8 text-blue-300" />
              </div>
              <div>
                <p className="text-sm font-semibold text-gray-700">
                  No saved conversations yet
                </p>
                <p className="mt-1 text-xs text-gray-400">
                  Run a query from Chat — turns are saved automatically.
                </p>
              </div>
            </div>
          )}

          {/* Grouped session list */}
          {!isLoading && !isError && groups.length > 0 && (
            <div className="divide-y divide-gray-50">
              {groups.map(({ label, items }) => (
                <div key={label}>
                  <GroupLabel label={label} />
                  <div className="divide-y divide-gray-50">
                    {items.map((s) => (
                      <SessionCard
                        key={s.session_id}
                        session={s}
                        onOpen={() => void handleOpen(s.session_id)}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
