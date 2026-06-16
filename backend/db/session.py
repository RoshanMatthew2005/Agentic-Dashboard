from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.db.engines import engines


def get_session_factory(db_name: str) -> async_sessionmaker[AsyncSession]:
    """Get an async session factory for the named database."""
    if db_name not in engines:
        raise KeyError(
            f"No engine for '{db_name}'. Available: {list(engines.keys())}. "
            "Did you call init_engines()?"
        )
    return async_sessionmaker(
        engines[db_name],
        class_=AsyncSession,
        expire_on_commit=False,
    )


@asynccontextmanager
async def get_db_session(db_name: str):
    """Async context manager that yields a session and handles cleanup."""
    factory = get_session_factory(db_name)
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
