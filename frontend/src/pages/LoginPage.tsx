import { useState, type FormEvent } from "react";
import { AlertCircle, ArrowRight, Eye, EyeOff, Sparkles } from "lucide-react";
import { useAuthStore } from "@/store/authStore";

const DEMO_ACCOUNTS = [
  { username: "admin1", role: "Admin" },
  { username: "manager1", role: "Manager" },
  { username: "loan_officer1", role: "Loan Officer" },
  { username: "telecaller1", role: "Telecaller" },
  { username: "auditor1", role: "Auditor" },
] as const;

export function LoginPage() {
  const { login, isLoggingIn, loginError } = useAuthStore();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) return;
    await login({ username: username.trim(), password });
  };

  const fillDemo = (user: string) => {
    setUsername(user);
    setPassword("password123");
  };

  return (
    <div className="flex h-screen">
      {/* Hero panel */}
      <div className="hidden flex-col justify-between bg-gradient-to-br from-blue-600 via-blue-700 to-violet-700 p-12 lg:flex lg:w-1/2">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/20 backdrop-blur-sm">
            <Sparkles className="h-5 w-5 text-white" />
          </div>
          <span className="text-xl font-bold text-white">LoanIQ</span>
        </div>

        <div className="space-y-6">
          <h1 className="text-4xl font-bold leading-tight text-white">
            Intelligent Loan
            <br />
            Analytics Dashboard
          </h1>
          <p className="max-w-md text-lg text-blue-100">
            Ask questions in plain English. Get instant insights, charts, and
            data-driven answers powered by a 16-agent AI pipeline.
          </p>
          <div className="flex gap-4">
            <Stat label="Agents" value="16" />
            <Stat label="Databases" value="4" />
            <Stat label="Widget Types" value="8" />
          </div>
        </div>

        <p className="text-sm text-blue-200">Loan Intelligence Platform v1.0</p>
      </div>

      {/* Form panel */}
      <div className="flex flex-1 items-center justify-center p-8">
        <div className="w-full max-w-md space-y-8">
          {/* Mobile logo */}
          <div className="flex items-center gap-3 lg:hidden">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-violet-600">
              <Sparkles className="h-5 w-5 text-white" />
            </div>
            <span className="text-xl font-bold text-gray-900">LoanIQ</span>
          </div>

          <div>
            <h2 className="text-2xl font-bold text-gray-900">Welcome back</h2>
            <p className="mt-1 text-sm text-gray-500">
              Sign in to access your analytics dashboard
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-5">
            <div className="space-y-1.5">
              <label
                htmlFor="username"
                className="text-sm font-medium text-gray-700"
              >
                Username
              </label>
              <input
                id="username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Enter your username"
                autoComplete="username"
                required
                className="w-full rounded-xl border border-gray-200 bg-gray-50/50 px-4 py-3 text-sm text-gray-900 placeholder:text-gray-400 transition-all duration-200 focus:border-blue-300 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>

            <div className="space-y-1.5">
              <label
                htmlFor="password"
                className="text-sm font-medium text-gray-700"
              >
                Password
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  autoComplete="current-password"
                  required
                  className="w-full rounded-xl border border-gray-200 bg-gray-50/50 px-4 py-3 pr-12 text-sm text-gray-900 placeholder:text-gray-400 transition-all duration-200 focus:border-blue-300 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/20"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 transition-colors hover:text-gray-600"
                  tabIndex={-1}
                >
                  {showPassword ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
            </div>

            {loginError && (
              <div className="flex items-center gap-2 rounded-xl border border-red-100 bg-red-50 px-4 py-3 text-sm text-red-700">
                <AlertCircle className="h-4 w-4 shrink-0 text-red-500" />
                {loginError}
              </div>
            )}

            <button
              type="submit"
              disabled={isLoggingIn || !username.trim() || !password}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-500/25 transition-all duration-200 hover:shadow-xl hover:shadow-blue-500/30 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 disabled:shadow-none"
            >
              {isLoggingIn ? (
                <>
                  <span className="h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" />
                  Signing in...
                </>
              ) : (
                <>
                  Sign in
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>

          {/* Demo accounts — click to fill */}
          <div className="rounded-xl border border-gray-100 bg-gray-50/50 p-4">
            <p className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-gray-400">
              Demo accounts — click to fill
            </p>
            <div className="space-y-1">
              {DEMO_ACCOUNTS.map(({ username: u, role }) => (
                <button
                  key={u}
                  type="button"
                  onClick={() => fillDemo(u)}
                  className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-xs transition-colors hover:bg-white hover:shadow-sm"
                >
                  <span className="font-medium text-gray-700">{u}</span>
                  <span className="rounded-md bg-gray-100 px-2 py-0.5 text-gray-500">
                    {role}
                  </span>
                </button>
              ))}
            </div>
            <p className="mt-2 text-[11px] text-gray-400">
              Password for all: <span className="font-mono">password123</span>
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-white/10 px-5 py-3 backdrop-blur-sm">
      <p className="text-2xl font-bold text-white">{value}</p>
      <p className="text-xs text-blue-200">{label}</p>
    </div>
  );
}
