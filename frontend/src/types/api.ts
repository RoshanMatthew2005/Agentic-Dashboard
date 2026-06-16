/**
 * TypeScript types mirroring backend Pydantic models and API payloads.
 *
 * Keep in sync with:
 *   - backend/models/response.py (QueryRequest, QueryResponse)
 *   - backend/api/routes/auth.py (LoginRequest, LoginResponse)
 *   - backend/api/routes/history.py (history dict)
 *   - backend/models/insight.py (InsightCard)
 *   - backend/models/data_quality.py (DataQualityReport, ColumnQuality, ConsistencyIssue)
 *   - backend/models/auth.py (User)
 *   - backend/api/websocket/handler.py (progress JSON)
 *   - backend/api/routes/health.py (HealthResponse)
 */

import type { WidgetPayload, WidgetSpec } from "./widget";

// ────────────────────────────────────────────────────────────────
// Auth
// ────────────────────────────────────────────────────────────────

export interface LoginRequest {
  username: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  /** Backend default is `"bearer"` */
  token_type: string;
  expires_in: number;
}

/** Decoded JWT payload + UI fields (stored client-side after login). */
export interface AuthUser {
  id: number;
  username: string;
  full_name: string;
  role: "telecaller" | "loan_officer" | "manager" | "auditor" | "admin";
  branch_id: number | null;
}

// ────────────────────────────────────────────────────────────────
// Query
// ────────────────────────────────────────────────────────────────

export interface QueryRequest {
  prompt: string;
  session_id: string;
}

export interface QueryResponse {
  text: string;
  follow_up: string;
  widget: {
    type: string;
    spec: WidgetSpec | Record<string, unknown>;
    payload: WidgetPayload | Record<string, unknown>;
  };
  insights: InsightCard[];
  quality_summary: QualitySummary | Record<string, unknown>;
  run_id: string;
  duration_ms: number;
}

export interface TraceQueryResponse extends QueryResponse {
  trace_markdown_file: string;
}

// ────────────────────────────────────────────────────────────────
// Insights
// ────────────────────────────────────────────────────────────────

export type InsightSeverity = "positive" | "negative" | "neutral" | "warning";
export type DeltaDirection = "up" | "down" | "flat";

export interface InsightCard {
  title: string;
  body: string;
  severity: InsightSeverity;
  metric: string | null;
  delta: number | null;
  delta_direction: DeltaDirection | null;
}

// ────────────────────────────────────────────────────────────────
// Data Quality
// ────────────────────────────────────────────────────────────────

export type QualityGrade = "excellent" | "good" | "fair" | "poor" | "empty";

export interface ColumnQuality {
  column: string;
  null_count: number;
  null_percentage: number;
  outlier_count: number;
  outliers: unknown[];
  imputed: boolean;
  impute_strategy: string | null;
}

export interface ConsistencyIssue {
  row_index: number;
  description: string;
  severity: "warning" | "error";
}

export interface QualitySummary {
  total_rows: number;
  total_columns: number;
  column_quality: ColumnQuality[];
  consistency_issues: ConsistencyIssue[];
  overall_quality: QualityGrade;
  rows_removed: number;
}

// ────────────────────────────────────────────────────────────────
// History
// ────────────────────────────────────────────────────────────────

export interface HistoryTurn {
  turn_number: number;
  user_prompt: string;
  system_response: Record<string, unknown>;
  intent: string | null;
  /** JSON from DB; shape follows enriched_context entities */
  entities: unknown;
  created_at: string | null;
}

export interface HistoryResponse {
  session_id: string;
  turns: HistoryTurn[];
  total: number;
}

export interface HistorySessionSummary {
  session_id: string;
  turn_count: number;
  first_prompt: string;
  last_activity_at: string | null;
}

export interface HistorySessionsResponse {
  sessions: HistorySessionSummary[];
  total: number;
}

// ────────────────────────────────────────────────────────────────
// WebSocket Progress
// ────────────────────────────────────────────────────────────────

export type ProgressStatus = "running" | "completed" | "failed";

export interface ProgressEvent {
  type: "progress";
  agent: string;
  status: ProgressStatus;
  step: number;
  total: number;
  percentage: number;
}

// ────────────────────────────────────────────────────────────────
// Health
// ────────────────────────────────────────────────────────────────

export interface HealthResponse {
  status: "healthy" | "degraded";
  databases: Record<string, boolean>;
  redis: boolean;
}

// ────────────────────────────────────────────────────────────────
// Chat thread (Zustand UI state)
// ────────────────────────────────────────────────────────────────

export interface ChatUserMessage {
  id: string;
  role: "user";
  content: string;
  createdAt: Date;
}

export type ChatAssistantMessage =
  | {
      id: string;
      role: "assistant";
      createdAt: Date;
      kind: "result";
      result: QueryResponse;
    }
  | {
      id: string;
      role: "assistant";
      createdAt: Date;
      kind: "error";
      error: string;
    }
  | {
      id: string;
      role: "assistant";
      createdAt: Date;
      kind: "history";
      text: string;
      follow_up?: string;
      widget_type?: string;
    };

export type ChatMessage = ChatUserMessage | ChatAssistantMessage;
