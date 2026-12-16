"""private.recommendations SQL."""

from __future__ import annotations

from datetime import datetime

import asyncpg

CARD_SQL = """select r.rec_id, r.event_id, r.reaction, r.shown_at, r.method,
                     e.kind, e.title, e.starts_at, e.ends_at, e.apply_deadline, e.place, n.url as source_url
              from private.recommendations r
              join knowledge.events e on e.event_id = r.event_id
              join knowledge.notices n on n.notice_id = e.notice_id"""


async def current_cards(
    conn: asyncpg.Connection, user_id: str, since: datetime | None
) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"""{CARD_SQL}
            where r.user_id = $1 and r.reaction is distinct from 'not_interested'
              and ($2::timestamptz is null or r.shown_at >= $2)
            order by r.rec_id limit 12""",
        user_id,
        since,
    )


async def saved_cards(conn: asyncpg.Connection, user_id: str) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"{CARD_SQL} where r.user_id = $1 and r.reaction = 'saved' order by r.reacted_at desc nulls last, r.rec_id desc",
        user_id,
    )


async def get_rec(conn: asyncpg.Connection, rec_id: int) -> asyncpg.Record | None:
    return await conn.fetchrow(f"{CARD_SQL} where r.rec_id = $1", rec_id)


async def set_reaction(conn: asyncpg.Connection, rec_id: int, reaction: str | None, now: datetime) -> None:
    await conn.execute(
        "update private.recommendations set reaction = $2, reacted_at = case when $2::text is null then null else $3::timestamptz end where rec_id = $1",
        rec_id,
        reaction,
        now,
    )


async def replace_cards(
    conn: asyncpg.Connection, user_id: str, picks: list[tuple[int, str]], now: datetime
) -> None:
    """반응 없는 기존 카드 삭제 → 새 카드 upsert(shown_at = now)."""
    await conn.execute("delete from private.recommendations where user_id = $1 and reaction is null", user_id)
    for event_id, method in picks:
        await conn.execute(
            """insert into private.recommendations (user_id, event_id, shown_at, method) values ($1,$2,$3,$4)
               on conflict (user_id, event_id) do update set shown_at = excluded.shown_at, method = excluded.method""",
            user_id,
            event_id,
            now,
            method,
        )


async def reacted_event_ids(conn: asyncpg.Connection, user_id: str) -> tuple[list[int], list[int]]:
    rows = await conn.fetch(
        "select event_id, reaction from private.recommendations where user_id = $1 and reaction is not null",
        user_id,
    )
    saved = [r["event_id"] for r in rows if r["reaction"] == "saved"]
    dismissed = [r["event_id"] for r in rows if r["reaction"] == "not_interested"]
    return saved, dismissed
