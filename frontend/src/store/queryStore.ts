/**
 * Query store — chat thread, session id, pipeline progress.
 */

import { ApiError, fetchHistory, submitQuery as apiSubmitQuery } from "@/api/client";
import { queryKeys } from "@/api/queries";
import { PipelineWebSocket } from "@/api/websocket";
import { queryClient } from "@/queryClient";
import type {
  ChatMessage,
  ProgressEvent,
  QueryResponse,
} from "@/types/api";
import { create } from "zustand";

function newId(): string {
  return `m-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

interface QueryState {
  prompt: string;
  isLoading: boolean;
  error: string | null;
  progress: ProgressEvent | null;
  _ws: PipelineWebSocket | null;
  messages: ChatMessage[];
  sessionId: string;

  setPrompt: (prompt: string) => void;
  submitQuery: (prompt: string) => Promise<void>;
  clearResult: () => void;
  newSession: () => void;
  setSessionId: (sessionId: string) => void;
  applyFollowUp: (text: string) => void;
  loadSession: (sessionId: string) => Promise<void>;
}

function generateSessionId(): string {
  return `session-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

const NO_RESPONSE_TEXT = "No response text stored.";

function nonEmptyString(value: unknown): string | null {
  if (typeof value !== "string") return null;
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

function hasRenderablePayload(payload: unknown): boolean {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    return false;
  }
  const obj = payload as Record<string, unknown>;
  if (Array.isArray(obj.rows) && obj.rows.length > 0) return true;
  if (Array.isArray(obj.series) && obj.series.length > 0) return true;
  if (Array.isArray(obj.values) && obj.values.length > 0) return true;

  return Object.values(obj).some((value) => {
    if (Array.isArray(value)) return value.length > 0;
    if (value && typeof value === "object") {
      return Object.keys(value as Record<string, unknown>).length > 0;
    }
    if (typeof value === "string") return value.trim().length > 0;
    return value != null;
  });
}

function isPlaceholderSystemResponse(sr: Record<string, unknown>): boolean {
  const hasText = nonEmptyString(sr.text) !== null;
  const hasFollowUp = nonEmptyString(sr.follow_up) !== null;
  const hasInsights = Array.isArray(sr.insights) && sr.insights.length > 0;
  const hasQualitySummary =
    sr.quality_summary &&
    typeof sr.quality_summary === "object" &&
    !Array.isArray(sr.quality_summary) &&
    Object.keys(sr.quality_summary as Record<string, unknown>).length > 0;

  const widget =
    sr.widget && typeof sr.widget === "object" && !Array.isArray(sr.widget)
      ? (sr.widget as Record<string, unknown>)
      : null;
  const hasPayloadData = widget ? hasRenderablePayload(widget.payload) : false;

  return !hasText && !hasFollowUp && !hasInsights && !hasQualitySummary && !hasPayloadData;
}

/** Rebuild API-shaped response from audit `system_response` when full widget was stored. */
function queryResponseFromStoredSystemResponse(
  sr: Record<string, unknown>,
  turnNumber: number,
): QueryResponse | null {
  if (isPlaceholderSystemResponse(sr)) {
    return null;
  }

  const widgetRaw = sr.widget;
  if (
    !widgetRaw ||
    typeof widgetRaw !== "object" ||
    Array.isArray(widgetRaw)
  ) {
    return null;
  }
  const w = widgetRaw as { type?: unknown; spec?: unknown; payload?: unknown };
  if (typeof w.type !== "string") {
    return null;
  }
  const text = nonEmptyString(sr.text) ?? NO_RESPONSE_TEXT;
  return {
    text,
    follow_up: nonEmptyString(sr.follow_up) ?? "",
    widget: {
      type: w.type,
      spec:
        w.spec && typeof w.spec === "object" && !Array.isArray(w.spec)
          ? (w.spec as QueryResponse["widget"]["spec"])
          : {},
      payload:
        w.payload && typeof w.payload === "object" && !Array.isArray(w.payload)
          ? (w.payload as QueryResponse["widget"]["payload"])
          : {},
    },
    insights: Array.isArray(sr.insights)
      ? (sr.insights as QueryResponse["insights"])
      : [],
    quality_summary:
      sr.quality_summary &&
      typeof sr.quality_summary === "object" &&
      !Array.isArray(sr.quality_summary)
        ? (sr.quality_summary as QueryResponse["quality_summary"])
        : {},
    run_id:
      typeof sr.run_id === "string"
        ? sr.run_id
        : `history-turn-${turnNumber}`,
    duration_ms:
      typeof sr.duration_ms === "number" && !Number.isNaN(sr.duration_ms)
        ? sr.duration_ms
        : 0,
  };
}

export const useQueryStore = create<QueryState>((set, get) => ({
  prompt: "",
  isLoading: false,
  error: null,
  progress: null,
  _ws: null,
  messages: [],
  sessionId: generateSessionId(),

  setPrompt: (prompt: string) => set({ prompt }),

  submitQuery: async (prompt: string) => {
    const { sessionId, _ws: existingWs } = get();

    existingWs?.close();

    const userMsg: ChatMessage = {
      id: newId(),
      role: "user",
      content: prompt,
      createdAt: new Date(),
    };

    set((s) => ({
      isLoading: true,
      error: null,
      progress: null,
      messages: [...s.messages, userMsg],
    }));

    const ws = new PipelineWebSocket(sessionId, (event: ProgressEvent) => {
      set({ progress: event });
    });
    set({ _ws: ws });

    try {
      const result = await apiSubmitQuery({
        prompt,
        session_id: sessionId,
      });

      const assistantMsg: ChatMessage = {
        id: newId(),
        role: "assistant",
        kind: "result",
        createdAt: new Date(),
        result,
      };

      set((s) => ({
        isLoading: false,
        prompt: "",
        messages: [...s.messages, assistantMsg],
      }));

      void queryClient.invalidateQueries({ queryKey: queryKeys.sessions });
    } catch (err: unknown) {
      const message =
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : "Query failed";

      const errMsg: ChatMessage = {
        id: newId(),
        role: "assistant",
        kind: "error",
        createdAt: new Date(),
        error: message,
      };

      set((s) => ({
        isLoading: false,
        messages: [...s.messages, errMsg],
      }));
    } finally {
      ws.close();
      set({ _ws: null, progress: null });
    }
  },

  clearResult: () => set({ error: null, progress: null }),

  newSession: () => {
    const { _ws } = get();
    _ws?.close();
    set({
      sessionId: generateSessionId(),
      prompt: "",
      messages: [],
      error: null,
      progress: null,
      _ws: null,
    });
  },

  setSessionId: (sessionId: string) => set({ sessionId }),

  applyFollowUp: (text: string) => set({ prompt: text.trim() }),

  loadSession: async (sessionId: string) => {
    const { _ws } = get();
    _ws?.close();
    set({
      sessionId,
      isLoading: false,
      error: null,
      progress: null,
      _ws: null,
      prompt: "",
      messages: [],
    });

    try {
      const data = await fetchHistory(sessionId, 100);
      const messages: ChatMessage[] = [];
      let previousPrompt = "";
      for (const turn of data.turns) {
        const rawPrompt = typeof turn.user_prompt === "string" ? turn.user_prompt : "";
        const prompt = rawPrompt.trim();
        if (!prompt) continue;

        const sr =
          turn.system_response &&
          typeof turn.system_response === "object" &&
          !Array.isArray(turn.system_response)
            ? (turn.system_response as Record<string, unknown>)
            : {};
        const isPlaceholder = isPlaceholderSystemResponse(sr);
        if (isPlaceholder && prompt === previousPrompt) {
          continue;
        }

        const createdAt = turn.created_at ? new Date(turn.created_at) : new Date();
        messages.push({
          id: newId(),
          role: "user",
          content: prompt,
          createdAt,
        });
        previousPrompt = prompt;

        const replay = queryResponseFromStoredSystemResponse(
          sr,
          turn.turn_number,
        );
        if (replay) {
          messages.push({
            id: newId(),
            role: "assistant",
            kind: "result",
            createdAt,
            result: replay,
          });
        } else {
          const text = nonEmptyString(sr.text);
          const follow_up = nonEmptyString(sr.follow_up) ?? undefined;
          const widget_type = nonEmptyString(sr.widget_type) ?? undefined;
          if (text || follow_up || widget_type) {
            messages.push({
              id: newId(),
              role: "assistant",
              kind: "history",
              createdAt,
              text: text ?? NO_RESPONSE_TEXT,
              follow_up,
              widget_type,
            });
          }
        }
      }
      set({ messages });
    } catch (err: unknown) {
      const message =
        err instanceof ApiError
          ? err.detail
          : err instanceof Error
            ? err.message
            : "Failed to load conversation";
      set({
        error: message,
        messages: [
          {
            id: newId(),
            role: "assistant",
            kind: "error",
            createdAt: new Date(),
            error: message,
          },
        ],
      });
    }
  },
}));
