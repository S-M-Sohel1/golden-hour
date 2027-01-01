"""The Postgres pool and schema."""
import json
from pathlib import Path

import asyncpg

SCHEMA_FILE = Path(__file__).with_name("schema.sql")


async def connect(url: str) -> asyncpg.Pool:
    pool = await asyncpg.create_pool(url, min_size=2, max_size=12, init=_use_json, command_timeout=20)
    async with pool.acquire() as connection:
        await connection.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    return pool


async def _use_json(connection: asyncpg.Connection) -> None:
    await connection.set_type_codec(
        "jsonb",
        encoder=lambda value: json.dumps(value, ensure_ascii=False, default=str),
        decoder=json.loads,
        schema="pg_catalog",
    )
