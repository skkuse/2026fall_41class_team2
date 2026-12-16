"""학사 마감·신입생 체크리스트 → 학생 할 일 (README 3.2, 11.3). 가입 시와 정기 작업 academic-tasks가 쓴다."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from skkey.db.repos import tasks as task_repo
from skkey.rules.semester import current_semester, to_kst

CHECKLIST = Path(__file__).resolve().parents[2] / "pipeline" / "data" / "freshman_checklist.yaml"
DEADLINE_WORDS = ("신청", "정정", "마감", "납부", "제출", "휴학", "복학", "포기", "취소")
CALENDAR_SQL = "select text, url from knowledge.raw_documents where source = 'academic_calendar' order by fetched_at desc limit 1"


def deadline_items(calendar: list[dict[str, Any]], semester: str, now: datetime) -> list[dict[str, Any]]:
    """학사일정 표에서 마감성 항목(제목에 신청·정정·마감·납부·제출·휴학·복학 포함)을 고른다."""
    out = []
    for it in calendar:
        title = str(it.get("title") or "")
        if not any(w in title for w in DEADLINE_WORDS):
            continue
        end = it.get("end") or it.get("start")
        if not end:
            continue
        due = datetime.fromisoformat(end)
        if due < now:
            continue
        h = hashlib.sha1(f"{title}|{end}".encode()).hexdigest()[:12]
        out.append(
            {
                "external_uid": f"acad:{semester}:{h}",
                "title": f"[학사] {title}",
                "due_at": due,
                "url": it.get("url"),
            }
        )
    return out


def checklist_items(admission_year: int, now: datetime) -> list[dict[str, Any]]:
    if admission_year != to_kst(now).year or not CHECKLIST.exists():
        return []
    data = yaml.safe_load(CHECKLIST.read_text(encoding="utf-8")) or {}
    out = []
    for it in data.get("items") or []:
        due = datetime.fromisoformat(str(it["due"]))
        if due < now:
            continue
        h = hashlib.sha1(str(it["title"]).encode()).hexdigest()[:12]
        out.append(
            {
                "external_uid": f"fresh:{data.get('semester')}:{h}",
                "title": it["title"],
                "due_at": due,
                "url": it.get("url"),
            }
        )
    return out


async def load_calendar(conn: Any) -> tuple[list[dict[str, Any]], str | None]:
    row = await conn.fetchrow(CALENDAR_SQL)
    if not row or not row["text"]:
        return [], None
    try:
        items = json.loads(row["text"])
    except json.JSONDecodeError:
        return [], row["url"]
    return (items if isinstance(items, list) else []), row["url"]


async def copy_academic_tasks(
    conn: Any, user_id: str, admission_year: int, now: datetime, calendar: list[dict[str, Any]] | None = None
) -> int:
    """새로 생긴 항목만 넣는다. 넣은 수를 돌려준다."""
    url = None
    if calendar is None:
        calendar, url = await load_calendar(conn)
    items = deadline_items(calendar, current_semester(now), now) + checklist_items(admission_year, now)
    n = 0
    for it in items:
        row = await task_repo.create(
            conn,
            user_id,
            "academic",
            it["title"][:300],
            "other",
            it["due_at"],
            None,
            external_uid=it["external_uid"],
            url=it.get("url") or url,
        )
        if row is not None:
            n += 1
    return n
