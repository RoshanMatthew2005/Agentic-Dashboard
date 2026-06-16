/**
 * React Query hooks for backend API integration.
 */

import { useMutation, useQuery } from "@tanstack/react-query";
import type {
  HealthResponse,
  HistoryResponse,
  LoginRequest,
  LoginResponse,
  QueryRequest,
  QueryResponse,
  TraceQueryResponse,
} from "@/types/api";
import {
  fetchHealth,
  fetchHistory,
  fetchHistorySessions,
  login,
  submitQuery,
  submitQueryTrace,
} from "./client";

export const queryKeys = {
  health: ["health"] as const,
  history: (sessionId: string) => ["history", sessionId] as const,
  sessions: ["history", "sessions"] as const,
};

export function useLogin() {
  return useMutation<LoginResponse, Error, LoginRequest>({
    mutationFn: login,
  });
}

export function useSubmitQuery() {
  return useMutation<QueryResponse, Error, QueryRequest>({
    mutationFn: submitQuery,
  });
}

export function useSubmitQueryTrace() {
  return useMutation<TraceQueryResponse, Error, QueryRequest>({
    mutationFn: submitQueryTrace,
  });
}

export function useQueryHistory(
  sessionId: string,
  limit: number = 20,
  enabled: boolean = true,
) {
  return useQuery<HistoryResponse, Error>({
    queryKey: queryKeys.history(sessionId),
    queryFn: () => fetchHistory(sessionId, limit),
    enabled: enabled && !!sessionId,
  });
}

export function useHistorySessions(limit: number = 50, enabled: boolean = true) {
  return useQuery({
    queryKey: queryKeys.sessions,
    queryFn: () => fetchHistorySessions(limit),
    enabled,
  });
}

export function useHealth() {
  return useQuery<HealthResponse, Error>({
    queryKey: queryKeys.health,
    queryFn: fetchHealth,
    refetchInterval: 30_000,
  });
}
