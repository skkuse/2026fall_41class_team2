"""i-Campus .ics 파싱 (README 3.2, 11.4). # 할 일 관리, M-01"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from skkey.api.services.ics import IcsError, parse, split_course, valid_url
from skkey.api.services.tasks import detect_kind
from skkey.rules.semester import to_kst

KST = timezone(timedelta(hours=9))
EVAL = Path(__file__).resolve().parents[3] / "evaluation" / "deadlines"
NOW = datetime(2026, 11, 2, 9, 0, tzinfo=KST)


def test_m01_deadline_match_rate() -> None:
    """M-01 마감 일시 일치율 98% 이상(분 단위까지)."""
    items, _, _ = parse((EVAL / "icampus_snapshot.ics").read_bytes(), NOW)
    got = {i.external_uid: i for i in items}
    rows = list(csv.DictReader(open(EVAL / "answers.csv", encoding="utf-8")))
    assert len(rows) == 100
    match = sum(1 for r in rows if r["external_uid"] in got
                and to_kst(got[r["external_uid"]].due_at).strftime("%Y-%m-%d %H:%M") == r["due_kst"])
    kinds = sum(1 for r in rows if r["external_uid"] in got and got[r["external_uid"]].kind == r["kind"])
    assert match / len(rows) >= 0.98, match
    assert kinds == len(rows)


def test_recurring_expanded() -> None:
    items, _, _ = parse((EVAL / "icampus_snapshot.ics").read_bytes(), NOW)
    lectures = [i for i in items if i.external_uid.startswith("event-lecture-series-5000:")]
    assert len(lectures) == 10
    assert len({i.due_at for i in lectures}) == 10
    assert all(i.course_name == "소프트웨어공학개론_SWE3002_41" for i in lectures)


def test_window_limits() -> None:
    later = NOW + timedelta(days=200)
    items, start, end = parse((EVAL / "icampus_snapshot.ics").read_bytes(), later)
    assert all(start <= i.due_at <= end + timedelta(days=1) for i in items)


def test_all_day_is_2359_kst() -> None:
    ics = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:a1\r\nDTSTART;VALUE=DATE:20261120\r\nSUMMARY:x\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    items, _, _ = parse(ics, NOW)
    assert to_kst(items[0].due_at).strftime("%m-%d %H:%M") == "11-20 23:59"


def test_bad_calendar() -> None:
    with pytest.raises(IcsError):
        parse(b"<html>not a calendar</html>", NOW)


def test_split_course_and_kind() -> None:
    assert split_course("과제 1 [운영체제_SWE3004_42]") == ("과제 1", "운영체제_SWE3004_42")
    assert split_course("[자료구조] 퀴즈 2") == ("퀴즈 2", "자료구조")
    assert detect_kind("3주차 동영상") == "lecture"
    assert detect_kind("Quiz 2") == "quiz"
    assert detect_kind("기말고사") == "exam"
    assert detect_kind("Lab report") == "assignment"
    assert detect_kind("무제", uid="event-assignment-1") == "assignment"
    assert detect_kind("팀 면담") == "other"


def test_valid_url() -> None:
    assert valid_url("https://canvas.skku.edu/feeds/calendars/user_abc.ics")
    assert not valid_url("http://canvas.skku.edu/feeds/calendars/user_abc.ics")
    assert not valid_url("https://example.com/calendar")
