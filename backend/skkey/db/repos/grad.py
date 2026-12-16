"""이수 내역, 대화, 로드맵, 신고 SQL."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

import asyncpg


async def list_transcript(conn: asyncpg.Connection, user_id: str) -> list[asyncpg.Record]:
    return await conn.fetch(
        """select record_id, course_code, course_name, credit::float8 as credit, semester, area, updated_at
           from private.transcripts where user_id = $1 order by semester nulls last, course_code nulls last, record_id""",
        user_id,
    )


async def replace_transcript(conn: asyncpg.Connection, user_id: str, records: list[dict[str, Any]]) -> None:
    await conn.execute("delete from private.transcripts where user_id = $1", user_id)
    for r in records:
        await conn.execute(
            """insert into private.transcripts (user_id, course_code, course_name, credit, semester, area)
               values ($1,$2,$3,$4,$5,$6)""",
            user_id,
            r.get("course_code"),
            r.get("course_name"),
            r["credit"],
            r.get("semester"),
            r["area"],
        )


async def set_record_area(conn: asyncpg.Connection, user_id: str, course_code: str, area: str) -> bool:
    res = await conn.execute(
        "update private.transcripts set area = $3, updated_at = now() where user_id = $1 and course_code = $2",
        user_id,
        course_code,
        area,
    )
    return res.endswith(" 1")


# ------------------------------------------------------------------ chat
async def count_user_messages_since(conn: asyncpg.Connection, user_id: str, since: datetime) -> int:
    return int(
        await conn.fetchval(
            "select count(*) from private.chat_messages where user_id = $1 and role = 'user' and created_at >= $2",
            user_id,
            since,
        )
    )


async def add_message(
    conn: asyncpg.Connection, user_id: str, role: str, content: str, payload: dict[str, Any] | None = None
) -> int:
    return int(
        await conn.fetchval(
            "insert into private.chat_messages (user_id, role, content, payload) values ($1,$2,$3,$4) returning msg_id",
            user_id,
            role,
            content,
            payload,
        )
    )


async def history(conn: asyncpg.Connection, user_id: str, limit: int) -> list[asyncpg.Record]:
    rows = await conn.fetch(
        """select msg_id, role, content, created_at, payload from private.chat_messages
           where user_id = $1 order by created_at desc, msg_id desc limit $2""",
        user_id,
        limit,
    )
    return list(reversed(rows))


async def get_message(conn: asyncpg.Connection, msg_id: int) -> asyncpg.Record | None:
    return await conn.fetchrow("select * from private.chat_messages where msg_id = $1", msg_id)


async def previous_user_message(conn: asyncpg.Connection, user_id: str, msg_id: int) -> asyncpg.Record | None:
    return await conn.fetchrow(
        """select * from private.chat_messages where user_id = $1 and role = 'user' and msg_id < $2
           order by msg_id desc limit 1""",
        user_id,
        msg_id,
    )


# ------------------------------------------------------------------ roadmaps
async def save_roadmap(conn: asyncpg.Connection, user_id: str, roadmap: dict[str, Any]) -> str:
    plan_id = str(roadmap.get("plan_id") or uuid.uuid4())
    try:
        uuid.UUID(plan_id)
    except ValueError:
        plan_id = str(uuid.uuid4())
    if await conn.fetchval("select exists(select 1 from private.roadmaps where plan_id = $1::uuid)", plan_id):
        plan_id = str(uuid.uuid4())
    for s in roadmap["semesters"]:
        await conn.execute(
            """insert into private.roadmaps (user_id, semester, course_codes, candidate_codes, articles, violations,
                                             plan_id, target_semester, detail)
               values ($1,$2,$3,$4,$5,0,$6,$7,$8)""",
            user_id,
            s["semester"],
            [c.get("code") or f"SLOT:{c.get('slot')}" for c in s["courses"]],
            s.get("candidates") or {},
            roadmap.get("articles") or [],
            plan_id,
            roadmap["target_semester"],
            {"semester": s, "credits_per_semester": roadmap["credits_per_semester"]},
        )
    if not roadmap["semesters"]:  # 이미 졸업 요건을 채운 빈 로드맵도 묶음 하나로 남긴다
        await conn.execute(
            """insert into private.roadmaps (user_id, semester, course_codes, candidate_codes, articles, violations,
                                             plan_id, target_semester, detail)
               values ($1,$2,'{}','{}',$3,0,$4,$2,$5)""",
            user_id,
            roadmap["target_semester"],
            roadmap.get("articles") or [],
            plan_id,
            {"semester": None, "credits_per_semester": roadmap["credits_per_semester"]},
        )
    return plan_id


async def load_roadmap(
    conn: asyncpg.Connection, user_id: str, plan_id: str | None = None
) -> list[asyncpg.Record]:
    if plan_id is None:
        plan_id = await conn.fetchval(
            "select plan_id::text from private.roadmaps where user_id = $1 order by created_at desc, roadmap_id desc limit 1",
            user_id,
        )
        if plan_id is None:
            return []
    return await conn.fetch(
        "select * from private.roadmaps where user_id = $1 and plan_id = $2::uuid order by roadmap_id",
        user_id,
        plan_id,
    )


# ------------------------------------------------------------------ reports
REPORT_COLS = (
    "report_id, msg_id, kind, content, status, resolution, created_at, resolved_at, admin_note, ref_url"
)


async def create_report(
    conn: asyncpg.Connection,
    user_id: str,
    kind: str,
    content: str,
    msg_id: int | None = None,
    ref_url: str | None = None,
) -> int:
    return int(
        await conn.fetchval(
            "insert into private.reports (user_id, msg_id, kind, content, ref_url) values ($1,$2,$3,$4,$5) returning report_id",
            user_id,
            msg_id,
            kind,
            content,
            ref_url,
        )
    )


async def my_reports(conn: asyncpg.Connection, user_id: str) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"select {REPORT_COLS} from private.reports where user_id = $1 and kind = 'student' order by created_at desc",
        user_id,
    )


async def admin_reports(
    conn: asyncpg.Connection, status: str | None, kind: str | None
) -> list[asyncpg.Record]:
    return await conn.fetch(
        f"""select {REPORT_COLS}, user_id::text as user_id from private.reports
            where ($1::text is null or status = $1) and ($2::text is null or kind = $2)
            order by created_at desc limit 200""",
        status,
        kind,
    )


async def get_report(conn: asyncpg.Connection, report_id: int) -> asyncpg.Record | None:
    return await conn.fetchrow(
        f"select {REPORT_COLS}, user_id::text as user_id from private.reports where report_id = $1", report_id
    )


async def resolve_report(
    conn: asyncpg.Connection, report_id: int, resolution: str, note: str | None, now: datetime
) -> None:
    await conn.execute(
        "update private.reports set status = 'resolved', resolution = $2, admin_note = $3, resolved_at = $4 where report_id = $1",
        report_id,
        resolution,
        note,
        now,
    )


async def open_task_exists(conn: asyncpg.Connection, ref_url: str, content: str) -> bool:
    return bool(
        await conn.fetchval(
            "select exists(select 1 from private.reports where kind = 'task' and ref_url = $1 and content = $2)",
            ref_url,
            content,
        )
    )
