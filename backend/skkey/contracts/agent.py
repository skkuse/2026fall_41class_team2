"""API ↔ Agent 경계 (README 4.3, 9.1).

Agent 모듈은 DB에 쓰지 않는다. 학생 데이터는 API가 요청마다 한 명분만 StudentContext로 넘긴다.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime
from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from skkey.contracts.domain import (
    Citation,
    ClaimCheck,
    Diagnosis,
    GradRule,
    MemoryUpdate,
    Offering,
    Plan,
    Roadmap,
    RoadmapResult,
    Task,
    Transcript,
    Violation,
    Weights,
)

LLMPurpose = Literal["chat", "chat_understand", "settings", "rerank", "cleanup", "claim_check"]


class BudgetHandle:
    """하루 LLM 예산 콜백. API·정기 작업이 만들어 StudentContext에 넣는다 (10.1)."""

    def __init__(
        self,
        check: Callable[[str], Awaitable[bool]],
        record: Callable[[str, float], Awaitable[None]],
    ) -> None:
        self.check = check
        self.record = record

    @staticmethod
    def unlimited() -> BudgetHandle:
        async def _check(_: str) -> bool:
            return True

        async def _record(_: str, __: float) -> None:
            return None

        return BudgetHandle(_check, _record)

    @staticmethod
    def exhausted() -> BudgetHandle:
        async def _check(_: str) -> bool:
            return False

        async def _record(_: str, __: float) -> None:
            return None

        return BudgetHandle(_check, _record)


class StudentContext(BaseModel):
    """한 학생분의 맥락. 이름·이메일·학번은 넣지 않는다(입학년도만)."""

    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")

    anon_id: str
    admission_year: int | None
    interests: list[str] = Field(default_factory=list)
    kind_order: list[str] = Field(default_factory=list)
    rec_pref: dict[str, Any] | None = None
    reaction_summary: dict[str, Any] | None = None
    facts: list[str] = Field(default_factory=list)
    target_semester: str | None = None
    credits_per_semester: int | None = None
    honors: bool = False
    evaluations: dict[str, bool] = Field(default_factory=dict)
    now: datetime
    llm_budget: Any = Field(default=None, exclude=True)

    def budget(self) -> BudgetHandle:
        b = self.llm_budget
        return b if isinstance(b, BudgetHandle) else BudgetHandle.unlimited()


class EventRef(BaseModel):
    event_id: int
    kind: Literal["event", "lecture", "club"]
    title: str
    summary: str = ""
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    apply_deadline: datetime | None = None
    topics: list[str] = Field(default_factory=list)
    similarity: float = 0.0


class CardPick(BaseModel):
    event_id: int
    method: Literal["llm", "embedding"]


class SettingsResult(BaseModel):
    rec_pref: dict[str, Any] | None
    facts: list[str] = Field(default_factory=list)
    used_llm: bool


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


# ------------------------------------------------------------------ SSE 이벤트 (8.3)
ChatStage = Literal["reading", "diagnosing", "planning", "checking_claim", "searching", "writing"]
MissingSlot = Literal["admission_year", "transcript", "target_semester"]


class StatusData(BaseModel):
    stage: ChatStage
    text: str


class QuestionData(BaseModel):
    missing: list[MissingSlot]
    text: str
    options: list[str] = Field(default_factory=list)


class InfeasibleData(BaseModel):
    conditions: list[str]
    earliest_semester: str | None = None


class ResultData(BaseModel):
    diagnosis: Diagnosis | None = None
    roadmap: Roadmap | None = None
    claim: ClaimCheck | None = None
    infeasible: InfeasibleData | None = None


class CitationData(BaseModel):
    items: list[Citation]


class NeedsCheckItem(BaseModel):
    target: str
    reason: str


class NeedsCheckData(BaseModel):
    items: list[NeedsCheckItem]


class TokenData(BaseModel):
    text: str


class MemoryData(BaseModel):
    proposals: list[MemoryUpdate]


class DoneData(BaseModel):
    msg_id: int
    chat_remaining_today: int
    text_source: Literal["llm", "code_text"]


class ErrorData(BaseModel):
    code: str
    message: str


class FinalData(BaseModel):
    """Agent → API 내부용(화면으로 보내지 않음): 설명 글 전체와 출처."""

    text: str
    text_source: Literal["llm", "code_text"]


class StatusEvent(BaseModel):
    event: Literal["status"] = "status"
    data: StatusData


class QuestionEvent(BaseModel):
    event: Literal["question"] = "question"
    data: QuestionData


class ResultEvent(BaseModel):
    event: Literal["result"] = "result"
    data: ResultData


class CitationEvent(BaseModel):
    event: Literal["citation"] = "citation"
    data: CitationData


class NeedsCheckEvent(BaseModel):
    event: Literal["needs_check"] = "needs_check"
    data: NeedsCheckData


class TokenEvent(BaseModel):
    event: Literal["token"] = "token"
    data: TokenData


class MemoryEvent(BaseModel):
    event: Literal["memory"] = "memory"
    data: MemoryData


class DoneEvent(BaseModel):
    event: Literal["done"] = "done"
    data: DoneData


class ErrorEvent(BaseModel):
    event: Literal["error"] = "error"
    data: ErrorData


class FinalEvent(BaseModel):
    event: Literal["final"] = "final"
    data: FinalData


ChatEvent = Annotated[
    StatusEvent
    | QuestionEvent
    | ResultEvent
    | CitationEvent
    | NeedsCheckEvent
    | TokenEvent
    | MemoryEvent
    | DoneEvent
    | ErrorEvent,
    Field(discriminator="event"),
]

AgentEvent = (
    StatusEvent
    | QuestionEvent
    | ResultEvent
    | CitationEvent
    | NeedsCheckEvent
    | TokenEvent
    | MemoryEvent
    | ErrorEvent
    | FinalEvent
)


class ChatEventEnvelope(BaseModel):
    """OpenAPI 컴포넌트로 내보내기 위한 래퍼."""

    event: ChatEvent


# ------------------------------------------------------------------ 인터페이스
class AgentFacade(Protocol):
    async def recommend(
        self, ctx: StudentContext, candidates: list[EventRef], use_llm: bool
    ) -> list[CardPick]: ...

    async def interpret_settings(self, ctx: StudentContext, text: str) -> SettingsResult: ...

    def graduation_chat(
        self, ctx: StudentContext, transcript: Transcript, history: list[ChatTurn], message: str
    ) -> AsyncIterator[AgentEvent]: ...

    async def check_claim(self, ctx: StudentContext, course_code: str, claimed_area: str) -> ClaimCheck: ...


class RuleEngine(Protocol):
    def plan_today(self, tasks: list[Task], weights: Weights, now: datetime) -> Plan: ...

    def diagnose(self, transcript: Transcript, rules: list[GradRule]) -> Diagnosis: ...

    def build_roadmap(
        self,
        d: Diagnosis,
        target: str,
        credits: int,
        offerings: list[Offering],
        rules: list[GradRule],
        next_semester: str,
    ) -> RoadmapResult: ...

    def verify(self, roadmap: Roadmap, transcript: Transcript, rules: list[GradRule]) -> list[Violation]: ...
