from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine
from backend.config import settings


def create_db_engine(url: str) -> AsyncEngine:
    return create_async_engine(
        url,
        pool_size=10,
        max_overflow=20,
        pool_timeout=30,
        pool_recycle=1800,
        pool_pre_ping=True,
        echo=False,
    )


engines: dict[str, AsyncEngine] = {}


async def init_engines():
    engines["leads"] = create_db_engine(settings.leads_db_url)
    engines["operations"] = create_db_engine(settings.operations_db_url)
    engines["risk"] = create_db_engine(settings.risk_db_url)
    engines["audit"] = create_db_engine(settings.audit_db_url)


async def dispose_engines():
    for engine in engines.values():
        await engine.dispose()
    engines.clear()
