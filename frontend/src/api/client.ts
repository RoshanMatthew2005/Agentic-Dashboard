/**
 * API client — typed fetch wrapper with JWT authentication.
 *
 * Base URL is empty because Vite dev server proxies /api/* to the backend.
 * In production, set VITE_API_BASE_URL to the backend origin.
 */

import type {
  HealthResponse,
  HistoryResponse,
  HistorySessionsResponse,
  LoginRequest,
  LoginResponse,
  QueryRequest,
  QueryResponse,
  TraceQueryResponse,
} from "@/types/api";

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
  ) {
    super(detail);
    this.name = "ApiError";
  }
}

let _token: string | null = null;

export function setToken(token: string | null): void {
  _token = token;
}

export function getToken(): string | null {
  return _token;
}

function formatDetail(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      return d
        .map((item) =>
          typeof item === "object" && item !== null && "msg" in item
            ? String((item as { msg: unknown }).msg)
            : JSON.stringify(item),
        )
        .join("; ");
    }
  }
  return fallback;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };

  if (_token) {
    headers.Authorization = `Bearer ${_token}`;
  }

  const response = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const body: unknown = await response.json();
      detail = formatDetail(body, detail);
    } catch {
      detail = response.statusText || detail;
    }
    throw new ApiError(response.status, detail);
  }

  return response.json() as Promise<T>;
}

/** POST /api/auth/login */
export async function login(req: LoginRequest): Promise<LoginResponse> {
  return request<LoginResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

/** POST /api/query */
export async function submitQuery(req: QueryRequest): Promise<QueryResponse> {
  return request<QueryResponse>("/api/query", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

/** POST /api/query/trace */
export async function submitQueryTrace(
  req: QueryRequest,
): Promise<TraceQueryResponse> {
  return request<TraceQueryResponse>("/api/query/trace", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

/** GET /api/history?session_id=...&limit=... */
export async function fetchHistory(
  sessionId: string,
  limit: number = 20,
): Promise<HistoryResponse> {
  const params = new URLSearchParams({
    session_id: sessionId,
    limit: String(limit),
  });
  return request<HistoryResponse>(`/api/history?${params}`);
}

/** GET /api/history/sessions?limit=... */
export async function fetchHistorySessions(
  limit: number = 50,
): Promise<HistorySessionsResponse> {
  const params = new URLSearchParams({ limit: String(limit) });
  return request<HistorySessionsResponse>(`/api/history/sessions?${params}`);
}

/** GET /api/health */
export async function fetchHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/api/health");
}
