import { Inbox, Sparkles } from "lucide-react";
import type { ReactNode } from "react";

interface EmptyStateProps {
  icon?: ReactNode;
  title?: string;
  message?: string;
}

export function EmptyState({
  icon,
  title = "No data to display",
  message = "Try asking a question about your loan data to get started.",
}: EmptyStateProps) {
  return (
    <div className="animate-fade-in flex flex-col items-center justify-center gap-5 py-20">
      <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-50 to-violet-50 ring-1 ring-gray-200/60">
        {icon ?? <Inbox className="h-8 w-8 text-gray-400" />}
      </div>
      <div className="text-center">
        <h3 className="text-sm font-semibold text-gray-900">{title}</h3>
        <p className="mt-1.5 max-w-xs text-sm text-gray-500">{message}</p>
      </div>
      <div className="flex items-center gap-1.5 rounded-full bg-gradient-to-r from-blue-50 to-violet-50 px-3.5 py-1.5 ring-1 ring-blue-100">
        <Sparkles className="h-3.5 w-3.5 text-blue-500" />
        <span className="text-xs font-medium text-blue-700">Powered by AI</span>
      </div>
    </div>
  );
}
