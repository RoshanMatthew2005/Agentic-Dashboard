import { Activity, CircleDot, LogOut, Shield } from "lucide-react";
import { useHealth } from "@/api/queries";
import { useAuthStore } from "@/store/authStore";

const ROLE_LABELS: Record<string, string> = {
  telecaller: "Telecaller",
  loan_officer: "Loan Officer",
  manager: "Manager",
  auditor: "Auditor",
  admin: "Admin",
};

const ROLE_COLORS: Record<string, string> = {
  telecaller: "bg-sky-100 text-sky-700",
  loan_officer: "bg-amber-100 text-amber-700",
  manager: "bg-violet-100 text-violet-700",
  auditor: "bg-emerald-100 text-emerald-700",
  admin: "bg-rose-100 text-rose-700",
};

interface HeaderProps {
  sidebarOpen: boolean;
}

export function Header({ sidebarOpen: _ }: HeaderProps) {
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const { data: health, isLoading: isHealthLoading } = useHealth();

  // Three states: loading (undefined), healthy, degraded
  const isChecking = isHealthLoading && health === undefined;
  const isHealthy = !isChecking && health?.status === "healthy";

  const statusDotClass = isChecking
    ? "text-gray-400 animate-pulse"
    : isHealthy
      ? "text-emerald-500"
      : "text-amber-500";

  const statusLabel = isChecking
    ? "Checking…"
    : isHealthy
      ? "All systems operational"
      : "Degraded";

  const roleLabel = ROLE_LABELS[user?.role ?? ""] ?? user?.role ?? "";
  const roleColor =
    ROLE_COLORS[user?.role ?? ""] ?? "bg-gray-100 text-gray-700";

  const initials = (user?.full_name ?? user?.username ?? "U")
    .split(/\s+/)
    .map((w) => w[0])
    .join("")
    .toUpperCase()
    .slice(0, 2);

  return (
    <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between border-b border-gray-200/60 bg-white/80 px-6 backdrop-blur-xl">
      <div className="flex items-center gap-3">
        <Activity className="h-5 w-5 text-gray-400" />
        <h1 className="text-lg font-semibold text-gray-900">Dashboard</h1>
        <div className="flex items-center gap-1.5 rounded-full bg-gray-50 px-2.5 py-1">
          <CircleDot className={`h-3 w-3 ${statusDotClass}`} />
          <span className="text-xs font-medium text-gray-500">
            {statusLabel}
          </span>
        </div>
      </div>

      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2">
          <Shield className="h-4 w-4 text-gray-400" />
          <span
            className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${roleColor}`}
          >
            {roleLabel}
          </span>
        </div>

        <div className="h-6 w-px bg-gray-200" />

        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-blue-500 to-violet-500 text-xs font-bold text-white">
            {initials}
          </div>
          <div className="hidden flex-col sm:flex">
            <span className="text-sm font-medium text-gray-900">
              {user?.full_name ?? user?.username}
            </span>
            {user?.branch_id != null && (
              <span className="text-xs text-gray-400">
                Branch {user.branch_id}
              </span>
            )}
          </div>
        </div>

        <button
          type="button"
          onClick={logout}
          className="flex h-9 w-9 items-center justify-center rounded-lg text-gray-400 transition-colors duration-200 hover:bg-red-50 hover:text-red-500"
          title="Sign out"
        >
          <LogOut className="h-4 w-4" />
        </button>
      </div>
    </header>
  );
}
