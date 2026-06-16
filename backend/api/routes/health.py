"""backend/api/routes/health.py — Health check endpoint (GET /api/health)."""

from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

import backend.services.cache as _cache
from backend.db.engines import engines

router = APIRouter()


@router.get("/health")
async def health_check() -> dict:
    """Check connectivity to all 4 databases and Redis."""
    status: dict = {
        "status": "healthy",
        "databases": {},
        "redis": False,
    }

    for name, engine in engines.items():
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            status["databases"][name] = True
        except Exception:
            status["databases"][name] = False
            status["status"] = "degraded"

    try:
        if _cache.redis_client is not None:
            await _cache.redis_client.ping()
            status["redis"] = True
        else:
            status["status"] = "degraded"
    except Exception:
        status["redis"] = False
        status["status"] = "degraded"

    return status
