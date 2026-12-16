"""private.tasks, ics_links, candidate_dismissals SQL."""

from __future__ import annotations

from datetime import datetime

import asyncpg

TASK_COLS = "task_id, user_id::text as user_id, source, title, kind, due_at, status, done_at, estimated_minutes, external_uid, course_name, url"


async def list_range(
    conn: asyncpg.Connection,
    user_id: str,
    start: datetime | None,
    end: datetime | None,
    status: str | None = None,
    limit: int = 500,
) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"""select {TASK_COLS} from private.tasks
            where user_id = $1 and ($2::timestamptz is null or due_at >= $2)
              and ($3::timestamptz is null or due_at <= $3) and ($4::text is null or status = $4)
            order by due_at, task_id limit $5""",
        user_id,
        start,
        end,
        status,
        limit,
    )


async def list_home(
    conn: asyncpg.Connection, user_id: str, start: datetime, end: datetime, today_start: datetime
) -> list[asyncpg.Record]:
    """todo이면서 마감이 14일 전~30일 뒤 + 오늘 완료한 일, 마감순 최대 50개."""
    return await conn.fetch(
        f"""select {TASK_COLS} from private.tasks
            where user_id = $1 and (
              (status = 'todo' and due_at between $2 and $3) or (status = 'done' and done_at >= $4))
            order by due_at, task_id limit 50""",
        user_id,
        start,
        end,
        today_start,
    )


async def list_open_for_plan(conn: asyncpg.Connection, user_id: str, until: datetime) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"select {TASK_COLS} from private.tasks where user_id = $1 and status = 'todo' and due_at <= $2 order by due_at limit 500",
        user_id,
        until,
    )


async def list_week(
    conn: asyncpg.Connection, user_id: str, start: datetime, end: datetime
) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"select {TASK_COLS} from private.tasks where user_id = $1 and due_at >= $2 and due_at <= $3",
        user_id,
        start,
        end,
    )


async def get(conn: asyncpg.Connection, task_id: int) -> asyncpg.Record | None:
    return await conn.fetchrow(f"select {TASK_COLS} from private.tasks where task_id = $1", task_id)


async def create(
    conn: asyncpg.Connection,
    user_id: str,
    source: str,
    title: str,
    kind: str,
    due_at: datetime,
    estimated_minutes: int | None,
    external_uid: str | None = None,
    course_name: str | None = None,
    url: str | None = None,
) -> asyncpg.Record | None:
    return await conn.fetchrow(
        f"""insert into private.tasks (user_id, source, title, kind, due_at, estimated_minutes, external_uid, course_name, url)
            values ($1,$2,$3,$4,$5,$6,$7,$8,$9)
            on conflict (user_id, source, external_uid) do nothing
            returning {TASK_COLS}""",
        user_id,
        source,
        title,
        kind,
        due_at,
        estimated_minutes,
        external_uid,
        course_name,
        url,
    )


async def find_by_uid(
    conn: asyncpg.Connection, user_id: str, source: str, external_uid: str
) -> asyncpg.Record | None:
    return await conn.fetchrow(
        f"select {TASK_COLS} from private.tasks where user_id = $1 and source = $2 and external_uid = $3",
        user_id,
        source,
        external_uid,
    )


async def set_status(conn: asyncpg.Connection, task_id: int, status: str, now: datetime) -> None:
    await conn.execute(
        "update private.tasks set status = $2, done_at = case when $2::text = 'done' then $3::timestamptz else null end where task_id = $1",
        task_id,
        status,
        now,
    )


async def set_minutes(conn: asyncpg.Connection, task_id: int, minutes: int) -> None:
    await conn.execute("update private.tasks set estimated_minutes = $2 where task_id = $1", task_id, minutes)


async def delete(conn: asyncpg.Connection, task_id: int) -> None:
    await conn.execute("delete from private.tasks where task_id = $1", task_id)


