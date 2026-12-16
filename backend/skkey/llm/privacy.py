"""보내기 직전 개인정보 검사 (README 10.1)."""

from __future__ import annotations

import re

MASK = "[가림]"
_PATTERNS = [
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),  # 이메일
    re.compile(r"\d{6}\s*-\s*[1-4]\d{6}"),  # 주민번호 형태
    re.compile(r"(?<!\d)01[016789][-\s.]?\d{3,4}[-\s.]?\d{4}(?!\d)"),  # 휴대전화
    re.compile(r"(?<!\d)0\d{1,2}-\d{3,4}-\d{4}(?!\d)"),  # 유선전화
    re.compile(r"(?<!\d)20\d{8}(?!\d)"),  # 학번 형태
]


def scrub(text: str) -> str:
    for p in _PATTERNS:
        text = p.sub(MASK, text)
    return text


def has_personal(text: str) -> bool:
    return any(p.search(text) for p in _PATTERNS)
