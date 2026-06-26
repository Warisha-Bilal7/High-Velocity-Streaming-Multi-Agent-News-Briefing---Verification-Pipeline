"""
Database migration runner.

Executes SQL migration files against PostgreSQL in order.
Usage: python -m scripts.run_migration
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import asyncpg


MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "app" / "db" / "migrations"


async def run_migrations(database_url: str) -> None:
    """Execute all .sql migration files in order."""
    print(f"Connecting to: {database_url.split('@')[1] if '@' in database_url else database_url}")

    conn = await asyncpg.connect(database_url)

    try:
        # Create migrations tracking table
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS _migrations (
                filename TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ DEFAULT NOW()
            )
        """)

        # Get already applied migrations
        applied = set()
        rows = await conn.fetch("SELECT filename FROM _migrations")
        for row in rows:
            applied.add(row["filename"])

        # Find and execute pending migrations
        migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))

        if not migration_files:
            print(f"No migration files found in {MIGRATIONS_DIR}")
            return

        for migration_file in migration_files:
            filename = migration_file.name

            if filename in applied:
                print(f"  ✓ {filename} (already applied)")
                continue

            print(f"  → Applying {filename}...")
            sql = migration_file.read_text(encoding="utf-8")

            try:
                await conn.execute(sql)
                await conn.execute(
                    "INSERT INTO _migrations (filename) VALUES ($1)",
                    filename,
                )
                print(f"  ✅ {filename} applied successfully")
            except Exception as e:
                print(f"  ❌ {filename} failed: {e}")
                raise

        print("\nAll migrations applied successfully!")

    finally:
        await conn.close()


if __name__ == "__main__":
    # Load database URL from .env or command line
    import os
    from dotenv import load_dotenv

    env_path = Path(__file__).resolve().parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)

    database_url = (
        sys.argv[1] if len(sys.argv) > 1
        else os.getenv("DATABASE_URL", "postgresql://pipeline:pipeline_secret@localhost:5432/pipeline_db")
    )

    print("=" * 50)
    print("📦 Running database migrations")
    print("=" * 50)

    asyncio.run(run_migrations(database_url))
