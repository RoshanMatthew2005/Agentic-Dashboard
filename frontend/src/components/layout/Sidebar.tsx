import {
  ChevronLeft,
  ChevronRight,
  Clock,
  History,
  LayoutDashboard,
  MessageSquarePlus,
  Settings,
  Sparkles,
} from "lucide-react";
import type { ReactNode } from "react";
import { useHistorySessions } from "@/api/queries";
import type { AppPage } from "@/navigation";
import { useQueryStore } from "@/store/queryStore";
import { formatRelativeTime } from "@/utils/formatters";

interface SidebarProps {
  isOpen: boolean;
  onToggle: () => void;
  activePage: AppPage;
  onNavigate: (page: AppPage) => void;
}

export function Sidebar({
  isOpen,
  onToggle,
  activePage,
  onNavigate,
}: SidebarProps) {
  const newSession = useQueryStore((s) => s.newSession);
  const loadSession = useQueryStore((s) => s.loadSession);

  const { data: sessionsData } = useHistorySessions(20);

  const handleNewChat = () => {
    newSession();
    onNavigate("chat");
  };

  const openSession = async (sessionId: string) => {
    await loadSession(sessionId);
    onNavigate("chat");
  };

  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between border-b border-gray-200/60 px-4">
        {isOpen ? (
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-blue-600 to-violet-600">
              <Sparkles className="h-4 w-4 text-white" />
            </div>
            <div className="flex flex-col">
              <span className="text-sm font-bold text-gray-900">LoanIQ</span>
              <span className="text-[10px] font-medium tracking-wider text-gray-400">
                INTELLIGENCE
              </span>
            </div>
          </div>
        ) : (
          <div className="mx-auto flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-blue-600 to-violet-600">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
        )}
        <button
          type="button"
          onClick={onToggle}
          className={`flex h-7 w-7 items-center justify-center rounded-md text-gray-400 transition-colors hover:bg-gray-100 hover:text-gray-600 ${isOpen ? "" : "mx-auto mt-2"}`}
          title={isOpen ? "Collapse sidebar" : "Expand sidebar"}
        >
          {isOpen ? (
            <ChevronLeft className="h-4 w-4" />
          ) : (
            <ChevronRight className="h-4 w-4" />
          )}
        </button>
      </div>

      <div className="p-3">
        <button
          type="button"
          onClick={handleNewChat}
          className={`flex w-full items-center gap-2.5 rounded-xl font-medium transition-all duration-200 bg-gradient-to-r from-blue-600 to-violet-600 text-white shadow-sm shadow-blue-500/25 hover:shadow-md hover:shadow-blue-500/30 active:scale-[0.98] ${isOpen ? "justify-start px-4 py-2.5" : "justify-center p-2.5"}`}
          title="New conversation"
        >
          <MessageSquarePlus className="h-4 w-4 shrink-0" />
          {isOpen && <span className="text-sm">New Chat</span>}
        </button>
      </div>

      <nav className="space-y-1 px-3">
        <NavItem
          icon={<LayoutDashboard className="h-4 w-4" />}
          label="Chat"
          isOpen={isOpen}
          active={activePage === "chat"}
          onClick={() => onNavigate("chat")}
        />
        <NavItem
          icon={<History className="h-4 w-4" />}
          label="History"
          isOpen={isOpen}
          active={activePage === "history"}
          onClick={() => onNavigate("history")}
        />
        <NavItem
          icon={<Settings className="h-4 w-4" />}
          label="Settings"
          isOpen={isOpen}
        />
      </nav>

      {isOpen && <div className="mx-3 my-3 border-t border-gray-100" />}

      {isOpen && (
        <div className="flex min-h-0 flex-1 flex-col overflow-hidden px-3 pb-3">
          <div className="mb-2 flex shrink-0 items-center gap-1.5 px-1">
            <Clock className="h-3 w-3 text-gray-400" />
            <span className="text-[11px] font-semibold uppercase tracking-wider text-gray-400">
              Recent chats
            </span>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto">
            {!sessionsData?.sessions?.length ? (
              <p className="px-1 text-xs text-gray-400">
                No conversations yet. Send a message to start.
              </p>
            ) : (
              <div className="space-y-1">
                {sessionsData.sessions.map((s) => (
                  <button
                    type="button"
                    key={s.session_id}
                    title={s.first_prompt}
                    onClick={() => void openSession(s.session_id)}
                    className="group flex w-full flex-col gap-0.5 rounded-lg px-2.5 py-2 text-left transition-colors hover:bg-blue-50"
                  >
                    <span className="line-clamp-2 text-sm text-gray-700 group-hover:text-blue-700">
                      {s.first_prompt || "Conversation"}
                    </span>
                    <span className="text-[11px] text-gray-400">
                      {s.turn_count} msg
                      {s.last_activity_at
                        ? ` · ${formatRelativeTime(new Date(s.last_activity_at))}`
                        : ""}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function NavItem({
  icon,
  label,
  isOpen,
  active = false,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  isOpen: boolean;
  active?: boolean;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm font-medium transition-colors duration-200 ${
        active
          ? "bg-blue-50 text-blue-700"
          : "text-gray-600 hover:bg-gray-50 hover:text-gray-900"
      } ${isOpen ? "justify-start" : "justify-center"}`}
      title={label}
    >
      <span className="shrink-0">{icon}</span>
      {isOpen && <span>{label}</span>}
    </button>
  );
}
