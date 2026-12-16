"""check_claim: 학생의 과목 영역 정정을 졸업 규정과 대조 (README 9.9)."""

from __future__ import annotations

from typing import Any

from skkey.contracts.agent import StudentContext
from skkey.contracts.domain import Citation, ClaimCheck, GradRule
from skkey.llm.base import LLMUnavailable, Prompt
from skkey.llm.schemas import ClaimOut


def area_lists(rules: list[GradRule]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for r in rules:
        if r.kind == "credit" and r.detail.get("input", True):
            out[r.area] = list(r.detail.get("courses") or [])
    return out


async def original_supports(
    knowledge: Any, llm: Any, ctx: StudentContext, code: str, name: str, claimed_name: str
) -> Citation | None:
    """규정 원문 조각을 LLM에 주고, quote가 조각 안에 글자 그대로 있을 때만 믿는다."""
    chunks = await knowledge.search_text([code, name], ["grad_rule"], 5)
    if len(chunks) < 5:
        try:
            vec = (await llm.embed([f"{code} {name} {claimed_name}"], "query"))[0]
            seen = {c["chunk_id"] for c in chunks}
            chunks += [c for c in await knowledge.search(vec, ["grad_rule"], 5) if c["chunk_id"] not in seen]
        except Exception:  # noqa: BLE001
            pass
    chunks = chunks[:5]
    if not chunks:
        return None
    prompt = Prompt(
        "claim_check",
        {
            "course_code": code,
            "course_name": name,
            "claimed_area": claimed_name,
            "chunks_json": [c["text"][:1200] for c in chunks],
        },
    )
    try:
        out = await llm.generate_json("claim_check", prompt, ClaimOut, budget=ctx.budget())
    except LLMUnavailable:
        return None
    if out is None or not out.supports or not out.quote.strip():
        return None
    for c in chunks:
        if out.quote.strip() in c["text"]:
            return Citation(
                rule_id=f"chunk:{c['chunk_id']}", article=out.quote.strip(), source_url=c["source_url"]
            )
    return None


async def check_claim(
    knowledge: Any,
    llm: Any,
    ctx: StudentContext,
    course_code: str,
    claimed_area: str,
    rules: list[GradRule] | None = None,
) -> ClaimCheck:
    if rules is None:
        rules = await knowledge.grad_rules(ctx.admission_year) if ctx.admission_year else []
    lists = area_lists(rules)
    by_area = {r.area: r for r in rules if r.kind == "credit"}
    meta = next((r.detail for r in rules if r.kind == "meta"), {})
    names = {c["code"]: c["name"] for c in meta.get("courses") or []}
    claimed_rule = by_area.get(claimed_area)
    claimed_name = str(claimed_rule.detail.get("name", claimed_area)) if claimed_rule else claimed_area

    def cite(rule: GradRule | None) -> list[Citation]:
        return (
            [Citation(rule_id=rule.rule_id, article=rule.article, source_url=rule.source_url)] if rule else []
        )

    # 1. 주장한 영역 목록에 있으면 match
    if course_code in lists.get(claimed_area, []):
        return ClaimCheck(
            verdict="match",
            course_code=course_code,
            claimed_area=claimed_area,
            actual_area=claimed_area,
            citations=cite(claimed_rule),
            rule_conflict=False,
        )
    actual = next((a for a, codes in lists.items() if course_code in codes), None)
    # 2·3. 다른 영역 목록에 있거나 어느 목록에도 없으면 원문 대조
    support = await original_supports(
        knowledge, llm, ctx, course_code, names.get(course_code, ""), claimed_name
    )
    if support is not None and claimed_rule is not None:
        return ClaimCheck(
            verdict="match",
            course_code=course_code,
            claimed_area=claimed_area,
            actual_area=actual,
            citations=[support],
            rule_conflict=True,
        )
    if actual is not None:
        return ClaimCheck(
            verdict="mismatch",
            course_code=course_code,
            claimed_area=claimed_area,
            actual_area=actual,
            citations=cite(by_area.get(actual)),
            rule_conflict=False,
        )
    return ClaimCheck(
        verdict="unverifiable",
        course_code=course_code,
        claimed_area=claimed_area,
        actual_area=None,
        citations=cite(claimed_rule),
        rule_conflict=False,
    )
