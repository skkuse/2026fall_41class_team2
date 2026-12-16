"""private.users, private.memory SQL."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import asyncpg


async def get_user(conn: asyncpg.Connection, user_id: str) -> asyncpg.Record | None:
    return await conn.fetchrow("select * from private.users where user_id = $1", user_id)


async def create_user(conn: asyncpg.Connection, user_id: str, email: str, role: str, now: datetime) -> None:
    await conn.execute(
        """insert into private.users (user_id, email, role, consent_at, last_seen_at, cards_requested_at)
           values ($1, $2, $3, $4, $4, $4)""",
        user_id,
        email,
        role,
        now,
    )


async def delete_user(conn: asyncpg.Connection, user_id: str) -> None:
    # private 행은 users 외래 키의 on delete cascade로 함께 지워진다
    for t in (
        "reports",
        "chat_messages",
        "roadmaps",
        "transcripts",
        "recommendations",
        "candidate_dismissals",
        "ics_links",
        "tasks",
        "memory",
    ):
        await conn.execute(f"delete from private.{t} where user_id = $1", user_id)
    await conn.execute("delete from private.users where user_id = $1", user_id)


async def count_private_rows(conn: asyncpg.Connection, user_id: str) -> int:
    total = 0
    for t in (
        "users",
        "memory",
        "tasks",
        "ics_links",
        "candidate_dismissals",
        "recommendations",
        "transcripts",
        "roadmaps",
        "chat_messages",
        "reports",
    ):
        total += await conn.fetchval(f"select count(*) from private.{t} where user_id = $1", user_id)
    return int(total)


async def request_cards(conn: asyncpg.Connection, user_id: str, now: datetime) -> None:
    await conn.execute("update private.users set cards_requested_at = $2 where user_id = $1", user_id, now)


async def mark_cards_generated(conn: asyncpg.Connection, user_id: str, at: datetime) -> None:
    await conn.execute("update private.users set cards_generated_at = $2 where user_id = $1", user_id, at)


async def active_users(conn: asyncpg.Connection, since: datetime) -> list[str]:
    rows = await conn.fetch("select user_id::text from private.users where last_seen_at >= $1", since)
    return [r[0] for r in rows]


async def first_admin_id(conn: asyncpg.Connection, emails: list[str]) -> str | None:
    if not emails:
        return None
    rows = await conn.fetch(
        "select user_id::text, email from private.users where lower(email) = any($1::text[])", emails
    )
    by_email = {r["email"].lower(): r["user_id"] for r in rows}
    for e in emails:
        if e in by_email:
            return str(by_email[e])
    return None


# ------------------------------------------------------------------ memory
async def list_memory(conn: asyncpg.Connection, user_id: str) -> list[asyncpg.Record]:
    return await conn.fetch(
        "select * from private.memory where user_id = $1 order by category, updated_at desc, memory_id desc",
        user_id,
    )


async def get_memory(conn: asyncpg.Connection, memory_id: int) -> asyncpg.Record | None:
    return await conn.fetchrow("select * from private.memory where memory_id = $1", memory_id)


async def get_memory_by_key(conn: asyncpg.Connection, user_id: str, key: str) -> asyncpg.Record | None:
    return await conn.fetchrow("select * from private.memory where user_id = $1 and key = $2", user_id, key)


async def upsert_memory_key(
    conn: asyncpg.Connection, user_id: str, key: str, category: str, content: str, source: str, value: Any
) -> None:
    await conn.execute(
        """insert into private.memory (user_id, category, content, source, key, value, updated_at)
           values ($1,$2,$3,$4,$5,$6, now())
           on conflict (user_id, key) where key is not null and key not like 'fact:%'
           do update set category = excluded.category, content = excluded.content, source = excluded.source,
                         value = excluded.value, updated_at = now()""",
        user_id,
        category,
        content,
        source,
        key,
        value,
    )


async def insert_memory(
    conn: asyncpg.Connection,
    user_id: str,
    category: str,
    content: str,
    source: str,
    key: str | None = None,
    value: Any = None,
) -> int:
    return int(
        await conn.fetchval(
            """insert into private.memory (user_id, category, content, source, key, value)
               values ($1,$2,$3,$4,$5,$6) returning memory_id""",
            user_id,
            category,
            content,
            source,
            key,
            value,
        )
    )


async def find_fact(conn: asyncpg.Connection, user_id: str, content: str) -> int | None:
    v = await conn.fetchval(
        "select memory_id from private.memory where user_id = $1 and category = 'fact' and content = $2",
        user_id,
        content,
    )
    return int(v) if v is not None else None


async def touch_memory(conn: asyncpg.Connection, memory_id: int) -> None:
    await conn.execute("update private.memory set updated_at = now() where memory_id = $1", memory_id)


async def trim_category(
    conn: asyncpg.Connection, user_id: str, category: str, keep: int, keyless_only: bool = False
) -> None:
    extra = "and (key is null or key like 'fact:%')" if keyless_only else ""
    await conn.execute(
        f"""delete from private.memory where memory_id in (
              select memory_id from private.memory where user_id = $1 and category = $2 {extra}
              order by updated_at desc, memory_id desc offset $3)""",
        user_id,
        category,
        keep,
    )


async def update_memory(
    conn: asyncpg.Connection, memory_id: int, content: str, value: Any, source: str = "user_edit"
) -> None:
    await conn.execute(
        "update private.memory set content = $2, value = $3, source = $4, updated_at = now() where memory_id = $1",
        memory_id,
        content,
        value,
        source,
    )


async def delete_memory(conn: asyncpg.Connection, memory_id: int) -> None:
    await conn.execute("delete from private.memory where memory_id = $1", memory_id)


async def delete_memory_key(conn: asyncpg.Connection, user_id: str, key: str) -> None:
    await conn.execute("delete from private.memory where user_id = $1 and key = $2", user_id, key)