async def upsert_external(
    conn: asyncpg.Connection,
    user_id: str,
    source: str,
    external_uid: str,
    title: str,
    kind: str,
    due_at: datetime,
    course_name: str | None,
    url: str | None,
) -> bool:
    """만들거나 고친다. 완료한 할 일의 상태는 바꾸지 않는다. 새로 만들었으면 True."""
    row = await conn.fetchrow(
        """insert into private.tasks (user_id, source, external_uid, title, kind, due_at, course_name, url)
           values ($1,$2,$3,$4,$5,$6,$7,$8)
           on conflict (user_id, source, external_uid) do update
             set title = excluded.title, kind = excluded.kind, due_at = excluded.due_at,
                 course_name = excluded.course_name, url = excluded.url
           returning (xmax = 0) as inserted""",
        user_id,
        source,
        external_uid,
        title,
        kind,
        due_at,
        course_name,
        url,
    )
    return bool(row and row["inserted"])


async def delete_missing_ics(
    conn: asyncpg.Connection, user_id: str, keep_uids: list[str], start: datetime, end: datetime
) -> int:
    res = await conn.execute(
        """delete from private.tasks where user_id = $1 and source = 'ics' and status = 'todo'
             and due_at between $3 and $4 and not (external_uid = any($2::text[]))""",
        user_id,
        keep_uids,
        start,
        end,
    )
    return int(res.split()[-1])


async def delete_open_ics(conn: asyncpg.Connection, user_id: str) -> None:
    await conn.execute(
        "delete from private.tasks where user_id = $1 and source = 'ics' and status = 'todo'", user_id
    )


# ------------------------------------------------------------------ ics_links
async def get_ics(conn: asyncpg.Connection, user_id: str) -> asyncpg.Record | None:
    return await conn.fetchrow("select * from private.ics_links where user_id = $1", user_id)


async def upsert_ics(conn: asyncpg.Connection, user_id: str, encrypted_url: str) -> None:
    await conn.execute(
        """insert into private.ics_links (user_id, encrypted_url) values ($1, $2)
           on conflict (user_id) do update set encrypted_url = excluded.encrypted_url, last_error = null""",
        user_id,
        encrypted_url,
    )


async def mark_ics(
    conn: asyncpg.Connection, user_id: str, synced_at: datetime | None, error: str | None
) -> None:
    if error:
        await conn.execute("update private.ics_links set last_error = $2 where user_id = $1", user_id, error)
    else:
        await conn.execute(
            "update private.ics_links set last_synced_at = $2, last_error = null where user_id = $1",
            user_id,
            synced_at,
        )


async def delete_ics(conn: asyncpg.Connection, user_id: str) -> None:
    await conn.execute("delete from private.ics_links where user_id = $1", user_id)


async def all_ics(conn: asyncpg.Connection) -> list[asyncpg.Record]:
    return await conn.fetch(
        "select user_id::text as user_id, encrypted_url from private.ics_links order by ics_link_id"
    )


# ------------------------------------------------------------------ 기한 후보
CANDIDATE_SQL = """
  from knowledge.notices n
  where n.deadline > $2 and n.posted_at >= $3
    and not exists (select 1 from private.candidate_dismissals d where d.user_id = $1 and d.notice_id = n.notice_id)
    and not exists (select 1 from private.tasks t where t.user_id = $1 and t.source = 'notice'
                    and t.external_uid = 'notice:' || n.notice_id)
"""


async def list_candidates(
    conn: asyncpg.Connection, user_id: str, now: datetime, since: datetime
) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"select n.notice_id, n.title, n.deadline, n.url {CANDIDATE_SQL} order by n.deadline limit 50",
        user_id,
        now,
        since,
    )


async def count_candidates(conn: asyncpg.Connection, user_id: str, now: datetime, since: datetime) -> int:
    return int(await conn.fetchval(f"select count(*) {CANDIDATE_SQL}", user_id, now, since))


async def dismiss_candidate(conn: asyncpg.Connection, user_id: str, notice_id: int) -> None:
    await conn.execute(
        "insert into private.candidate_dismissals (user_id, notice_id) values ($1,$2) on conflict do nothing",
        user_id,
        notice_id,
    )
