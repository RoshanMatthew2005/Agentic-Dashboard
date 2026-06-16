"""
Connection test script for all infrastructure services.
Run: python scripts/test_connections.py
"""
import asyncio
import sys
from pathlib import Path

# Ensure the project root is on sys.path so `backend` is importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


async def test_postgres(db_name: str, url: str) -> bool:
    """Test PostgreSQL connection using asyncpg directly."""
    import asyncpg
    try:
        # Strip SQLAlchemy dialect prefix so asyncpg can parse the DSN
        dsn = url.replace("postgresql+asyncpg://", "postgresql://")
        conn = await asyncpg.connect(dsn)
        result = await conn.fetchval("SELECT 1")
        await conn.close()
        if result == 1:
            print(f"  [PASS] {db_name}: Connected successfully")
            return True
        else:
            print(f"  [FAIL] {db_name}: Unexpected result: {result}")
            return False
    except Exception as e:
        print(f"  [FAIL] {db_name}: {e}")
        return False


async def test_redis(url: str) -> bool:
    """Test Redis connection."""
    import redis.asyncio as aioredis
    try:
        client = aioredis.from_url(url, decode_responses=True)
        pong = await client.ping()
        await client.aclose()
        if pong:
            print("  [PASS] Redis: Connected successfully (PONG)")
            return True
        else:
            print("  [FAIL] Redis: No PONG received")
            return False
    except Exception as e:
        print(f"  [FAIL] Redis: {e}")
        return False


async def main() -> None:
    from backend.config import settings

    print("=" * 50)
    print("Infrastructure Connection Tests")
    print("=" * 50)

    results: list[bool] = []

    # Test all 4 PostgreSQL databases
    print("\nPostgreSQL Databases:")
    databases = {
        "leads_db (port 5433)": settings.leads_db_url,
        "operations_db (port 5434)": settings.operations_db_url,
        "risk_db (port 5435)": settings.risk_db_url,
        "audit_db (port 5436)": settings.audit_db_url,
    }
    for name, url in databases.items():
        results.append(await test_postgres(name, url))

    # Test Redis
    print("\nRedis:")
    results.append(await test_redis(settings.redis_url))

    # Summary
    passed = sum(results)
    total = len(results)
    print(f"\n{'=' * 50}")
    print(f"Results: {passed}/{total} passed")
    print("=" * 50)

    if passed < total:
        print("\nSome services failed. Make sure Docker is running:")
        print("  docker compose up -d")
        sys.exit(1)
    else:
        print("\nAll services are healthy!")
        sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
