"""Docker startup initializer for migrations and sample data.

This module is intended to run as a one-shot Compose service before the API
starts. Migrations always run; seed scripts run only when their sentinel tables
are empty unless FORCE_RESEED=true is set.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from dataclasses import dataclass

import asyncpg

from backend.config import settings


@dataclass(frozen=True)
class MigrationStep:
    db: str
    revision: str


@dataclass(frozen=True)
class SeedStep:
    db: str
    sentinel_table: str
    module: str


MIGRATION_STEPS = (
    MigrationStep("leads", "001"),
    MigrationStep("operations", "002"),
    MigrationStep("risk", "003"),
    MigrationStep("audit", "005"),
)

SEED_STEPS = (
    SeedStep("leads", "leads", "backend.db.seeds.seed_leads"),
    SeedStep("operations", "loan_applications", "backend.db.seeds.seed_operations"),
    SeedStep("risk", "risk_assessments", "backend.db.seeds.seed_risk"),
    SeedStep("audit", "users", "backend.db.seeds.seed_audit"),
)


def env_flag(name: str, *, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def should_run_seed(*, existing_rows: int, force_reseed: bool) -> bool:
    return force_reseed or existing_rows == 0


def dsn_for_asyncpg(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _db_url(db: str) -> str:
    urls = {
        "leads": settings.leads_db_url,
        "operations": settings.operations_db_url,
        "risk": settings.risk_db_url,
        "audit": settings.audit_db_url,
    }
    return dsn_for_asyncpg(urls[db])


def _run_command(args: list[str]) -> None:
    print(f"[docker-init] running: {' '.join(args)}", flush=True)
    subprocess.run(args, check=True)


def run_migrations() -> None:
    for step in MIGRATION_STEPS:
        _run_command(["alembic", "-x", f"db={step.db}", "upgrade", step.revision])


async def _table_count(db: str, table: str) -> int:
    conn = await asyncpg.connect(_db_url(db), timeout=10)
    try:
        return int(await conn.fetchval(f"SELECT COUNT(*) FROM {table}"))
    finally:
        await conn.close()


async def run_seeds() -> None:
    force_reseed = env_flag("FORCE_RESEED", default=False)
    for step in SEED_STEPS:
        existing_rows = await _table_count(step.db, step.sentinel_table)
        if should_run_seed(existing_rows=existing_rows, force_reseed=force_reseed):
            _run_command([sys.executable, "-m", step.module])
        else:
            print(
                "[docker-init] skipping seed "
                f"{step.module}: {step.sentinel_table} has {existing_rows} rows",
                flush=True,
            )


async def main() -> None:
    if env_flag("RUN_MIGRATIONS", default=True):
        run_migrations()
    else:
        print("[docker-init] RUN_MIGRATIONS=false; skipping migrations", flush=True)

    if env_flag("SEED_SAMPLE_DATA", default=True):
        await run_seeds()
    else:
        print("[docker-init] SEED_SAMPLE_DATA=false; skipping seeds", flush=True)

    print("[docker-init] initialization complete", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
