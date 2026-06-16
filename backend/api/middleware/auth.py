"""backend/api/middleware/auth.py — JWT Bearer authentication dependency."""

from __future__ import annotations

import jwt
import structlog
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text

from backend.config import settings
from backend.db.engines import engines
from backend.models.auth import User

logger = structlog.get_logger()
security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> User:
    """Decode JWT and return the authenticated User."""
    token = credentials.credentials
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    user_id_str = payload.get("sub")
    if user_id_str is None:
        raise HTTPException(status_code=401, detail="Invalid token")

    try:
        user_id = int(user_id_str)
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid token")

    async with engines["audit"].connect() as conn:
        result = await conn.execute(
            text(
                "SELECT id, username, full_name, role, branch_id, is_active "
                "FROM users WHERE id = :id"
            ),
            {"id": user_id},
        )
        row = result.fetchone()

    if not row or not row.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")

    logger.info("auth_success", user_id=row.id, role=row.role)
    return User(
        id=row.id,
        username=row.username,
        full_name=row.full_name,
        role=row.role,
        branch_id=row.branch_id,
    )
