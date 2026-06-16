"""backend/main.py — FastAPI application entry point."""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI

from backend.api.middleware.cors import add_cors_middleware
from backend.api.middleware.rate_limit import RateLimitMiddleware
from backend.api.routes import auth, health, history, query, usage
from backend.api.websocket.handler import websocket_router
from backend.db.engines import dispose_engines, init_engines
from backend.services.cache import close_redis, init_redis
from backend.services.llm import close_llm_clients
from backend.services.schema_registry import discover_all_schemas

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_engines()
    try:
        await init_redis()
    except Exception as exc:
        logger.warning("redis_unavailable_on_startup", error=str(exc))
    try:
        await discover_all_schemas()
    except Exception as exc:
        logger.warning("schema_discovery_failed_on_startup", error=str(exc))
    logger.info("app_started")
    yield
    # Shutdown
    await dispose_engines()
    try:
        await close_redis()
    except Exception:
        pass
    try:
        await close_llm_clients()
    except Exception:
        pass
    logger.info("app_stopped")


app = FastAPI(
    title="Loan Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

add_cors_middleware(app)
app.add_middleware(RateLimitMiddleware)

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(query.router, prefix="/api", tags=["query"])
app.include_router(history.router, prefix="/api", tags=["history"])
app.include_router(usage.router, prefix="/api", tags=["usage"])
app.include_router(websocket_router, prefix="/ws")
