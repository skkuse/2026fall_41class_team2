"""추천 카드 생성과 반응 (README 3.5, 9.6). API 백그라운드 큐와 정기 작업 `cards`가 함께 쓴다."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any

from skkey.api.services.memory import build_context
from skkey.contracts.agent import AgentFacade, BudgetHandle, EventRef
from skkey.contracts.api import CardOut
from skkey.db.repos import knowledge as kn
from skkey.db.repos import recs as rec_repo
from skkey.db.repos import users as user_repo
from skkey.metrics.events import record_event
from skkey.rules.semester import to_kst

log = logging.getLogger("skkey.cards")
MAX_CARDS = 6
TOP_K = 20
ALWAYS_OPEN_DAYS = 30


def _mean(vs: list[list[float]]) -> list[float] | None:
    vs = [v for v in vs if v]
    if not vs:
        return None
    n = len(vs[0])
    return [sum(v[i] for v in vs) / len(vs) for i in range(n)]


def _norm(v: list[float]) -> list[float]:
    s = sum(x * x for x in v) ** 0.5
    return [x / s for x in v] if s > 0 else v


def profile_vector(
    interest: list[list[float]], saved: list[list[float]], dismissed: list[list[float]]
) -> list[float] | None:
    """정규화(관심 분야 평균 + 0.5 × 저장 평균 − 0.3 × 관심 없음 평균) [구현 결정]."""
    base = _mean(interest)
    s = _mean(saved)
    d = _mean(dismissed)
    parts = [x for x in (base, s, d) if x is not None]
    if not parts:
        return None
    n = len(parts[0])
    v = [0.0] * n
    if base:
        v = [a + b for a, b in zip(v, base, strict=True)]
    if s:
        v = [a + 0.5 * b for a, b in zip(v, s, strict=True)]
    if d:
        v = [a - 0.3 * b for a, b in zip(v, d, strict=True)]
    return _norm(v)


def _matches(topic: str, title: str, topics: list[str]) -> bool:
    t = topic.lower()
    return any(t == x.lower() or t in x.lower() for x in topics) or t in title.lower()


def passes_pref(kind: str, title: str, topics: list[str], pref: dict[str, Any] | None) -> bool:
    if not pref:
        return True
    if kind in (pref.get("exclude_kinds") or []):
        return False
    if any(_matches(t, title, topics) for t in pref.get("exclude_topics") or []):
        return False
    only = pref.get("only") or {}
    if kind in only and only[kind]:
        return any(_matches(t, title, topics) for t in only[kind])
    return True


def title_key(title: str) -> str:
    """같은 행사인지 비교할 제목: [머리말], 기호, 띄어쓰기, 대소문자를 뺀다."""
    t = re.sub(r"\[[^\]]*\]", "", title.lower())
    return re.sub(r"[^0-9a-z가-힣]", "", t)


def drop_same_title(refs: list[EventRef]) -> list[EventRef]:
    """같은 행사가 여러 공지(학과·학교 게시판 등)에 올라와 제목이 같은 카드가 두 장 나오지 않게,
    순위가 높은 것 하나만 남긴다."""
    seen: set[str] = set()
    out: list[EventRef] = []
    for r in refs:
        k = title_key(r.title) or f"#{r.event_id}"
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def is_past(ev: Any, now: datetime) -> bool:
    """M-04: 끝났거나 신청 마감이 지난 행사."""
    end = ev["ends_at"] or ev["starts_at"]
    if end is not None and end <= now:
        return True
    return ev["apply_deadline"] is not None and ev["apply_deadline"] <= now


async def generate_for_user(
    conn: Any,
    agent: AgentFacade,
    user_id: str,
    anon_id: str,
    now: datetime,
    use_llm: bool,
    budget: BudgetHandle | None = None,
) -> int:
    if await user_repo.get_user(conn, user_id) is None:  # 그 사이 탈퇴한 학생
        return 0
    rows = await user_repo.list_memory(conn, user_id)
    ctx = build_context(rows, anon_id, now, budget)
    cands = await kn.candidate_events(conn, user_id, now, now - timedelta(days=ALWAYS_OPEN_DAYS))
    saved_ids, dismissed_ids = await rec_repo.reacted_event_ids(conn, user_id)
    profile = profile_vector(
        await kn.interest_vectors(conn, ctx.interests),
        await kn.event_vectors(conn, saved_ids),
        await kn.event_vectors(conn, dismissed_ids),
    )
    include = [t for t in ((ctx.rec_pref or {}).get("include_topics") or [])]
    refs: list[EventRef] = []
    for c in cands:
        topics = list(c["topics"] or [])
        if not passes_pref(c["kind"], c["title"], topics, ctx.rec_pref):
            continue
        sim = 0.0
        emb = c["embedding"]
        if profile is not None and emb is not None:
            sim = sum(a * b for a, b in zip(profile, emb, strict=False))
        if any(_matches(t, c["title"], topics) for t in include):
            sim += 0.1
        refs.append(
            EventRef(
                event_id=c["event_id"],
                kind=c["kind"],
                title=c["title"],
                summary=c["summary"] or "",
                starts_at=c["starts_at"],
                ends_at=c["ends_at"],
                apply_deadline=c["apply_deadline"],
                topics=topics,
                similarity=round(sim, 6),
            )
        )
    refs.sort(key=lambda r: (-r.similarity, r.event_id))
    top = drop_same_title(refs)[:TOP_K]
    picks = await agent.recommend(ctx, top, use_llm) if top else []
    by_id = {c["event_id"]: c for c in cands}
    valid = [p for p in picks if p.event_id in by_id and not is_past(by_id[p.event_id], now)][:MAX_CARDS]
    blocked = len(picks) - len(
        [p for p in picks if p.event_id in by_id and not is_past(by_id[p.event_id], now)]
    )
    await rec_repo.replace_cards(conn, user_id, [(p.event_id, p.method) for p in valid], now)
    await user_repo.mark_cards_generated(conn, user_id, now)
    day = to_kst(now).date().isoformat()
    await record_event(conn, "card_shown", len(valid), period=day, subject=anon_id)
    await record_event(conn, "M-04-check", max(0, blocked), period=day, subject=None, target=0)
    return len(valid)


def to_card(r: Any, now: datetime) -> CardOut:
    always_open = r["starts_at"] is None and r["ends_at"] is None and r["apply_deadline"] is None
    return CardOut(
        rec_id=r["rec_id"],
        event_id=r["event_id"],
        kind=r["kind"],
        title=r["title"],
        starts_at=r["starts_at"],
        ends_at=r["ends_at"],
        apply_deadline=r["apply_deadline"],
        place=r["place"],
        source_url=r["source_url"],
        always_open=always_open,
        reaction=r["reaction"],
        ended=is_past(r, now) if not always_open else False,
    )


def summarize_reactions(
    summary: dict[str, Any] | None, topics: list[str], kind: str, reaction: str | None, previous: str | None
) -> dict[str, Any]:
    s = {
        "saved_topics": dict((summary or {}).get("saved_topics") or {}),
        "dismissed_topics": dict((summary or {}).get("dismissed_topics") or {}),
    }
    labels = topics or [{"event": "행사", "lecture": "특강", "club": "동아리"}.get(kind, kind)]

    def bump(bucket: str, delta: int) -> None:
        for t in labels:
            s[bucket][t] = max(0, int(s[bucket].get(t, 0)) + delta)
            if s[bucket][t] == 0:
                del s[bucket][t]

    if previous == "saved":
        bump("saved_topics", -1)
    if previous == "not_interested":
        bump("dismissed_topics", -1)
    if reaction == "saved":
        bump("saved_topics", 1)
    if reaction == "not_interested":
        bump("dismissed_topics", 1)
    return s


def reaction_summary_text(s: dict[str, Any]) -> str:
    def fmt(d: dict[str, int]) -> str:
        return ", ".join(f"{k} {v}" for k, v in sorted(d.items(), key=lambda x: -x[1])[:5]) or "없음"

    return f"저장한 주제: {fmt(s['saved_topics'])} / 관심 없음: {fmt(s['dismissed_topics'])}"
