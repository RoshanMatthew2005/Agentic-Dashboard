"""backend/api/routes/auth.py — Login endpoint."""

from __future__ import annotations

from datetime import datetime, timedelta

import bcrypt
import jwt
import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import text

from backend.config import settings
from backend.db.engines import engines

logger = structlog.get_logger()
router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest) -> LoginResponse:
    """Authenticate user and return a JWT access token."""
    async with engines["audit"].connect() as conn:
        result = await conn.execute(
            text(
                "SELECT id, username, full_name, role, branch_id, is_active, password_hash "
                "FROM users WHERE username = :username"
            ),
            {"username": req.username},
        )
        row = result.fetchone()

    # Both "user not found" and "wrong password" return the same 401
    # to prevent username enumeration.
    if row is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    password_ok = bcrypt.checkpw(
        req.password.encode("utf-8"),
        row.password_hash.encode("utf-8"),
    )
    if not password_ok:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    if not row.is_active:
        raise HTTPException(status_code=401, detail="Account is inactive")

    expires_in = settings.jwt_expiry_minutes * 60
    payload = {
        "sub": str(row.id),
        "role": row.role,
        "exp": datetime.utcnow() + timedelta(minutes=settings.jwt_expiry_minutes),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

    logger.info("login_success", user_id=row.id, role=row.role)
    return LoginResponse(access_token=token, expires_in=expires_in)
