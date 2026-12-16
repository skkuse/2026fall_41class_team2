"""i-Campus .ics 가져오기·파싱·동기화 (README 3.2, 11.4). 정기 작업도 이 코드를 쓴다."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken

from skkey.api.services.tasks import detect_kind
from skkey.db.repos import tasks as task_repo
from skkey.rules.semester import KST

WINDOW_BEFORE = timedelta(days=14)
WINDOW_AFTER = timedelta(days=120)
USER_AGENT = "SKKEY-bot/1.0 (SWE3002 student project)"


class IcsError(Exception):
    pass


@dataclass
class IcsItem:
    external_uid: str
    title: str
    kind: str
    due_at: datetime
    course_name: str | None
    url: str | None


def valid_url(url: str) -> bool:
    return url.startswith("https://") and ".ics" in url.lower()


def encrypt(key: str, url: str) -> str:
    return Fernet(key.encode()).encrypt(url.encode()).decode()


def decrypt(key: str, token: str) -> str:
    try:
        return Fernet(key.encode()).decrypt(token.encode()).decode()
    except InvalidToken as e:
        raise IcsError("decrypt_failed") from e


async def fetch(url: str, timeout: float = 10.0) -> bytes:
    try:
        async with httpx.AsyncClient(
            timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT}
        ) as c:
            r = await c.get(url)
            r.raise_for_status()
            return r.content
    except httpx.HTTPError as e:
        raise IcsError("fetch_failed") from e


_COURSE = re.compile(r"\s*\[([^\]]{1,80})\]\s*")


def split_course(summary: str) -> tuple[str, str | None]:
    m = _COURSE.search(summary)
    if not m:
        return summary.strip(), None
    title = (summary[: m.start()] + " " + summary[m.end() :]).strip()
    return (title or summary.strip()), m.group(1).strip()


def _to_dt(v: Any) -> datetime:
    if isinstance(v, datetime):
        if v.tzinfo is None:  # 떠 있는 시각은 KST로 본다
            v = v.replace(tzinfo=KST)
        return v
    if isinstance(v, date):  # 하루 종일 일정은 그날 23:59 KST
        return datetime.combine(v, time(23, 59), tzinfo=KST)
    raise IcsError("bad_date")


def parse(data: bytes, now: datetime) -> tuple[list[IcsItem], datetime, datetime]:
    import icalendar
    import recurring_ical_events

    try:
        cal = icalendar.Calendar.from_ical(data)
    except Exception as e:  # noqa: BLE001
        raise IcsError("parse_failed") from e
    if cal.name != "VCALENDAR":
        raise IcsError("parse_failed")
    recurring_uids = {
        str(c.get("UID"))
        for c in cal.walk("VEVENT")
        if c.get("RRULE") is not None or c.get("RDATE") is not None
    }
    start, end = now - WINDOW_BEFORE, now + WINDOW_AFTER
    items: dict[str, IcsItem] = {}
    try:
        occurrences = recurring_ical_events.of(cal).between(start, end)
    except Exception as e:  # noqa: BLE001
        raise IcsError("parse_failed") from e
    for ev in occurrences:
        if ev.name != "VEVENT":
            continue
        uid = str(ev.get("UID") or "")
        dtstart = ev.get("DTSTART")
        dtend = ev.get("DTEND")
        if dtstart is None and dtend is None:
            continue
        due = _to_dt((dtend or dtstart).dt)
        if (
            dtend is not None
            and not isinstance(dtend.dt, datetime)
            and dtstart is not None
            and not isinstance(dtstart.dt, datetime)
        ):
            # 하루 종일 일정의 DTEND는 다음 날(배타)이므로 시작일 23:59로 둔다
            due = _to_dt(dtstart.dt)
        summary = str(ev.get("SUMMARY") or "(제목 없음)")
        desc = str(ev.get("DESCRIPTION") or "")
        title, course = split_course(summary)
        ext = uid
        if uid in recurring_uids:  # 반복 일정의 각 회차
            ext = f"{uid}:{_to_dt(dtstart.dt).isoformat() if dtstart is not None else due.isoformat()}"
        url = ev.get("URL")
        items[ext] = IcsItem(
            external_uid=ext[:500],
            title=title[:300],
            kind=detect_kind(title, desc, uid),
            due_at=due,
            course_name=course,
            url=str(url) if url else None,
        )
    return list(items.values()), start, end


async def sync_items(
    conn: Any, user_id: str, items: list[IcsItem], start: datetime, end: datetime
) -> tuple[int, int]:
    """만들거나 고치고, 받은 범위 안에서 사라진 미완료 할 일은 지운다. (새로 만든 수, 지운 수)"""
    created = 0
    for it in items:
        if await task_repo.upsert_external(
            conn, user_id, "ics", it.external_uid, it.title, it.kind, it.due_at, it.course_name, it.url
        ):
            created += 1
    removed = await task_repo.delete_missing_ics(conn, user_id, [i.external_uid for i in items], start, end)
    return created, removed
