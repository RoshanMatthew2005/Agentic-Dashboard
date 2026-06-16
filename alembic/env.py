import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

# Load logging config from alembic.ini
config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Map of -x db=<name> argument to SQLAlchemy async URL.
# URLs are read lazily so that this file can be imported without a .env present.
def _get_db_url_map() -> dict[str, str]:
    from backend.config import settings
    return {
        "leads": settings.leads_db_url,
        "operations": settings.operations_db_url,
        "risk": settings.risk_db_url,
        "audit": settings.audit_db_url,
    }


def _resolve_url() -> str:
    """Return the DB URL for the -x db=<name> argument (default: leads)."""
    db_name = context.get_x_argument(as_dictionary=True).get("db", "leads")
    url_map = _get_db_url_map()
    if db_name not in url_map:
        raise ValueError(
            f"Unknown db '{db_name}'. Must be one of: {list(url_map.keys())}"
        )
    return url_map[db_name]


def do_run_migrations(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=None,  # Raw SQL migrations; autogenerate not used
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL to stdout, no DB connection)."""
    url = _resolve_url()
    context.configure(
        url=url,
        target_metadata=None,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode (connect to DB and apply)."""
    url = _resolve_url()
    connectable = create_async_engine(url)

    async def do_migrations() -> None:
        async with connectable.connect() as connection:
            await connection.run_sync(do_run_migrations)
        await connectable.dispose()

    asyncio.run(do_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
