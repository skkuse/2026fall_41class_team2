"""졸업요건 Agent 시나리오 (README 9.5, 9.9, 14.1). # 졸업요건 진단·정정, M-07~M-11, M-17"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from skkey.agent.fake import SCENARIOS, FakeAgent
from skkey.agent.graduation.claim import check_claim
from skkey.contracts.agent import BudgetHandle, ChatTurn, EventRef, StudentContext
from skkey.contracts.domain import ClaimCheck, Transcript, TranscriptRecord
from skkey.llm.base import LLMUnavailable, Prompt
from skkey.llm.fake import FakeLLM
from skkey.llm.privacy import scrub
from skkey.llm.schemas import ClaimOut
from skkey.metrics.grad_eval_agent import NOW, YamlKnowledge, make_agent
from skkey.pipeline.jobs.load_rules import build_rules

CLAIMS = json.loads(
    (Path(__file__).resolve().parents[3] / "evaluation" / "claims" / "claims_2024.json").read_text()
)
TR = Transcript(
    records=[
        TranscriptRecord(course_code="SWE2015", credit=3, area="major_core"),
        TranscriptRecord(course_code="SWE3004", credit=3, area="major_adv"),
        TranscriptRecord(credit=9, area="lib_science"),
    ]
)


def ctx(year: int | None = 2024, **kw: Any) -> StudentContext:
    return StudentContext(
        anon_id="t", admission_year=year, now=NOW, llm_budget=BudgetHandle.unlimited(), **kw
    )


async def run(
    agent: Any, message: str, tr: Transcript = TR, history: list[ChatTurn] | None = None, **kw: Any
) -> list[Any]:
    return [e async for e in agent.graduation_chat(ctx(**kw), tr, history or [], message)]


def names(evs: list[Any]) -> list[str]:
    return [e.event for e in evs]


async def test_asks_transcript_first() -> None:
    evs = await run(make_agent(), "졸업까지 뭐가 남았어?", tr=Transcript())
    assert "question" in names(evs) and "result" not in names(evs)
    q = next(e for e in evs if e.event == "question")
    assert q.data.missing == ["transcript"]
    assert evs[-1].event == "final"


async def test_asks_target_for_roadmap_with_options() -> None:
    evs = await run(make_agent(), "로드맵 짜 줘")
    q = next(e for e in evs if e.event == "question")
    assert q.data.missing == ["target_semester"] and len(q.data.options) >= 3
    assert "result" not in names(evs)


async def test_target_in_message_proposes_memory_and_plans() -> None:
    evs = await run(make_agent(), "2030년 2학기에 졸업하려면 학기별로 뭘 들어? 한 학기 18학점")
    res = next(e for e in evs if e.event == "result")
    assert res.data.roadmap is not None and res.data.diagnosis is not None
    mem = next(e for e in evs if e.event == "memory")
    keys = {p.key: p.value for p in mem.data.proposals}
    assert keys["target_semester"] == "2030-2" and keys["credits_per_semester"] == 18


async def test_event_order_and_code_text() -> None:
    evs = await run(make_agent(), "졸업까지 뭐가 남았어?")
    n = names(evs)
    assert n[0] == "status"
    assert n.index("result") < n.index("token")  # 결과가 설명 글보다 먼저
    assert "citation" in n and "needs_check" in n
    final = evs[-1]
    assert final.data.text_source == "code_text" and "2024학번 기준" in final.data.text
    res = next(e for e in evs if e.event == "result").data.diagnosis
    core = next(a for a in res.areas if a.area == "major_core")
    assert f"전공코어 {int(core.remaining)}학점" in final.data.text  # 답의 학점 숫자 = 규칙 엔진 결과


class ScriptedLLM(FakeLLM):
    def __init__(self, text: str | None = None, fail: bool = False) -> None:
        super().__init__()
        self.text, self.fail = text, fail

    async def stream_text(self, purpose: Any, prompt: Prompt, budget: Any = None) -> AsyncIterator[str]:  # type: ignore[override]
        if self.fail or self.text is None:
            raise LLMUnavailable("down")
        for i in range(0, len(self.text), 5):
            yield self.text[i : i + 5]


async def test_llm_number_mismatch_replaced_by_code_text() -> None:
    evs = await run(make_agent(ScriptedLLM("전공코어 99학점이 남았어요.")), "졸업까지 뭐가 남았어?")
    n = names(evs)
    first_tok = n.index("token")
    assert "status" in n[first_tok:]  # 화면이 덮어쓰도록 status(writing) 뒤 code_text를 다시 보낸다
    assert evs[-1].data.text_source == "code_text" and "99" not in evs[-1].data.text


async def test_slow_llm_explanation_falls_back_to_code_text(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    from skkey.agent.graduation import graph as graph_mod

    class SlowLLM(ScriptedLLM):
        async def stream_text(self, purpose: Any, prompt: Prompt, budget: Any = None) -> AsyncIterator[str]:  # type: ignore[override]
            yield "남은 학점은 "
            await asyncio.sleep(5)  # 마감 시간을 넘긴다
            yield "15학점입니다."

    monkeypatch.setattr(graph_mod, "EXPLAIN_DEADLINE_S", 0.5)
    evs = await run(make_agent(SlowLLM("")), "졸업까지 뭐가 남았어?")
    n = names(evs)
    assert "status" in n[n.index("token") :]  # 화면이 보낸 글을 지우고 code_text로 다시 쓰게 한다
    assert evs[-1].data.text_source == "code_text"


async def test_small_talk_gets_guide_without_calling_llm() -> None:
    class NoExplainLLM(ScriptedLLM):
        async def stream_text(self, purpose: Any, prompt: Prompt, budget: Any = None) -> AsyncIterator[str]:  # type: ignore[override]
            raise AssertionError("설명할 결과가 없으면 LLM을 부르지 않는다")
            yield ""

    for msg in ("what's up", "who are you?", "안녕하세요"):
        evs = await run(make_agent(NoExplainLLM("")), msg)
        assert evs[-1].data.text_source == "code_text"
        assert "졸업까지 뭐가 남았어?" in evs[-1].data.text, (
            msg
        )  # 안내 글 또는 자료 없음 안내 (둘 다 물어볼 예시를 준다)


async def test_llm_text_leaking_internal_terms_replaced_by_code_text() -> None:
    evs = await run(
        make_agent(ScriptedLLM("결과 JSON과 citations 목록에 따라 설명합니다.")), "졸업까지 뭐가 남았어?"
    )
    assert evs[-1].data.text_source == "code_text" and "JSON" not in evs[-1].data.text


async def test_memory_skips_facts_about_the_conversation() -> None:
    from skkey.llm.schemas import UnderstandOut

    class FactsLLM(ScriptedLLM):
        async def generate_json(self, purpose, prompt, schema, budget=None):  # type: ignore[no-untyped-def]
            if purpose == "chat_understand":
                return UnderstandOut(
                    intent="other",
                    target_semester=None,
                    credits_per_semester=None,
                    course_code=None,
                    course_name=None,
                    claimed_area=None,
                    honors=None,
                    facts=[
                        "사용자가 영어로 인사함",
                        "사용자가 정체를 물음",
                        "시스템에 이수 내역 없음",
                        "AI 연구실에 가 보고 싶어 함",
                        "임베디드 시스템에 관심이 있음",
                    ],
                )
            return await super().generate_json(purpose, prompt, schema, budget)

    evs = await run(make_agent(FactsLLM("")), "AI 연구실이랑 임베디드 시스템에 관심 있어")
    saved = [p.content for ev in evs if ev.event == "memory" for p in ev.data.proposals]
    assert saved == ["AI 연구실에 가 보고 싶어 함", "임베디드 시스템에 관심이 있음"]
    assert "기억해 둘게요" in evs[-1].data.text  # 관심을 말하면 안내 글 대신 기억했다고 답한다


async def test_other_question_with_relevant_documents_is_answered() -> None:
    chunk = {
        "doc_type": "notice",
        "text": "2026학년도 2학기 장학금 신청 기간: 9/1~9/12",
        "source_url": "u",
        "score": 0.5,
    }
    evs = await run(
        make_agent(ScriptedLLM("장학금 신청은 9/12까지예요."), chunks=[chunk]), "장학금 신청 언제까지야?"
    )
    assert evs[-1].data.text_source == "llm" and "9/12" in evs[-1].data.text


async def test_document_answer_keeps_notice_title_brackets() -> None:
    chunk = {
        "doc_type": "notice",
        "text": "[한국장학재단] 국가장학금 신청 11/24~1/7",
        "source_url": "u",
        "score": 0.6,
    }
    llm = ScriptedLLM("[한국장학재단] 공지에 따르면 국가장학금 신청은 11/24~1/7이에요.")
    evs = await run(make_agent(llm, chunks=[chunk]), "장학금 신청 언제까지야?")
    assert evs[-1].data.text_source == "llm" and "1/7" in evs[-1].data.text


async def test_document_answer_not_found_gets_shortcut_hint() -> None:
    chunk = {"doc_type": "notice", "text": "셔틀버스 운행 안내", "source_url": "u", "score": 0.6}
    evs = await run(
        make_agent(ScriptedLLM("학교 자료에서 찾지 못했어요."), chunks=[chunk]), "기숙사 신청 언제야?"
    )
    assert evs[-1].data.text_source == "code_text" and "바로가기" in evs[-1].data.text


async def test_low_relevance_documents_are_not_used() -> None:
    class NoExplainLLM(ScriptedLLM):
        async def stream_text(self, purpose: Any, prompt: Prompt, budget: Any = None) -> AsyncIterator[str]:  # type: ignore[override]
            raise AssertionError("관련도가 낮은 조각만 있으면 LLM을 부르지 않는다")
            yield ""

    weak = {"doc_type": "notice", "text": "셔틀버스 운행 안내", "source_url": "u", "score": 0.30}
    evs = await run(make_agent(NoExplainLLM(""), chunks=[weak]), "기숙사 신청 언제야?")
    assert "학교 자료에서 찾지 못했어요" in evs[-1].data.text


def test_rules_named_in_question() -> None:
    from skkey.agent.graduation.graph import rules_named_in

    rules = build_rules(2024)
    ids = lambda m: [r.area for r in rules_named_in(m, rules)]  # noqa: E731
    assert ids("3품인증이 뭐야?") == ["three_virtues"]
    assert ids("3품 인증이 뭐야?") == ["three_virtues"]
    assert ids("3품은 뭘 해야 돼?") == ["three_virtues"]
    assert ids("1만라인프로젝트 조건이 뭐야?") == ["ten_thousand_lines"]
    assert ids("장학금 신청 언제까지야?") == []


async def test_named_rule_answered_from_grad_rules_when_llm_fails() -> None:
    # 관계없는 공지가 관련도 기준을 넘어도, 질문에 나온 규정 문장으로 답한다
    other = {
        "doc_type": "notice",
        "text": "생성형AI 위험성 찾기 이벤트 개최",
        "source_url": "u",
        "score": 0.4,
    }
    evs = await run(make_agent(ScriptedLLM(fail=True), chunks=[other]), "3품인증이 뭐야?")
    text = evs[-1].data.text
    assert evs[-1].data.text_source == "code_text"
    assert "인성(필수)" in text and "p.122" in text and "생성형AI" not in text
    cit = next(e for e in evs if e.event == "citation")
    assert [c.rule_id for c in cit.data.items] == ["y2024.evaluation.three_virtues"]


async def test_named_rule_llm_answer_kept() -> None:
    llm = ScriptedLLM("3품인증은 인성품(필수)과 글로벌·창의·AI·인턴십 중 2개를 받아야 해요.")
    evs = await run(make_agent(llm), "3품 인증이 뭐야?")
    assert evs[-1].data.text_source == "llm" and "인성품" in evs[-1].data.text


async def test_named_rule_not_found_reply_uses_rule_text() -> None:
    evs = await run(make_agent(ScriptedLLM("학교 자료에서 찾지 못했어요.")), "3품인증이 뭐야?")
    assert evs[-1].data.text_source == "code_text" and "인성(필수)" in evs[-1].data.text


async def test_named_rule_lists_designated_courses() -> None:
    evs = await run(make_agent(ScriptedLLM(fail=True)), "1만라인프로젝트 조건이 뭐야?")
    assert "SWE3003" in evs[-1].data.text and "2과목 이상" in evs[-1].data.text


async def test_llm_mentioning_chunks_replaced_by_code_text() -> None:
    llm = ScriptedLLM("3품인증은 인성(필수)과 2개 품이 필요해요. 이 조각에는 기한이 없어요.")
    evs = await run(make_agent(llm), "3품인증이 뭐야?")
    assert evs[-1].data.text_source == "code_text" and "조각" not in evs[-1].data.text


async def test_llm_integer_matches_decimal_in_result() -> None:
    # 결과 JSON에는 49.0으로, LLM 글에는 49로 적힌 같은 숫자는 통과해야 한다
    from skkey.agent.graduation.graph import nums

    assert nums('{"remaining": 49.0, "gpa": 2.50}') == {"49", "2.50"}
    evs = await run(make_agent(ScriptedLLM("x")), "졸업까지 뭐가 남았어?")
    res = next(e for e in evs if e.event == "result").data.diagnosis
    total = next(a for a in res.areas if a.group == "total")
    text = f"졸업까지 총 {total.remaining:g}학점이 남았어요."
    evs = await run(make_agent(ScriptedLLM(text)), "졸업까지 뭐가 남았어?")
    assert evs[-1].data.text_source == "llm" and evs[-1].data.text == text


async def test_small_talk_with_unrelated_notice_gets_guide() -> None:
    from skkey.llm.schemas import UnderstandOut

    class SmallTalkLLM(ScriptedLLM):
        async def generate_json(self, purpose, prompt, schema, budget=None):  # type: ignore[no-untyped-def]
            if purpose == "chat_understand":
                return UnderstandOut(
                    intent="other",
                    target_semester=None,
                    credits_per_semester=None,
                    course_code=None,
                    course_name=None,
                    claimed_area=None,
                    honors=None,
                    facts=[],
                )
            return await super().generate_json(purpose, prompt, schema, budget)

    notice = {"doc_type": "notice", "text": "2026 동계 계절학기 안내", "source_url": "u", "score": 0.4}
    evs = await run(make_agent(SmallTalkLLM("학교 자료에서 찾지 못했어요."), chunks=[notice]), "안녕")
    assert evs[-1].data.text.startswith("안녕하세요! 저는 SKKEY 졸업요건 도우미")


async def test_trailing_not_found_sentence_removed() -> None:
    llm = ScriptedLLM("3품인증은 인성(필수)과 2개 품이 필요해요. 학교 자료에서 찾지 못했어요.")
    evs = await run(make_agent(llm), "3품인증이 뭐야?")
    assert evs[-1].data.text_source == "llm"
    assert evs[-1].data.text == "3품인증은 인성(필수)과 2개 품이 필요해요."
    toks = [e for e in evs if e.event == "token"]
    shown = "".join(t.data.text for t in toks[-3:])
    assert "찾지 못했" not in shown  # 화면에 다시 보낸 글에도 없다


async def test_llm_saying_result_is_empty_replaced_by_code_text() -> None:
    evs = await run(
        make_agent(ScriptedLLM("결과가 비어 있어 제공할 정보가 없습니다.")), "졸업까지 뭐가 남았어?"
    )
    assert evs[-1].data.text_source == "code_text" and "결과가 비어" not in evs[-1].data.text


async def test_info_question_saves_no_memory() -> None:
    from skkey.llm.schemas import UnderstandOut

    class QuestionFactsLLM(ScriptedLLM):
        async def generate_json(self, purpose, prompt, schema, budget=None):  # type: ignore[no-untyped-def]
            if purpose == "chat_understand":
                return UnderstandOut(
                    intent="question",
                    target_semester=None,
                    credits_per_semester=None,
                    course_code=None,
                    course_name=None,
                    claimed_area=None,
                    honors=None,
                    facts=["프로젝트 참여 방식: 산학협력프로젝트 지원 및 학과 배정"],
                )
            return await super().generate_json(purpose, prompt, schema, budget)

    evs = await run(make_agent(QuestionFactsLLM("")), "1만라인프로젝트 조건이 뭐야?")
    assert not [ev for ev in evs if ev.event == "memory"]


def test_useful_facts_only_from_this_message() -> None:
    from skkey.agent.graduation.graph import useful_facts

    slots = {"facts": ["AI 연구실에 가 보고 싶음", "SKKEY의 구성요소로서 학생을 돕는 역할"]}
    # 이전 대화에서 다시 뽑힌 사실(이번 메시지와 겹치는 낱말 없음)은 다시 저장하지 않는다
    assert useful_facts(slots, "졸업까지 뭐가 남았어?") == []
    assert useful_facts(slots, "who are you?") == []
    assert useful_facts({"facts": ["대학원 진학을 희망함"]}, "대학원 가고 싶어") == ["대학원 진학을 희망함"]
    # 질문 내용 자체("~이 궁금함")는 학생의 관심·계획이 아니다
    assert useful_facts({"facts": ["3품인증이 무엇인지 궁금함"]}, "3품인증이 뭐임?") == []


async def test_llm_text_with_valid_numbers_is_kept() -> None:
    agent = make_agent(ScriptedLLM("남은 학점은 2024학번 기준 전공코어 15학점입니다."))
    evs = await run(agent, "졸업까지 뭐가 남았어?")
    assert evs[-1].data.text_source == "llm"


async def test_llm_down_or_429_uses_code_text() -> None:
    evs = await run(make_agent(ScriptedLLM(fail=True)), "졸업까지 뭐가 남았어?")
    assert evs[-1].data.text_source == "code_text" and "result" in names(evs)


async def test_unsupported_year() -> None:
    evs = await run(make_agent(), "졸업까지 뭐가 남았어?", year=2015)
    assert "아직 지원하지 않는 학번" in evs[-1].data.text


async def test_supported_year_without_loaded_rules() -> None:
    class EmptyKnowledge(YamlKnowledge):
        async def grad_rules(self, year: int) -> list[Any]:
            return []

    agent = make_agent()
    agent.knowledge = EmptyKnowledge()
    evs = await run(agent, "졸업까지 뭐가 남았어?", year=2022)
    text = evs[-1].data.text
    assert "졸업 규정 데이터가 아직 준비되지 않았어요" in text and "지원하지 않는 학번" not in text


async def test_question_without_sources() -> None:
    evs = await run(make_agent(), "휴학은 어떻게 신청해?")
    assert "찾지 못했어요" in evs[-1].data.text


async def test_old_year_roadmap_unavailable() -> None:
    tr = Transcript(records=[TranscriptRecord(credit=27, area="major_key")])
    evs = await run(make_agent(), "2029년 1학기에 졸업하려면?", tr=tr, year=2019)
    res = next(e for e in evs if e.event == "result")
    assert res.data.infeasible is not None and res.data.infeasible.conditions == ["no_curriculum_data"]
    assert "과목 자료가 없어 로드맵을 만들 수 없어요" in evs[-1].data.text


@pytest.mark.parametrize(
    "case", CLAIMS["cases"], ids=[f"{c['course_code']}-{c['claimed_area']}" for c in CLAIMS["cases"]]
)
async def test_claim_cases(case: dict[str, Any]) -> None:
    """학생 정정 사례 20개 판정 모두 정확."""
    res = await check_claim(
        YamlKnowledge(), FakeLLM(), ctx(), case["course_code"], case["claimed_area"], build_rules(2024)
    )
    assert res.verdict == case["verdict"] and res.rule_conflict == case["rule_conflict"]


class SupportLLM(FakeLLM):
    async def generate_json(self, purpose, prompt, schema, budget=None):  # type: ignore[no-untyped-def]
        if purpose == "claim_check":
            return ClaimOut(supports=True, quote="SWE3004 운영체제는 전공코어 과목으로 인정한다")
        return await super().generate_json(purpose, prompt, schema, budget)


async def test_rule_conflict_on_wrong_rule_data() -> None:
    """일부러 틀린 규칙 데이터(SWE3004를 심화로 옮김)에서 원문이 학생 말을 지지하면 match + rule_conflict."""
    rules = build_rules(2024)
    for r in rules:
        if r.kind == "credit" and r.area == "major_core":
            r.detail["courses"] = [c for c in r.detail["courses"] if c != "SWE3004"]
        if r.kind == "credit" and r.area == "major_adv":
            r.detail["courses"] = r.detail["courses"] + ["SWE3004"]
    chunk = {
        "chunk_id": 1,
        "doc_type": "grad_rule",
        "source_url": "https://cse.skku.edu/cse/dept_require.do",
        "text": "교육과정 안내: SWE3004 운영체제는 전공코어 과목으로 인정한다. 이수 학년 3-1.",
    }
    res = await check_claim(YamlKnowledge([chunk]), SupportLLM(), ctx(), "SWE3004", "major_core", rules)
    assert res.verdict == "match" and res.rule_conflict
    assert res.citations[0].article in chunk["text"]

    # 원문에 없는 인용은 믿지 않는다
    class LiarLLM(FakeLLM):
        async def generate_json(self, purpose, prompt, schema, budget=None):  # type: ignore[no-untyped-def]
            return ClaimOut(supports=True, quote="지어낸 문장") if purpose == "claim_check" else None

    res2 = await check_claim(YamlKnowledge([chunk]), LiarLLM(), ctx(), "SWE3004", "major_core", rules)
    assert res2.verdict == "mismatch" and not res2.rule_conflict


async def test_claim_via_chat_rediagnoses() -> None:
    evs = await run(make_agent(), "SWE3004는 전공코어로 들었어")
    res = next(e for e in evs if e.event == "result")
    assert res.data.claim.verdict == "match"
    core = next(a for a in res.data.diagnosis.areas if a.area == "major_core")
    assert core.earned == 6  # 고친 이수 내역으로 다시 진단


@pytest.mark.parametrize("agent_kind", ["fake", "inprocess"])
async def test_same_interface(agent_kind: str) -> None:
    """FakeAgent와 InProcessAgent가 같은 인터페이스 시험을 통과한다."""
    agent = FakeAgent() if agent_kind == "fake" else make_agent()
    c = ctx()
    picks = await agent.recommend(
        c, [EventRef(event_id=i, kind="event", title=f"e{i}", similarity=i / 10) for i in range(9)], False
    )
    assert 0 < len(picks) <= 6 and all(p.method in ("llm", "embedding") for p in picks)
    s = await agent.interpret_settings(c, "동아리는 개발 동아리만")
    assert s.used_llm in (True, False)
    cl = await agent.check_claim(c, "SWE3004", "major_core")
    assert isinstance(cl, ClaimCheck)
    evs = [e async for e in agent.graduation_chat(c, TR, [], "졸업까지 뭐가 남았어?")]
    assert evs[0].event == "status" and evs[-1].event == "final"
    assert {"result", "citation"} <= set(names(evs))


@pytest.mark.parametrize("scenario", SCENARIOS)
async def test_fake_scenarios_shape(scenario: str) -> None:
    if scenario == "timeout":
        pytest.skip("시간 초과 시나리오는 API 시험에서 확인")
    evs = [e async for e in FakeAgent(scenario).graduation_chat(ctx(), TR, [], "x")]
    assert evs[0].event == "status"
    assert evs[-1].event in ("final", "error")


def test_privacy_context_and_prompt() -> None:
    """StudentContext·프롬프트에 이름·이메일·학번 0건."""
    c = ctx()
    dumped = c.model_dump_json()
    assert "@" not in dumped and "2024312345" not in dumped
    assert set(StudentContext.model_fields) >= {"anon_id", "admission_year"}
    assert not {"email", "name", "student_no"} & set(StudentContext.model_fields)
    text = scrub("제 학번은 2024312345, 메일 a.b@g.skku.edu, 전화 010-1234-5678, 주민 990101-1234567")
    assert "2024312345" not in text and "@" not in text and "010-1234" not in text and "1234567" not in text
    p = Prompt("chat", {"message": "학번 2024312345인데 남은 학점?", "result_json": {}}).render()
    assert "2024312345" not in p and "[가림]" in p
