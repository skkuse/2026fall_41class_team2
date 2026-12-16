"""knowledge 스키마 읽기(API·정기 작업)와 꼭 알아야 할 것 쓰기."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import asyncpg

NOTICE_COLS = "notice_id, category, title, summary, posted_at, deadline, url, must_from, must_to"


async def list_notices(
    conn: asyncpg.Connection,
    category: str | None,
    q: str | None,
    cursor: tuple[datetime, int] | None,
    limit: int = 20,
) -> list[asyncpg.Record]:
    args: list[Any] = [category, f"%{q}%" if q else None]
    cur_sql = ""
    if cursor:
        args += [cursor[0], cursor[1]]
        cur_sql = "and (posted_at, notice_id) < ($3, $4)"
    args.append(limit)
    return await conn.fetch(
        f"""select {NOTICE_COLS} from knowledge.notices
            where ($1::text is null or category = $1)
              and ($2::text is null or title ilike $2 or summary ilike $2) {cur_sql}
            order by posted_at desc, notice_id desc limit ${len(args)}""",
        *args,
    )


async def must_know(conn: asyncpg.Connection, now: datetime, limit: int = 5) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"""select {NOTICE_COLS} from knowledge.notices
            where must_from is not null and must_to is not null and must_from <= $1 and $1 <= must_to
            order by must_from desc, notice_id desc limit $2""",
        now,
        limit,
    )


async def get_notice(conn: asyncpg.Connection, notice_id: int) -> asyncpg.Record | None:
    return await conn.fetchrow(
        f"select {NOTICE_COLS}, source from knowledge.notices where notice_id = $1", notice_id
    )


async def admin_search_notices(
    conn: asyncpg.Connection, q: str | None, limit: int = 50
) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"""select {NOTICE_COLS}, source from knowledge.notices
            where ($1::text is null or title ilike $1 or summary ilike $1)
            order by (source = 'academic_calendar') desc, posted_at desc limit $2""",
        f"%{q}%" if q else None,
        limit,
    )


async def must_know_all(conn: asyncpg.Connection) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"select {NOTICE_COLS}, source from knowledge.notices where must_from is not null order by must_from desc limit 200"
    )


async def set_must_know(
    conn: asyncpg.Connection, notice_id: int, start: datetime | None, end: datetime | None
) -> bool:
    res = await conn.execute(
        "update knowledge.notices set must_from = $2, must_to = $3 where notice_id = $1",
        notice_id,
        start,
        end,
    )
    return res.endswith(" 1")


# ------------------------------------------------------------------ 행사·카드 후보
async def candidate_events(
    conn: asyncpg.Connection, user_id: str, now: datetime, always_open_since: datetime
) -> list[asyncpg.Record]:
    """3.5-3의 조건으로 거른 행사와 그 임베딩."""
    return await conn.fetch(
        """select e.event_id, e.kind, e.title, e.starts_at, e.ends_at, e.apply_deadline, e.place, e.topics,
                  n.summary, n.url as source_url, n.posted_at,
                  (select c.embedding from knowledge.knowledge_chunks c
                    where c.doc_type = 'event' and c.ref_id = e.event_id order by c.chunk_id limit 1) as embedding
           from knowledge.events e join knowledge.notices n on n.notice_id = e.notice_id
           where coalesce(e.ends_at, e.starts_at, 'infinity'::timestamptz) > $2
             and (e.apply_deadline is null or e.apply_deadline > $2)
             and (e.starts_at is not null or e.ends_at is not null or e.apply_deadline is not null
                  or n.posted_at >= $3)
             and not exists (select 1 from private.recommendations r where r.user_id = $1
                             and r.event_id = e.event_id and r.reaction = 'not_interested')""",
        user_id,
        now,
        always_open_since,
    )


async def event_vectors(conn: asyncpg.Connection, event_ids: list[int]) -> list[list[float]]:
    if not event_ids:
        return []
    rows = await conn.fetch(
        "select embedding from knowledge.knowledge_chunks where doc_type = 'event' and ref_id = any($1::bigint[])",
        event_ids,
    )
    return [list(r[0]) for r in rows]


async def interest_vectors(conn: asyncpg.Connection, interests: list[str]) -> list[list[float]]:
    if not interests:
        return []
    rows = await conn.fetch(
        "select embedding from knowledge.knowledge_chunks where doc_type = 'interest' and source_url = any($1::text[])",
        [f"interest:{i}" for i in interests],
    )
    return [list(r[0]) for r in rows]


async def events_by_ids(conn: asyncpg.Connection, ids: list[int]) -> list[asyncpg.Record]:
    return await conn.fetch(
        """select e.event_id, e.kind, e.title, e.starts_at, e.ends_at, e.apply_deadline, e.place, e.topics,
                  n.url as source_url
           from knowledge.events e join knowledge.notices n on n.notice_id = e.notice_id
           where e.event_id = any($1::bigint[])""",
        ids,
    )


# ------------------------------------------------------------------ 졸업 규정
async def grad_rules(conn: asyncpg.Connection, admission_year: int) -> list[asyncpg.Record]:
    return await conn.fetch(
        "select * from knowledge.grad_rules where admission_year = $1 order by rule_id", admission_year
    )


async def offerings(conn: asyncpg.Connection, semester: str) -> list[asyncpg.Record]:
    return await conn.fetch(
        "select * from knowledge.offered_courses where semester = $1 order by course_code", semester
    )
