"""할 일 표시 상태, 경고 배너, 종류 판정 (README 3.2). SQL 없음."""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta
from typing import Any

from skkey.contracts.api import BannerSection, TaskOut
from skkey.contracts.domain import DEFAULT_MINUTES, Task
from skkey.rules.semester import KST, to_kst

DELETABLE_SOURCES = {"manual", "notice", "posting"}


def display_state(status: str, due_at: datetime, now: datetime) -> str:
    if status == "done":
        return "done"
    if due_at < now:
        return "overdue"
    if due_at <= now + timedelta(hours=24):
        return "imminent"
    return "todo"


def to_out(r: Any, now: datetime) -> TaskOut:
    return TaskOut(
        task_id=r["task_id"],
        source=r["source"],
        title=r["title"],
        kind=r["kind"],
        due_at=r["due_at"],
        status=r["status"],
        done_at=r["done_at"],
        estimated_minutes=r["estimated_minutes"] or DEFAULT_MINUTES[r["kind"]],
        display_state=display_state(r["status"], r["due_at"], now),  # type: ignore[arg-type]
        course_name=r["course_name"],
        url=r["url"],
        deletable=r["source"] in DELETABLE_SOURCES,
    )


def to_domain(r: Any) -> Task:
    return Task(
        task_id=r["task_id"],
        source=r["source"],
        title=r["title"],
        kind=r["kind"],
        due_at=r["due_at"],
        status=r["status"],
        done_at=r["done_at"],
        estimated_minutes=r["estimated_minutes"],
        course_name=r["course_name"],
        url=r["url"],
    )


def week_range(now: datetime) -> tuple[datetime, datetime]:
    """이번 주 = 월요일 00:00 ~ 일요일 23:59:59 KST."""
    d = to_kst(now).date()
    monday = d - timedelta(days=d.weekday())
    start = datetime.combine(monday, time(0, 0), tzinfo=KST)
    end = start + timedelta(days=7) - timedelta(microseconds=1)
    return start, end


def today_start(now: datetime) -> datetime:
    return datetime.combine(to_kst(now).date(), time(0, 0), tzinfo=KST)


def banner(week_rows: list[Any], open_rows: list[Any], now: datetime) -> BannerSection:
    imminent = sum(
        1 for r in open_rows if r["status"] == "todo" and now <= r["due_at"] <= now + timedelta(hours=24)
    )
    overdue = sum(1 for r in open_rows if r["status"] == "todo" and r["due_at"] < now)
    week_total = len(week_rows)
    on_time = sum(
        1 for r in week_rows if r["status"] == "done" and r["done_at"] and r["done_at"] <= r["due_at"]
    )
    missed = sum(
        1
        for r in week_rows
        if r["due_at"] < now and not (r["status"] == "done" and r["done_at"] and r["done_at"] <= r["due_at"])
    )
    return BannerSection(
        imminent=imminent, overdue=overdue, week_total=week_total, week_done_on_time=on_time, missed=missed
    )


_KIND_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("quiz", re.compile(r"퀴즈|quiz", re.I)),
    ("exam", re.compile(r"시험|중간고사|기말고사|exam", re.I)),
    ("lecture", re.compile(r"강의|동영상|출석|lecture|video", re.I)),
    ("assignment", re.compile(r"과제|assignment|레포트|report", re.I)),
]


def detect_kind(title: str, description: str = "", uid: str = "") -> str:
    """제목·설명·UID로 종류 판정 [구현 결정]."""
    text = f"{title}\n{description}"
    for kind, pat in _KIND_RULES[:3]:
        if pat.search(text):
            return kind
    if "assignment" in uid.lower() or _KIND_RULES[3][1].search(text):
        return "assignment"
    return "other"
