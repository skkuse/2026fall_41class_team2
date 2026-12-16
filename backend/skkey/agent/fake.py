"""FakeAgent: 시험·부하·로컬 화면 개발용 (README 9.1). 시나리오를 고를 수 있다."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from skkey.contracts.agent import (
    AgentEvent,
    CardPick,
    ChatTurn,
    CitationData,
    CitationEvent,
    ErrorData,
    ErrorEvent,
    EventRef,
    FinalData,
    FinalEvent,
    InfeasibleData,
    MemoryData,
    MemoryEvent,
    NeedsCheckData,
    NeedsCheckEvent,
    NeedsCheckItem,
    QuestionData,
    QuestionEvent,
    ResultData,
    ResultEvent,
    SettingsResult,
    StatusData,
    StatusEvent,
    StudentContext,
    TokenData,
    TokenEvent,
)
from skkey.contracts.domain import (
    AreaStatus,
    Citation,
    ClaimCheck,
    Diagnosis,
    EvaluationStatus,
    MemoryUpdate,
    RequiredCourseStatus,
    Transcript,
)

SCENARIOS = (
    "normal",
    "missing_target",
    "infeasible",
    "claim_match_conflict",
    "claim_mismatch",
    "llm_down",
    "timeout",
    "error_midstream",
    "memory_proposal",
)

_CIT = Citation(
    rule_id="y2024.credit.major_core",
    article="2026 학사제도 안내 p.38 「2024~2026학번 학과별 전공학점 이수기준표」 소프트웨어학과 전공코어 21",
    source_url="https://www.skku.edu/skku/edu/bachelor/ca_de_schedule01.do",
)


def fake_diagnosis(year: int = 2024) -> Diagnosis:
    return Diagnosis(
        admission_year=year,
        areas=[
            AreaStatus(
                area="major_core",
                name="전공코어",
                group="major",
                required=21,
                earned=12,
                remaining=9,
                rule_id=f"y{year}.credit.major_core",
            ),
            AreaStatus(
                area="lib_global",
                name="글로벌",
                group="liberal",
                required=4,
                earned=1,
                remaining=3,
                rule_id=f"y{year}.credit.lib_global",
            ),
        ],
        required_courses=[
            RequiredCourseStatus(
                code="SWE3005", name="컴퓨터구조개론", status="missing", rule_id=f"y{year}.course.SWE3005"
            )
        ],
        evaluations=[
            EvaluationStatus(
                id="ten_thousand_lines",
                name="1만라인프로젝트",
                applies=True,
                status="needs_check",
                department_check=False,
                rule_id=f"y{year}.evaluation.ten_thousand_lines",
                detail="지정 과목 2과목 이상 B 이상(성적 확인 필요)",
            )
        ],
        total_required=130,
        total_earned=70,
        graduation_ready=False,
    )


CODE_TEXT = (
    "2024학번 기준으로 졸업까지 영역별 남은 학점은 전공코어 9학점, 글로벌 3학점입니다. "
    "필수 과목 중 SWE3005(컴퓨터구조개론)를 아직 듣지 않았습니다. 1만라인프로젝트는 성적 조건이 있어 확인이 필요합니다."
)


class FakeAgent:
    def __init__(self, scenario: str = "normal") -> None:
        self.scenario = scenario if scenario in SCENARIOS else "normal"

    async def recommend(
        self, ctx: StudentContext, candidates: list[EventRef], use_llm: bool
    ) -> list[CardPick]:
        ordered = sorted(candidates, key=lambda c: (-c.similarity, c.event_id))
        method = "llm" if use_llm and self.scenario != "llm_down" else "embedding"
        return [CardPick(event_id=c.event_id, method=method) for c in ordered[:6]]  # type: ignore[arg-type]

    async def interpret_settings(self, ctx: StudentContext, text: str) -> SettingsResult:
        if self.scenario == "llm_down":
            return SettingsResult(rec_pref=None, facts=[], used_llm=False)
        return SettingsResult(
            rec_pref={"include_topics": [text[:20]], "exclude_topics": [], "exclude_kinds": [], "only": {}},
            facts=[],
            used_llm=True,
        )

    async def check_claim(self, ctx: StudentContext, course_code: str, claimed_area: str) -> ClaimCheck:
        if self.scenario == "claim_match_conflict":
            return ClaimCheck(
                verdict="match",
                course_code=course_code,
                claimed_area=claimed_area,
                actual_area="major_adv",
                citations=[_CIT],
                rule_conflict=True,
            )
        if self.scenario == "claim_mismatch":
            return ClaimCheck(
                verdict="mismatch",
                course_code=course_code,
                claimed_area=claimed_area,
                actual_area="major_core",
                citations=[_CIT],
                rule_conflict=False,
            )
        return ClaimCheck(
            verdict="unverifiable",
            course_code=course_code,
            claimed_area=claimed_area,
            citations=[],
            rule_conflict=False,
        )

    async def graduation_chat(
        self, ctx: StudentContext, transcript: Transcript, history: list[ChatTurn], message: str
    ) -> AsyncIterator[AgentEvent]:
        s = self.scenario
        yield StatusEvent(data=StatusData(stage="reading", text="이수 내역을 읽는 중"))
        if s == "missing_target":
            yield QuestionEvent(
                data=QuestionData(
                    missing=["target_semester"],
                    text="목표 졸업 학기를 알려 주세요. 예: 2030년 1학기",
                    options=["2029-2", "2030-1", "2030-2"],
                )
            )
            yield FinalEvent(
                data=FinalData(text="목표 졸업 학기를 알려 주세요. 예: 2030년 1학기", text_source="code_text")
            )
            return
        if s == "timeout":
            await asyncio.sleep(60)
        yield StatusEvent(data=StatusData(stage="diagnosing", text="졸업요건을 진단하는 중"))
        if s in ("claim_match_conflict", "claim_mismatch"):
            claim = await self.check_claim(ctx, "SWE2010", "lib_global")
            yield ResultEvent(
                data=ResultData(claim=claim, diagnosis=fake_diagnosis(ctx.admission_year or 2024))
            )
        elif s == "infeasible":
            yield ResultEvent(
                data=ResultData(
                    diagnosis=fake_diagnosis(ctx.admission_year or 2024),
                    infeasible=InfeasibleData(
                        conditions=["전공심화 12학점을 배치하지 못했어요"], earliest_semester="2030-1"
                    ),
                )
            )
        else:
            yield ResultEvent(data=ResultData(diagnosis=fake_diagnosis(ctx.admission_year or 2024)))
        yield CitationEvent(data=CitationData(items=[_CIT]))
        yield NeedsCheckEvent(
            data=NeedsCheckData(
                items=[
                    NeedsCheckItem(
                        target="evaluation:ten_thousand_lines",
                        reason="성적 조건(지정 과목 2과목 이상 B 이상)은 직접 확인하세요",
                    )
                ]
            )
        )
        yield StatusEvent(data=StatusData(stage="writing", text="설명을 쓰는 중"))
        if s == "error_midstream":
            yield TokenEvent(data=TokenData(text="2024학번 기준으로 "))
            yield ErrorEvent(data=ErrorData(code="internal", message="잠시 후 다시 시도해 주세요"))
            return
        text = CODE_TEXT
        source = "code_text" if s == "llm_down" else "llm"
        for i in range(0, len(text), 20):
            yield TokenEvent(data=TokenData(text=text[i : i + 20]))
        if s == "memory_proposal":
            yield MemoryEvent(
                data=MemoryData(proposals=[MemoryUpdate(category="fact", content="AI 연구실에 관심이 있음")])
            )
        yield FinalEvent(data=FinalData(text=text, text_source=source))  # type: ignore[arg-type]
