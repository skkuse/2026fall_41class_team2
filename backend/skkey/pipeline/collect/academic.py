"""academic-tasks: 학사 마감·신입생 체크리스트를 학생 할 일로 넣기(새로 생긴 항목만) (README 11.1, 11.3)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from skkey.api.services.academic import copy_academic_tasks, load_calendar
from skkey.pipeline.db import pipeline_pool


async def run(settings: Any, args: Any) -> dict[str, int]:
    now = datetime.now(UTC)
    added = students = 0
    async with pipeline_pool(settings) as pool:
        async with pool.acquire() as conn:
            calendar, _ = await load_calendar(conn)
            users = await conn.fetch(
                """select u.user_id::text as user_id, (m.value)::text::int as year from private.users u
                   left join private.memory m on m.user_id = u.user_id and m.key = 'admission_year'"""
            )
        for u in users:
            async with pool.acquire() as conn:
                added += await copy_academic_tasks(conn, u["user_id"], int(u["year"] or 0), now, calendar)
            students += 1
    return {"students": students, "added": added, "calendar_items": len(calendar)}
