"""DB 로그인별 연결 풀 (README 7.4). Supavisor 트랜잭션 모드이므로 statement_cache_size=0."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import asyncpg


def encode_vector(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


def decode_vector(s: str) -> list[float]:
    s = s.strip()[1:-1]
    return [float(x) for x in s.split(",")] if s else []


async def _init_conn(conn: asyncpg.Connection) -> None:
    try:
        await conn.set_type_codec(
            "vector", schema="extensions", encoder=encode_vector, decoder=decode_vector, format="text"
        )
    except (ValueError, asyncpg.PostgresError):  # 확장이 없는 환경
        pass
    await conn.set_type_codec("jsonb", encoder=_json_dumps, decoder=_json_loads, schema="pg_catalog")
    await conn.set_type_codec("json", encoder=_json_dumps, decoder=_json_loads, schema="pg_catalog")


def _json_dumps(v: Any) -> str:
    import json

    return json.dumps(v, ensure_ascii=False, default=str)


def _json_loads(s: str) -> Any:
    import json

    return json.loads(s)


async def create_pool(dsn: str, min_size: int = 1, max_size: int = 5) -> asyncpg.Pool:
    pool = await asyncpg.create_pool(
        dsn,
        min_size=min_size,
        max_size=max_size,
        statement_cache_size=0,
        init=_init_conn,
        command_timeout=30,
        server_settings={"timezone": "UTC"},
    )
    assert pool is not None
    return pool


@asynccontextmanager
async def tx(
    pool: asyncpg.Pool, user_id: str | None = None, role: str = "student"
) -> AsyncIterator[asyncpg.Connection]:
    """트랜잭션마다 app.user_id, app.role을 설정한다 (7.3).

    role='admin_service'는 여러 사용자 행을 다루는 서비스 함수에서만 쓴다.
    """
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "select set_config('app.user_id', $1, true), set_config('app.role', $2, true)",
                user_id or "",
                role,
            )
            yield conn
