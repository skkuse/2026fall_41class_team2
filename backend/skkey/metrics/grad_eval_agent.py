"""M-08 근거 조항 정확도, M-10 로드맵 제약 위반, M-11 추천 과목 적합률 — 실제 Agent 그래프(FakeLLM)로 사례를 돌린다."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

from skkey.contracts.agent import BudgetHandle, StudentContext
from skkey.contracts.domain import Diagnosis, GradRule, Offering, Roadmap

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 11, 12, 10, 0, tzinfo=KST)


class YamlKnowledge:
    """DB 없이 YAML 규칙을 돌려주는 KnowledgeReader 대역(평가·시험용)."""

    def __init__(self, chunks: list[dict[str, Any]] | None = None) -> None:
        self.chunks = chunks or []

    async def grad_rules(self, year: int) -> list[GradRule]:
        from skkey.pipeline.jobs.load_rules import build_rules

        return build_rules(year)

    async def offerings(self, semester: str) -> list[Offering]:
        return []

    async def search(self, vector: list[float], doc_types: list[str], k: int = 5) -> list[dict[str, Any]]:
        return [c for c in self.chunks if c["doc_type"] in doc_types][:k]

    async def search_text(self, terms: list[str], doc_types: list[str], k: int = 5) -> list[dict[str, Any]]:
        return [
            c for c in self.chunks if c["doc_type"] in doc_types and any(t and t in c["text"] for t in terms)
        ][:k]


def make_agent(llm: Any = None, chunks: list[dict[str, Any]] | None = None) -> Any:
    from skkey.agent.facade import InProcessAgent
    from skkey.llm.fake import FakeLLM
    from skkey.rules.engine import DefaultRuleEngine

    return InProcessAgent(knowledge=YamlKnowledge(chunks), llm=llm or FakeLLM(), rules=DefaultRuleEngine())


async def chat(
    agent: Any, case: dict[str, Any], message: str, target: str | None = None, credits: int | None = None
) -> list[Any]:
    from skkey.metrics.grad_eval import transcript_of

    ctx = StudentContext(
        anon_id="eval",
        admission_year=case["admission_year"],
        target_semester=target,
        credits_per_semester=credits,
        now=NOW,
        llm_budget=BudgetHandle.unlimited(),
    )
    return [ev async for ev in agent.graduation_chat(ctx, transcript_of(case), [], message)]


def suitable(rm: Roadmap, d: Diagnosis, rules: list[GradRule]) -> tuple[int, int, list[str]]:
    remaining = {a.area: a.remaining for a in d.areas}
    pick_members = {
        m for r in rules if r.kind == "credit" and r.detail.get("pick") for m in r.detail["pick"]["areas"]
    }
    pick_open = any(a.group == "liberal_pick" and (a.remaining > 0 or not a.condition_met) for a in d.areas)
    total_open = any(a.group == "total" and a.remaining > 0 for a in d.areas)
    lib_total_open = any(a.group == "liberal_total" and a.remaining > 0 for a in d.areas)
    major_total_open = any(a.group == "major_total" and a.remaining > 0 for a in d.areas)
    ok = n = 0
    bad = []
    for s in rm.semesters:
        for c in s.courses:
            n += 1
            fits = (
                c.reason in ("required", "prereq", "evaluation")
                or remaining.get(c.area, 0) > 0
                or (c.area in pick_members and pick_open)
                or (c.area == "free" and (total_open or lib_total_open))
                or (c.area.startswith("major") and major_total_open)
            )
            ok += fits
            if not fits:
                bad.append(f"{s.semester} {c.code or c.slot} ({c.area})")
    return ok, n, bad


def citation_and_roadmap(cases: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return asyncio.run(run_cases(cases))


async def run_cases(cases: list[dict[str, Any]], llm: Any = None) -> dict[str, dict[str, Any]]:
    """llm을 주면 그 모델로 Agent를 돌린다(실제 모델로 잴 때). 없으면 FakeLLM."""
    from skkey.pipeline.jobs.load_rules import build_rules
    from skkey.rules.verify import verify

    agent = make_agent(llm)
    cited = valid = 0
    viol = 0
    fit = total = 0
    bad_cites: list[str] = []
    bad_fit: list[str] = []
    roadmaps = 0
    for c in cases:
        rules = build_rules(c["admission_year"])
        articles = {r.article for r in rules}
        evs = await chat(agent, c, "졸업까지 뭐가 남았어?")
        rm_case = c.get("roadmap")
        if rm_case:
            evs += await chat(
                agent,
                c,
                f"{rm_case['target']}에 졸업하려면 학기별로 뭘 들어야 해? 한 학기 {rm_case['credits']}학점",
                target=rm_case["target"],
                credits=rm_case["credits"],
            )
        diag = None
        for ev in evs:
            if ev.event == "citation":
                for it in ev.data.items:
                    cited += 1
                    if it.article in articles:
                        valid += 1
                    else:
                        bad_cites.append(f"{c['id']} {it.rule_id}")
            if ev.event == "result" and ev.data.diagnosis is not None:
                diag = ev.data.diagnosis
            if ev.event == "result" and ev.data.roadmap is not None:
                roadmaps += 1
                from skkey.metrics.grad_eval import transcript_of

                viol += len(verify(ev.data.roadmap, transcript_of(c), rules))
                assert diag is not None
                o, n, b = suitable(ev.data.roadmap, diag, rules)
                fit += o
                total += n
                bad_fit += [f"{c['id']} {x}" for x in b]
    return {
        "M-08": {"value": round(100 * valid / max(cited, 1), 2), "sample": cited, "failures": bad_cites},
        "M-10": {"value": float(viol), "sample": roadmaps, "failures": []},
        "M-11": {"value": round(100 * fit / max(total, 1), 2), "sample": total, "failures": bad_fit},
    }
