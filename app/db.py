from collections.abc import AsyncIterator
import asyncpg
from fastapi import Request

from .config import BASE_DIR, settings

async def create_pool() -> asyncpg.Pool:
    return await asyncpg.create_pool(
        settings.database_url,
        min_size=1,
        max_size=10,
        command_timeout=30,
    )

async def initialize_database(pool: asyncpg.Pool) -> None:
    schema_path = BASE_DIR / "sql" / "schema.sql"
    seed_path = BASE_DIR / "sql" / "seed.sql"
    async with pool.acquire() as conn:
        boards_table_exists = await conn.fetchval(
            "SELECT to_regclass('public.boards') IS NOT NULL"
        )
        if not boards_table_exists:
            await conn.execute(schema_path.read_text(encoding="utf-8"))
            await conn.execute(seed_path.read_text(encoding="utf-8"))
        await conn.execute(
            "ALTER TABLE posts ADD COLUMN IF NOT EXISTS is_hidden BOOLEAN NOT NULL DEFAULT FALSE"
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_posts_visible_thread ON posts (thread_id, is_hidden, created_at)"
        )
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_reports_status_created ON reports (status, created_at)"
        )
        board_count = await conn.fetchval("SELECT count(*) FROM boards")
        if not board_count:
            await conn.execute(seed_path.read_text(encoding="utf-8"))

async def get_conn(request: Request) -> AsyncIterator[asyncpg.Connection]:
    async with request.app.state.pool.acquire() as conn:
        yield conn
