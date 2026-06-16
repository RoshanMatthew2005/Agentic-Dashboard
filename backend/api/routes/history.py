"""backend/api/routes/history.py — Conversation history endpoint."""

from __future__ import annotations

import json

import structlog
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from backend.api.middleware.auth import get_current_user
from backend.db.engines import engines
from backend.models.auth import User

logger = structlog.get_logger()
router = APIRouter()


@router.get("/history")
async def get_history(
    session_id: str = Query(..., description="Session ID to fetch history for"),
    limit: int = Query(20, ge=1, le=100, description="Max turns to return"),
    user: User = Depends(get_current_user),
) -> dict:
    """Fetch conversation history for a session, scoped to the authenticated user."""
    async with engines["audit"].connect() as conn:
        result = await conn.execute(
            text(
                "SELECT id, session_id, user_id, turn_number, user_prompt, "
                "system_response, intent, entities, created_at "
                "FROM conversations "
                "WHERE session_id = :session_id AND user_id = :user_id "
                "ORDER BY turn_number ASC "
                "LIMIT :limit"
            ),
            {"session_id": session_id, "user_id": user.id, "limit": limit},
        )
        rows = result.fetchall()

    turns = []
    for row in rows:
        sys_resp = row.system_response
        if isinstance(sys_resp, str):
            sys_resp = json.loads(sys_resp)

        ents = row.entities
        if isinstance(ents, str):
            ents = json.loads(ents)

        turns.append(
            {
                "turn_number": row.turn_number,
                "user_prompt": row.user_prompt,
                "system_response": sys_resp,
                "intent": row.intent,
                "entities": ents,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
        )

    logger.info(
        "history_fetched",
        session_id=session_id,
        user_id=user.id,
        turn_count=len(turns),
    )

    return {
        "session_id": session_id,
        "turns": turns,
        "total": len(turns),
    }


@router.get("/history/sessions")
async def list_sessions(
    limit: int = Query(50, ge=1, le=100, description="Max sessions to return"),
    user: User = Depends(get_current_user),
) -> dict:
    """List conversation sessions for the current user (one row per session_id)."""
    async with engines["audit"].connect() as conn:
        result = await conn.execute(
            text(
                """
                SELECT
                    c.session_id,
                    COUNT(*)::int AS turn_count,
                    MAX(c.created_at) AS last_activity_at,
                    (
                        SELECT c2.user_prompt
                        FROM conversations c2
                        WHERE c2.session_id = c.session_id
                          AND c2.user_id = :user_id
                        ORDER BY c2.turn_number ASC
                        LIMIT 1
                    ) AS first_prompt
                FROM conversations c
                WHERE c.user_id = :user_id
                  AND c.session_id IS NOT NULL
                  AND c.session_id != ''
                GROUP BY c.session_id
                ORDER BY last_activity_at DESC
                LIMIT :limit
                """
            ),
            {"user_id": user.id, "limit": limit},
        )
        rows = result.fetchall()

    sessions = []
    for row in rows:
        sessions.append(
            {
                "session_id": row.session_id,
                "turn_count": row.turn_count,
                "first_prompt": (row.first_prompt or "")[:200],
                "last_activity_at": row.last_activity_at.isoformat()
                if row.last_activity_at
                else None,
            }
        )

    logger.info(
        "history_sessions_listed",
        user_id=user.id,
        session_count=len(sessions),
    )

    return {"sessions": sessions, "total": len(sessions)}
