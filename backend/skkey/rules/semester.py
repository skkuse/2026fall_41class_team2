"""학기 표기 (README 9.3). "YYYY-1"(3~8월), "YYYY-2"(9~2월). 계절학기는 다루지 않는다."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
_SEM_RE = re.compile(r"^(\d{4})-([12])$")


def to_kst(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(KST)


def is_semester(s: str) -> bool:
    return bool(_SEM_RE.match(s))


def split(s: str) -> tuple[int, int]:
    m = _SEM_RE.match(s)
    if not m:
        raise ValueError(f"학기 형식이 아닙니다: {s}")
    return int(m.group(1)), int(m.group(2))


def key(s: str) -> int:
    y, t = split(s)
    return y * 2 + (t - 1)


def from_key(k: int) -> str:
    return f"{k // 2}-{k % 2 + 1}"


def current_semester(now: datetime) -> str:
    d = to_kst(now)
    if 3 <= d.month <= 8:
        return f"{d.year}-1"
    if d.month >= 9:
        return f"{d.year}-2"
    return f"{d.year - 1}-2"


def next_semester(now: datetime) -> str:
    return add(current_semester(now), 1)


def add(s: str, n: int) -> str:
    return from_key(key(s) + n)


def semesters_between(a: str, b: str) -> list[str]:
    """a부터 b까지(양 끝 포함) 정규 학기 목록. a > b면 빈 목록."""
    return [from_key(k) for k in range(key(a), key(b) + 1)]


def grade_of(s: str, admission_year: int) -> int:
    """그 학기가 입학년도 기준 몇 학년인지(휴학 없이 가정)."""
    y, _ = split(s)
    return y - admission_year + 1


def to_korean(s: str) -> str:
    y, t = split(s)
    return f"{y}년 {t}학기"


_P_FULL = re.compile(r"(20\d{2})\s*(?:년)?\s*[-./ ]?\s*([12])\s*학기")
_P_DASH = re.compile(r"(?<!\d)(20\d{2}|\d{2})\s*-\s*([12])(?!\d)")
_P_SEASON = re.compile(r"(20\d{2})\s*년?\s*(봄|가을)")
_P_GRADE = re.compile(r"([1-6])\s*학년\s*([12])\s*학기")


def parse_korean(text: str, admission_year: int | None = None) -> str | None:
    """'2030년 1학기', '2030-1', '30-1', '2030년 가을', '4학년 2학기'(입학년도 기준)를 학기 표기로."""
    m = _P_FULL.search(text)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    m = _P_SEASON.search(text)
    if m:
        return f"{m.group(1)}-{1 if m.group(2) == '봄' else 2}"
    m = _P_GRADE.search(text)
    if m and admission_year:
        return f"{admission_year + int(m.group(1)) - 1}-{m.group(2)}"
    m = _P_DASH.search(text)
    if m:
        y = m.group(1)
        year = int(y) if len(y) == 4 else 2000 + int(y)
        return f"{year}-{m.group(2)}"
    return None
