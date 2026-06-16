"""backend/api/websocket/handler.py — WebSocket progress streaming."""

from __future__ import annotations

import structlog
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = structlog.get_logger()
websocket_router = APIRouter()

_TOTAL_STEPS = 15


class ConnectionManager:
    """Manages active WebSocket connections keyed by session_id."""

    def __init__(self):
        self.active: dict[str, WebSocket] = {}

    async def connect(self, session_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.active[session_id] = ws
        logger.info("ws_connected", session_id=session_id)

    def disconnect(self, session_id: str) -> None:
        self.active.pop(session_id, None)
        logger.info("ws_disconnected", session_id=session_id)

    async def send_progress(
        self,
        session_id: str,
        agent: str,
        status: str,
        step: int,
        total: int = _TOTAL_STEPS,
    ) -> None:
        """Send a progress event to the client for this session (no-op if disconnected)."""
        ws = self.active.get(session_id)
        if ws is None:
            return
        try:
            await ws.send_json(
                {
                    "type": "progress",
                    "agent": agent,
                    "status": status,
                    "step": step,
                    "total": total,
                    "percentage": round(step / total * 100),
                }
            )
        except Exception:
            self.disconnect(session_id)


manager = ConnectionManager()


@websocket_router.websocket("/{session_id}")
async def websocket_endpoint(ws: WebSocket, session_id: str) -> None:
    """Accept WebSocket connections and relay pipeline progress events."""
    await manager.connect(session_id, ws)
    try:
        while True:
            data = await ws.receive_text()
            if data == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        manager.disconnect(session_id)
