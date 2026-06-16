/**
 * WebSocket connection manager for real-time pipeline progress events.
 *
 * Connects via Vite proxy: ws://localhost:5173/ws/{session_id} -> backend :8000
 */

import type { ProgressEvent } from "@/types/api";

export type ProgressCallback = (event: ProgressEvent) => void;
export type ErrorCallback = (error: Event) => void;
export type CloseCallback = (event: CloseEvent) => void;

const WS_BASE = import.meta.env.VITE_WS_BASE_URL ?? "";

export class PipelineWebSocket {
  private ws: WebSocket | null = null;
  private pingInterval: ReturnType<typeof setInterval> | null = null;
  private _sessionId: string;
  private _onProgress: ProgressCallback;
  private _onError: ErrorCallback | null;
  private _onClose: CloseCallback | null;
  private _manualClose = false;

  constructor(
    sessionId: string,
    onProgress: ProgressCallback,
    options?: {
      onError?: ErrorCallback;
      onClose?: CloseCallback;
    },
  ) {
    this._sessionId = sessionId;
    this._onProgress = onProgress;
    this._onError = options?.onError ?? null;
    this._onClose = options?.onClose ?? null;

    this._connect();
  }

  get sessionId(): string {
    return this._sessionId;
  }

  get isConnected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  private _connect(): void {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const base =
      WS_BASE ||
      `${protocol}//${window.location.host}`;
    const url = `${base.replace(/\/$/, "")}/ws/${this._sessionId}`;
    this.ws = new WebSocket(url);

    this.ws.onopen = () => {
      this.pingInterval = setInterval(() => {
        if (this.ws?.readyState === WebSocket.OPEN) {
          this.ws.send("ping");
        }
      }, 30_000);
    };

    this.ws.onmessage = (event: MessageEvent) => {
      const raw = event.data as string;

      if (raw === "pong") return;

      try {
        const data = JSON.parse(raw) as Record<string, unknown>;
        if (data.type === "progress") {
          this._onProgress(data as unknown as ProgressEvent);
        }
      } catch {
        // Non-JSON message — ignore
      }
    };

    this.ws.onerror = (event: Event) => {
      this._onError?.(event);
    };

    this.ws.onclose = (event: CloseEvent) => {
      this._cleanup();
      if (!this._manualClose) {
        this._onClose?.(event);
      }
      this._manualClose = false;
    };
  }

  private _cleanup(): void {
    if (this.pingInterval) {
      clearInterval(this.pingInterval);
      this.pingInterval = null;
    }
  }

  close(): void {
    this._manualClose = true;
    this._cleanup();
    if (this.ws) {
      this.ws.onclose = null;
      this.ws.close();
      this.ws = null;
    }
  }
}
