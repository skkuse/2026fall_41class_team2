"""내 기억: StudentContext 만들기, 기억 제안 검사(README 9.2), 표시 규칙(3.10). SQL 없음(repos 사용)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Any

from skkey.contracts.agent import BudgetHandle, StudentContext
from skkey.contracts.domain import KIND_ORDER_DEFAULT, MemoryUpdate
from skkey.db.repos import users as repo
from skkey.llm.privacy import has_personal
from skkey.rules import semester as sem

CATEGORIES = {"interest", "reaction", "fact", "academic", "preference"}
ALLOWED_KEYS = {
    "student_no",
    "admission_year",
    "target_semester",
    "credits_per_semester",
    "interests",
    "kind_order",
    "settings_text",
    "rec_pref",
    "reaction_summary",
    "honors",
}
UNDELETABLE_KEYS = {"student_no", "admission_year"}
STRUCTURED_EDIT_KEYS = {"student_no", "target_semester", "credits_per_semester", "interests", "kind_order"}
MAX_FACTS = 100
MAX_REACTIONS = 50


def mem_dict(rows: list[Any]) -> dict[str, Any]:
    return {r["key"]: r["value"] for r in rows if r["key"] and not str(r["key"]).startswith("fact:")}


def build_context(
    rows: list[Any], anon_id: str, now: datetime, budget: BudgetHandle | None = None
) -> StudentContext:
    kv = mem_dict(rows)
    facts = [r["content"] for r in rows if r["category"] == "fact"]
    facts = facts[:20]
    year = kv.get("admission_year")
    evaluations = {
        k.split(":", 1)[1]: bool((v or {}).get("done")) for k, v in kv.items() if k.startswith("evaluation:")
    }
    return StudentContext(
        anon_id=anon_id,
        admission_year=int(year) if year is not None else None,
        interests=list(kv.get("interests") or []),
        kind_order=list(kv.get("kind_order") or KIND_ORDER_DEFAULT),
        rec_pref=kv.get("rec_pref"),
        reaction_summary=kv.get("reaction_summary"),
        facts=facts,
        target_semester=kv.get("target_semester"),
        credits_per_semester=int(kv["credits_per_semester"]) if kv.get("credits_per_semester") else None,
        honors=bool(kv.get("honors")),
        evaluations=evaluations,
        now=now,
        llm_budget=budget,
    )


def _evaluation_keys(rows: list[Any]) -> dict[str, bool]:
    return {
        r["key"].split(":", 1)[1]: bool((r["value"] or {}).get("done"))
        for r in rows
        if r["key"] and str(r["key"]).startswith("evaluation:")
    }


def validate_proposal(
    u: MemoryUpdate, student_no: str | None, now: datetime, max_credits: int = 21
) -> MemoryUpdate | None:
    """통과하면 정규화한 제안, 아니면 None."""
    if u.category not in CATEGORIES or not u.content or len(u.content) > 200:
        return None
    text = u.content + " " + (str(u.value) if u.value is not None else "")
    own_no = student_no or ""
    masked = text.replace(own_no, "") if own_no else text
    if has_personal(masked):
        return None
    if u.key is None:
        return u
    if u.key.startswith("evaluation:"):
        if not re.fullmatch(r"evaluation:[a-z_]{2,40}", u.key) or not isinstance(u.value, dict):
            return None
        return u
    if u.key.startswith("fact:"):
        return u
    if u.key not in ALLOWED_KEYS:
        return None
    if u.key == "target_semester":
        if not isinstance(u.value, str) or not sem.is_semester(u.value):
            return None
        if sem.key(u.value) < sem.key(sem.next_semester(now)):
            return None
    if u.key == "credits_per_semester":
        if not isinstance(u.value, int) or not (1 <= u.value <= max_credits):
            return None
    return u


async def save_proposals(
    conn: Any, user_id: str, proposals: list[MemoryUpdate], source: str, student_no: str | None, now: datetime
) -> list[MemoryUpdate]:
    saved: list[MemoryUpdate] = []
    for p in proposals:
        v = validate_proposal(p, student_no, now)
        if v is None:
            continue
        if v.category == "fact" and (v.key is None or v.key.startswith("fact:")):
            existing = await repo.find_fact(conn, user_id, v.content)
            if existing:
                await repo.touch_memory(conn, existing)
            else:
                await repo.insert_memory(conn, user_id, "fact", v.content, source, key=f"fact:{uuid.uuid4()}")
                await repo.trim_category(conn, user_id, "fact", MAX_FACTS)
        elif v.key:
            await repo.upsert_memory_key(conn, user_id, v.key, v.category, v.content, source, v.value)
        else:
            await repo.insert_memory(conn, user_id, v.category, v.content, source)
        saved.append(v)
    return saved


def editable(r: Any) -> bool:
    k = r["key"]
    if k is None or str(k).startswith(("fact:", "evaluation:")):
        return True
    return k not in ("admission_year", "rec_pref", "reaction_summary")


def deletable(r: Any) -> bool:
    return r["key"] not in UNDELETABLE_KEYS


def describe(key: str, value: Any) -> str:
    """구조화 값 → 사람이 읽는 문장."""
    if key == "student_no":
        return f"학번 {value}"
    if key == "admission_year":
        return f"{value}학번(입학년도 {value})"
    if key == "target_semester":
        return f"목표 졸업 학기 {sem.to_korean(value)}"
    if key == "credits_per_semester":
        return f"학기당 {value}학점"
    if key == "interests":
        return "관심 분야: " + ", ".join(value or [])
    if key == "kind_order":
        names = {"lecture": "강의", "quiz": "퀴즈", "assignment": "과제", "exam": "시험", "other": "기타"}
        return "오늘의 플랜 순서: " + " → ".join(names.get(k, k) for k in (value or []))
    if key == "settings_text":
        return f"추천에 바라는 점: {value}"
    if key == "honors":
        return "성적우수자 추가 수강(+3학점) 해당" if value else "성적우수자 추가 수강 해당 없음"
    return str(value)


def rec_pref_text(p: dict[str, Any]) -> list[str]:
    out: list[str] = []
    kinds = {"event": "행사", "lecture": "특강", "club": "동아리"}
    if p.get("include_topics"):
        out.append("포함: " + ", ".join(p["include_topics"]))
    if p.get("exclude_topics"):
        out.append("제외: " + ", ".join(p["exclude_topics"]))
    if p.get("exclude_kinds"):
        out.append("제외 종류: " + ", ".join(kinds.get(k, k) for k in p["exclude_kinds"]))
    for k, topics in (p.get("only") or {}).items():
        out.append(f"{kinds.get(k, k)}는 {', '.join(topics)}만")
    return out
