"""캠퍼스 라이프 Agent: recommend, interpret_settings (README 9.6)."""

from __future__ import annotations

import logging
from typing import Any

from skkey.contracts.agent import CardPick, EventRef, SettingsResult, StudentContext
from skkey.contracts.interests import EVENT_KINDS, INTERESTS
from skkey.llm.base import LLM, LLMUnavailable, Prompt
from skkey.llm.schemas import RerankOut, SettingsOut

log = logging.getLogger("skkey.agent.campus")
MAX = 6


def _fallback(candidates: list[EventRef]) -> list[CardPick]:
    ordered = sorted(candidates, key=lambda c: (-c.similarity, c.event_id))
    return [CardPick(event_id=c.event_id, method="embedding") for c in ordered[:MAX]]


def memory_summary(ctx: StudentContext) -> dict[str, Any]:
    return {
        "interests": ctx.interests,
        "rec_pref": ctx.rec_pref,
        "reaction_summary": ctx.reaction_summary,
        "facts": ctx.facts[:10],
    }


async def recommend(
    llm: LLM, ctx: StudentContext, candidates: list[EventRef], use_llm: bool
) -> list[CardPick]:
    fallback = _fallback(candidates)
    if not use_llm or not candidates:
        return fallback
    cands = [
        {
            "id": c.event_id,
            "kind": c.kind,
            "title": c.title,
            "summary": c.summary[:120],
            "starts_at": c.starts_at,
            "topics": c.topics,
        }
        for c in candidates
    ]
    prompt = Prompt(
        "rerank", {"memory_json": memory_summary(ctx), "candidates_json": cands, "candidates": cands}
    )
    try:
        out = await llm.generate_json("rerank", prompt, RerankOut, budget=ctx.budget())
    except LLMUnavailable:
        return fallback
    ids = {c.event_id for c in candidates}
    if (
        out is None
        or not out.event_ids
        or len(out.event_ids) > MAX
        or any(i not in ids for i in out.event_ids)
    ):
        return fallback
    seen: list[int] = []
    for i in out.event_ids:
        if i not in seen:
            seen.append(i)
    return [CardPick(event_id=i, method="llm") for i in seen]


async def interpret_settings(llm: LLM, ctx: StudentContext, text: str) -> SettingsResult:
    prompt = Prompt("settings", {"interests": INTERESTS, "kinds": EVENT_KINDS, "text": text})
    try:
        out = await llm.generate_json("settings", prompt, SettingsOut, budget=ctx.budget())
    except LLMUnavailable:
        out = None
    if out is None:
        return SettingsResult(rec_pref=None, facts=[], used_llm=False)
    only: dict[str, list[str]] = {}
    for r in out.only:
        only.setdefault(r.kind, []).extend(t for t in r.topics if t)
    pref = {
        "include_topics": out.include_topics[:10],
        "exclude_topics": out.exclude_topics[:10],
        "exclude_kinds": list(dict.fromkeys(out.exclude_kinds)),
        "only": only,
    }
    return SettingsResult(rec_pref=pref, facts=[f[:200] for f in out.facts[:5]], used_llm=True)
