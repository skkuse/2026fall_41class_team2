"""공고, 바로가기, 지표 SQL."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import asyncpg

POSTING_COLS = (
    "posting_id, source_url, title, category, field, headcount, apply_method, deadline, status, fetched_at"
)


async def open_postings(
    conn: asyncpg.Connection, category: str | None, now: datetime
) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"""select {POSTING_COLS} from private.postings
            where status = 'open' and (deadline is null or deadline > $2) and ($1::text is null or category = $1)
            order by deadline asc nulls last, fetched_at desc""",
        category,
        now,
    )


async def all_postings(conn: asyncpg.Connection) -> list[asyncpg.Record]:
    return await conn.fetch(f"select {POSTING_COLS} from private.postings order by fetched_at desc limit 300")


async def get_posting(conn: asyncpg.Connection, posting_id: int) -> asyncpg.Record | None:
    return await conn.fetchrow(
        f"select {POSTING_COLS} from private.postings where posting_id = $1", posting_id
    )


async def update_posting(conn: asyncpg.Connection, posting_id: int, fields: dict[str, Any]) -> None:
    if not fields:
        return
    keys = list(fields)
    sets = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(keys))
    if "status" in fields:
        si = keys.index("status") + 2
        sets += (
            f", closed_at = case when ${si}::text = 'closed' then coalesce(closed_at, now()) else null end"
        )
    await conn.execute(
        f"update private.postings set {sets} where posting_id = $1", posting_id, *fields.values()
    )


async def upsert_posting(conn: asyncpg.Connection, p: dict[str, Any]) -> None:
    """source_url 기준. 운영자가 removed로 내린 공고는 상태를 바꾸지 않는다."""
    await conn.execute(
        """insert into private.postings (source_url, fetched_at, title, category, field, headcount, apply_method, deadline)
           values ($1,$2,$3,$4,$5,$6,$7,$8)
           on conflict (source_url) do update set title = excluded.title, category = excluded.category,
             field = excluded.field, headcount = excluded.headcount, apply_method = excluded.apply_method,
             deadline = excluded.deadline,
             status = case when private.postings.status = 'removed' then 'removed' else private.postings.status end""",
        p["source_url"],
        p["fetched_at"],
        p["title"],
        p["category"],
        p.get("field"),
        p.get("headcount"),
        p.get("apply_method"),
        p.get("deadline"),
    )


async def close_postings(conn: asyncpg.Connection, now: datetime) -> tuple[int, int, int]:
    a = await conn.execute(
        "update private.postings set status = 'closed', closed_at = $1 where status = 'open' and deadline is not null and deadline <= $1::timestamptz",
        now,
    )
    b = await conn.execute(
        """update private.postings set status = 'closed', closed_at = $1
           where status = 'open' and deadline is null and fetched_at < $1::timestamptz - interval '60 days'""",
        now,
    )
    c = await conn.execute(
        "delete from private.postings where status = 'closed' and closed_at < $1::timestamptz - interval '90 days'",
        now,
    )
    return int(a.split()[-1]), int(b.split()[-1]), int(c.split()[-1])


# ------------------------------------------------------------------ links
LINK_COLS = "link_id, name, url, is_alive, last_checked_at, sort_order"


async def list_links(conn: asyncpg.Connection, alive_only: bool = False) -> list[asyncpg.Record]:
    cond = "where is_alive is distinct from false" if alive_only else ""
    return await conn.fetch(f"select {LINK_COLS} from private.links {cond} order by sort_order, link_id")


async def create_link(
    conn: asyncpg.Connection, name: str, url: str, sort_order: int | None
) -> asyncpg.Record:
    so = sort_order
    if so is None:
        so = int(await conn.fetchval("select coalesce(max(sort_order), 0) + 1 from private.links"))
    row = await conn.fetchrow(
        f"insert into private.links (name, url, sort_order) values ($1,$2,$3) returning {LINK_COLS}",
        name,
        url,
        so,
    )
    assert row is not None
    return row


async def update_link(
    conn: asyncpg.Connection, link_id: int, fields: dict[str, Any]
) -> asyncpg.Record | None:
    if fields:
        sets = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(fields))
        if "url" in fields:
            sets += ", is_alive = null, last_checked_at = null"
        await conn.execute(f"update private.links set {sets} where link_id = $1", link_id, *fields.values())
    return await conn.fetchrow(f"select {LINK_COLS} from private.links where link_id = $1", link_id)


async def delete_link(conn: asyncpg.Connection, link_id: int) -> bool:
    return (await conn.execute("delete from private.links where link_id = $1", link_id)).endswith(" 1")


async def set_link_check(conn: asyncpg.Connection, link_id: int, alive: bool, now: datetime) -> None:
    await conn.execute(
        "update private.links set is_alive = $2, last_checked_at = $3 where link_id = $1", link_id, alive, now
    )


# ------------------------------------------------------------------ metrics
async def metric_rows(
    conn: asyncpg.Connection, metric_ids: list[str], periods: list[str]
) -> list[asyncpg.Record]:
    return await conn.fetch(
        """select metric_id, value::float8 as value, target::float8 as target, period, note, created_at
           from private.metric_logs where metric_id = any($1::text[]) and period = any($2::text[])
           order by created_at""",
        metric_ids,
        periods,
    )


async def upsert_metric(
    conn: asyncpg.Connection, metric_id: str, period: str, value: float, target: float, note: str
) -> None:
    """집계 행(note가 'auto' 또는 'sample:'로 시작)은 같은 지표·기간에 하나만 남긴다."""
    kind = note.split(" ", 1)[0].split(":", 1)[0] if not note.startswith("auto:eval") else "auto:eval"
    await conn.execute(
        """delete from private.metric_logs where metric_id = $1 and period = $2 and subject is null
           and (case when note like 'auto:eval%' then 'auto:eval' else split_part(split_part(note, ' ', 1), ':', 1) end) = $3""",
        metric_id,
        period,
        kind,
    )
    await conn.execute(
        "insert into private.metric_logs (metric_id, value, target, period, note) values ($1,$2,$3,$4,$5)",
        metric_id,
        value,
        target,
        period,
        note,
    )


async def llm_usage_today(
    conn: asyncpg.Connection, period: str, purpose: str | None = None
) -> tuple[int, float]:
    row = await conn.fetchrow(
        """select count(*) as n, coalesce(sum(nullif(split_part(note, '|', 2), '')::float8), 0) as usd
           from private.metric_logs where metric_id = 'llm_call' and period = $1
             and ($2::text is null or split_part(note, '|', 1) = $2)""",
        period,
        purpose,
    )
    assert row is not None
    return int(row["n"]), float(row["usd"])
