"""규칙 기반 질문 파서 (README 9.5-1): LLM을 쓸 수 없을 때 understand를 대신한다."""

from __future__ import annotations

import re
from typing import Any

from skkey.contracts.agent import ChatTurn
from skkey.rules import semester as sem

CODE_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{3}\d{4}|TBD-[A-Z0-9]{2,8})(?![0-9])", re.I)
AREA_WORDS: list[tuple[str, str]] = [
    ("기초필수", "major_core"),
    ("전공코어", "major_core"),
    ("코어", "major_core"),
    ("전공핵심", "major_key"),
    ("전공심화", "major_adv"),
    ("심화", "major_adv"),
    ("학석", "major_adv"),
    ("전공일반", "major_general"),
    ("실험실습", "major_lab"),
    ("실험", "major_lab"),
    ("DS", "ds"),
    ("자유선택", "free"),
    ("일반선택", "free"),
]
FACT_PAT = re.compile(r"(관심|가\s*보고\s*싶|하고\s*싶|준비\s*중|계획|목표로|희망)")


def find_area(text: str, area_names: dict[str, str]) -> str | None:
    """영역 이름(규칙의 name) 또는 흔한 별칭 → 영역 id. 못 찾으면 '…로 들었어' 앞 낱말 그대로."""
    for name, aid in sorted(area_names.items(), key=lambda x: -len(x[0])):
        if name and name in text:
            return aid
    for w, aid in AREA_WORDS:
        if w in text:
            return aid
    m = re.search(r"([가-힣A-Za-z·/]+?)\s*(?:으로|로)\s*(?:들었|인정|이수|했|쳐)", text)
    if m:
        return m.group(1)
    return None


def parse(
    message: str,
    history: list[ChatTurn],
    admission_year: int | None,
    area_names: dict[str, str],
    course_names: dict[str, str],
) -> dict[str, Any]:
    text = message.strip()
    slots: dict[str, Any] = {
        "target_semester": None,
        "credits_per_semester": None,
        "course_code": None,
        "course_name": None,
        "claimed_area": None,
        "honors": None,
        "facts": [],
    }
    target = sem.parse_korean(text, admission_year)
    if target and sem.is_semester(target):
        slots["target_semester"] = target
    m = re.search(
        r"(?:학기\s*(?:당|에|마다)?|한\s*학기(?:에)?)\s*(\d{1,2})\s*학점|(\d{1,2})\s*학점\s*(?:씩|정도)", text
    )
    if m:
        n = int(m.group(1) or m.group(2))
        if 1 <= n <= 24:
            slots["credits_per_semester"] = n
    if "성적우수" in text or "추가 수강" in text or "+3" in text:
        slots["honors"] = True
    cm = CODE_RE.search(text)
    if cm:
        slots["course_code"] = cm.group(1).upper()
    else:
        for code, name in sorted(course_names.items(), key=lambda x: -len(x[1])):
            if name and len(name) >= 3 and name in text:
                slots["course_code"], slots["course_name"] = code, name
                break
    has_claim_verb = bool(re.search(r"(으로|로)\s*(들었|인정|이수|쳐|들어)", text)) or "영역" in text
    if slots["course_code"] and has_claim_verb:
        slots["claimed_area"] = find_area(text, area_names)
    if FACT_PAT.search(text) and not slots["course_code"]:
        for part in re.split(r"[.!?\n]", text):
            if FACT_PAT.search(part) and len(part.strip()) >= 4:
                slots["facts"].append(part.strip()[:100])

    prev_asked_target = any(t.role == "assistant" and "목표 졸업 학기" in t.content for t in history[-2:])
    if slots["course_code"] and slots["claimed_area"]:
        intent = "claim"
    elif re.search(r"로드맵|계획|졸업하려면|언제\s*졸업|몇\s*학기|역산|학기별", text):
        intent = "roadmap"
    elif re.search(r"추천|뭐\s*들어|무슨\s*과목|어떤\s*과목|다음\s*학기|수강\s*계획|들을\s*과목", text):
        intent = "courses"
    elif re.search(r"남았|남은|진단|부족|모자라|졸업까지|얼마나|채웠|충족|졸업\s*가능|졸업할\s*수", text):
        intent = "diagnose"
    elif slots["target_semester"] or slots["credits_per_semester"]:
        intent = "roadmap" if prev_asked_target or slots["target_semester"] else "set_credits"
        if not prev_asked_target and slots["target_semester"] and len(text) < 20:
            intent = "set_target"
    elif re.search(r"규정|조건|뭐야|무엇|어떻게|알려|있어\?|인가요|\?", text):
        intent = "question"
    else:
        intent = "other"
    return {"intent": intent, **slots}
