"""웹 ↔ API 경계 (README 8절). 요청·응답 Pydantic 모델과 오류 코드."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StrictFloat, StrictInt

from skkey.contracts.agent import CitationData, NeedsCheckData, QuestionData, ResultData
from skkey.contracts.domain import (
    EvalInput,
    MemoryCategory,
    PlanGroup,
    TaskKind,
    TaskSource,
    TaskStatus,
    Violation,
)

ErrorCode = Literal[
    "unauthorized",
    "session_expired",
    "forbidden",
    "onboarding_required",
    "not_found",
    "validation_error",
    "input_too_long",
    "chat_limit_exceeded",
    "ics_fetch_failed",
    "roadmap_invalid",
    "llm_unavailable",
    "internal",
    "timeout",
]


def _iso_only(v: Any) -> Any:
    """요청 본문의 시각은 ISO 8601 글자만 받는다(숫자 → 1970년 같은 오해 방지)."""
    if isinstance(v, bool | int | float):
        raise ValueError("ISO 8601 시각 문자열이어야 합니다")
    return v


IsoDatetime = Annotated[datetime, BeforeValidator(_iso_only)]

ERROR_STATUS: dict[str, int] = {
    "unauthorized": 401,
    "session_expired": 401,
    "forbidden": 403,
    "onboarding_required": 403,
    "not_found": 404,
    "validation_error": 422,
    "input_too_long": 422,
    "chat_limit_exceeded": 429,
    "ics_fetch_failed": 422,
    "roadmap_invalid": 422,
    "llm_unavailable": 503,
    "internal": 500,
    "timeout": 504,
}

NoticeCategory = Literal["school", "department", "scholarship", "club", "freshman"]
PostingCategory = Literal["undergrad_researcher", "research_assistant", "intern", "ta", "short_project"]
PostingStatus = Literal["open", "closed", "removed"]
SectionStatus = Literal["ok", "error"]
ReportResolution = Literal[
    "student_misunderstanding", "rule_data_error", "rule_changed", "department_exception"
]


class ErrorBody(BaseModel):
    code: ErrorCode
    message: str
    details: dict[str, Any] | None = None


class RoadmapInvalidDetails(BaseModel):
    """roadmap_invalid이면 violations가, validation_error이면 필드별 사유가 들어 있다."""

    model_config = ConfigDict(extra="allow")

    violations: list[Violation] | None = None


class RoadmapInvalidBody(BaseModel):
    code: ErrorCode
    message: str
    details: RoadmapInvalidDetails | None = None


class RoadmapInvalidResponse(BaseModel):
    error: RoadmapInvalidBody


class ErrorResponse(BaseModel):
    error: ErrorBody


class OkResponse(BaseModel):
    ok: bool = True


# ------------------------------------------------------------------ 계정·메타
class InterestsResponse(BaseModel):
    interests: list[str]


class MeSettings(BaseModel):
    kind_order: list[TaskKind]
    settings_text: str | None = None


class MeResponse(BaseModel):
    onboarded: bool
    email: str
    role: Literal["student", "admin"] | None = None
    student_no: str | None = None
    admission_year: int | None = None
    settings: MeSettings | None = None
    ics_connected: bool | None = None
    ics_last_synced_at: datetime | None = None
    chat_remaining_today: int | None = None
    target_semester: str | None = None
    credits_per_semester: int | None = None


class OnboardingRequest(BaseModel):
    consent: Literal[True] = Field(description="개인정보 수집·이용 동의. false면 가입이 끝나지 않는다(422)")
    student_no: str = Field(pattern=r"^20\d{8}$")
    interests: list[str] = Field(min_length=1, max_length=5, json_schema_extra={"uniqueItems": True})


class SettingsRequest(BaseModel):
    kind_order: list[TaskKind] = Field(min_length=5, max_length=5, json_schema_extra={"uniqueItems": True})
    settings_text: str | None = Field(default=None, max_length=500)


class InterpretedSettings(BaseModel):
    preferences: list[str]
    facts: list[str]


class SettingsResponse(BaseModel):
    kind_order: list[TaskKind]
    settings_text: str | None
    interpreted: InterpretedSettings | None
    fallback: bool


class IcsLinkRequest(BaseModel):
    url: str = Field(min_length=10, max_length=2000)


class IcsLinkResponse(BaseModel):
    ics_connected: bool
    last_synced_at: datetime | None
    imported: int


# ------------------------------------------------------------------ 홈·할 일·플랜
DisplayState = Literal["imminent", "overdue", "todo", "done"]


class TaskOut(BaseModel):
    task_id: int
    source: TaskSource
    title: str
    kind: TaskKind
    due_at: datetime
    status: TaskStatus
    done_at: datetime | None
    estimated_minutes: int
    display_state: DisplayState
    course_name: str | None
    url: str | None
    deletable: bool


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    kind: TaskKind
    due_at: IsoDatetime
    estimated_minutes: StrictInt | None = Field(default=None, ge=5, le=600)


class TaskPatch(BaseModel):
    status: TaskStatus | None = None
    estimated_minutes: StrictInt | None = Field(default=None, ge=5, le=600)


class TaskListResponse(BaseModel):
    items: list[TaskOut]


class CandidateOut(BaseModel):
    notice_id: int
    title: str
    deadline: datetime
    url: str


class PlanItemOut(BaseModel):
    task_id: int
    order: int
    group: PlanGroup


class PlanOut(BaseModel):
    items: list[PlanItemOut]
    total_minutes: int


class PlanResetResponse(BaseModel):
    plan: PlanOut


class BannerSection(BaseModel):
    status: SectionStatus = "ok"
    imminent: int = 0
    overdue: int = 0
    week_total: int = 0
    week_done_on_time: int = 0
    missed: int = 0


class TasksSection(BaseModel):
    status: SectionStatus = "ok"
    items: list[TaskOut] = Field(default_factory=list)
    ics_connected: bool = False
    last_synced_at: datetime | None = None
    sync_error: str | None = None


class CandidatesSection(BaseModel):
    status: SectionStatus = "ok"
    count: int = 0


class PlanSection(BaseModel):
    status: SectionStatus = "ok"
    items: list[PlanItemOut] = Field(default_factory=list)
    total_minutes: int = 0


class MustKnowItem(BaseModel):
    notice_id: int
    title: str
    summary: str
    deadline: datetime | None
    url: str


class MustKnowSection(BaseModel):
    status: SectionStatus = "ok"
    items: list[MustKnowItem] = Field(default_factory=list)


class CardOut(BaseModel):
    rec_id: int
    event_id: int
    kind: Literal["event", "lecture", "club"]
    title: str
    starts_at: datetime | None
    ends_at: datetime | None
    apply_deadline: datetime | None
    place: str | None
    source_url: str
    always_open: bool
    reaction: Literal["saved", "not_interested"] | None
    ended: bool = False


class CardsSection(BaseModel):
    status: Literal["ok", "preparing", "empty", "error"] = "ok"
    generated_at: datetime | None = None
    items: list[CardOut] = Field(default_factory=list)


class HomeResponse(BaseModel):
    banner: BannerSection
    tasks: TasksSection
    candidates: CandidatesSection
    plan: PlanSection
    must_know: MustKnowSection
    cards: CardsSection


# ------------------------------------------------------------------ 소식·추천·공고·링크
class NoticeOut(BaseModel):
    notice_id: int
    category: NoticeCategory
    title: str
    summary: str
    posted_at: datetime
    deadline: datetime | None
    url: str


class NoticeListResponse(BaseModel):
    items: list[NoticeOut]
    next_cursor: str | None


class MustKnowResponse(BaseModel):
    items: list[MustKnowItem]


class RecommendationsResponse(BaseModel):
    status: Literal["ok", "preparing", "empty"] = "ok"
    generated_at: datetime | None = None
    items: list[CardOut]


class ReactionRequest(BaseModel):
    reaction: Literal["saved", "not_interested"] | None


class ReactionResponse(BaseModel):
    rec_id: int
    reaction: Literal["saved", "not_interested"] | None


class PostingOut(BaseModel):
    posting_id: int
    source_url: str
    title: str
    category: PostingCategory
    field: str | None
    headcount: str | None
    apply_method: str | None
    deadline: datetime | None
    status: PostingStatus
    fetched_at: datetime


class PostingListResponse(BaseModel):
    items: list[PostingOut]


class ToTasksResponse(BaseModel):
    already: bool
    task_id: int | None = None


class LinkOut(BaseModel):
    link_id: int
    name: str
    url: str
    is_alive: bool | None
    last_checked_at: datetime | None
    sort_order: int


class LinkListResponse(BaseModel):
    items: list[LinkOut]


# ------------------------------------------------------------------ 졸업요건
class GradAreaMeta(BaseModel):
    id: str
    name: str
    group: str
    required_credit: float
    input: bool  # 이수 내역 입력에 쓸 수 있는 영역인지
    rule_id: str
    sum_of: list[str] = Field(default_factory=list)  # 합계 영역(전공 총이수·교양 합계·균형교양)의 하위 영역


class GradEvaluationMeta(BaseModel):
    id: str
    name: str
    type: str
    self_report: bool
    detail: str | None = None


class GradCourseMeta(BaseModel):
    code: str
    name: str
    credit: float
    area: str
    area_verified: bool
    rec: str | None = None


class GradSource(BaseModel):
    name: str
    url: str


class GraduationMetaResponse(BaseModel):
    supported: bool
    admission_year: int | None = None
    roadmap_supported: bool = False
    areas: list[GradAreaMeta] = Field(default_factory=list)
    evaluations: list[GradEvaluationMeta] = Field(default_factory=list)
    courses: list[GradCourseMeta] = Field(default_factory=list)
    max_credits_per_semester: int = 18
    max_credits_honors: int = 21
    sources: list[GradSource] = Field(default_factory=list)


class TranscriptRecordIn(BaseModel):
    course_code: str | None = Field(default=None, max_length=20)
    course_name: str | None = Field(default=None, max_length=100)
    credit: StrictFloat = Field(gt=0, le=150)
    semester: str | None = Field(default=None, pattern=r"^\d{4}-[12]$")
    area: str = Field(min_length=1, max_length=40)


class TranscriptRecordOut(TranscriptRecordIn):
    record_id: int


class TranscriptPut(BaseModel):
    records: list[TranscriptRecordIn] = Field(max_length=300)
    evaluations: dict[str, EvalInput] = Field(default_factory=dict)


class TranscriptResponse(BaseModel):
    records: list[TranscriptRecordOut]
    evaluations: dict[str, EvalInput]
    updated_at: datetime | None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)


class HistoryPayload(BaseModel):
    result: ResultData | None = None
    citation: CitationData | None = None
    needs_check: NeedsCheckData | None = None
    question: QuestionData | None = None
    text_source: Literal["llm", "code_text"] | None = None


class HistoryItem(BaseModel):
    msg_id: int
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    payload: HistoryPayload | None


class HistoryResponse(BaseModel):
    items: list[HistoryItem]


class RoadmapChange(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    semester: str
    replace: str
    with_: str = Field(alias="with")


class RoadmapVerifyRequest(BaseModel):
    plan_id: str
    changes: list[RoadmapChange] = Field(min_length=1, max_length=20)


class ReportCreate(BaseModel):
    msg_id: StrictInt | None = Field(default=None, ge=1, le=9223372036854775807)
    content: str = Field(min_length=1, max_length=500)


class ReportOut(BaseModel):
    report_id: int
    msg_id: int | None
    kind: Literal["student", "auto", "task"]
    content: str
    status: Literal["open", "resolved"]
    resolution: ReportResolution | None
    created_at: datetime
    resolved_at: datetime | None
    admin_note: str | None
    ref_url: str | None = None


class ReportListResponse(BaseModel):
    items: list[ReportOut]


# ------------------------------------------------------------------ 내 기억
MemorySource = Literal["signup", "setting", "reaction", "chat", "user_edit"]


class MemoryItem(BaseModel):
    memory_id: int
    category: MemoryCategory
    content: str
    source: MemorySource
    updated_at: datetime
    editable: bool
    deletable: bool
    key: str | None = None
    value: Any = None


class TranscriptSummary(BaseModel):
    courses: int
    credits: float


class MemoryResponse(BaseModel):
    items: list[MemoryItem]
    transcript_summary: TranscriptSummary


class MemoryPatch(BaseModel):
    content: str | None = Field(default=None, min_length=1, max_length=200)
    value: Any = None


# ------------------------------------------------------------------ 관리자
class AdminReportOut(ReportOut):
    question: str | None = None
    answer: str | None = None
    answer_payload: dict[str, Any] | None = None


class AdminReportListResponse(BaseModel):
    items: list[AdminReportOut]


class AdminReportPatch(BaseModel):
    resolution: ReportResolution
    admin_note: str | None = Field(default=None, max_length=1000)


class AdminNoticeOut(BaseModel):
    notice_id: int
    category: NoticeCategory
    title: str
    summary: str
    posted_at: datetime
    deadline: datetime | None
    url: str
    must_from: datetime | None
    must_to: datetime | None
    is_academic: bool


class AdminNoticeListResponse(BaseModel):
    items: list[AdminNoticeOut]
    current: list[AdminNoticeOut]
    scheduled: list[AdminNoticeOut]
    past: list[AdminNoticeOut]


class MustKnowPut(BaseModel):
    must_from: IsoDatetime
    must_to: IsoDatetime


class AdminPostingPatch(BaseModel):
    status: PostingStatus | None = None
    category: PostingCategory | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    field: str | None = None
    headcount: str | None = None
    apply_method: str | None = None
    deadline: IsoDatetime | None = None


class LinkCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    url: str = Field(pattern=r"^https?://", max_length=500)
    sort_order: StrictInt | None = Field(default=None, ge=-100000, le=100000)


class LinkPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    url: str | None = Field(default=None, pattern=r"^https?://", max_length=500)
    sort_order: StrictInt | None = Field(default=None, ge=-100000, le=100000)


class MetricPoint(BaseModel):
    period: str
    value: float
    sample: int | None = None
    evaluator: str | None = None
    note: str | None = None


class MetricSeries(BaseModel):
    id: str
    name: str
    target: float
    direction: Literal["gte", "lte", "eq"]
    unit: Literal["%", "건", "명", "점"]
    sampled: bool
    series: list[MetricPoint]
    latest: float | None
    below_target: bool
    improvement_notes: list[str] = Field(default_factory=list)


class LatencyRow(BaseModel):
    group: str
    p95_ms: float | None
    count: int


class MetricsResponse(BaseModel):
    metrics: list[MetricSeries]
    latency: list[LatencyRow]


class MetricSampleIn(BaseModel):
    metric_id: str = Field(pattern=r"^M-(0[1-9]|1[0-7])$")
    period: str = Field(pattern=r"^\d{4}-W\d{2}$")
    value: StrictFloat
    sample_size: StrictInt = Field(ge=1, le=1000000)
    evaluator: str = Field(min_length=1, max_length=40)
    note: str | None = Field(default=None, max_length=500)


class MetricNoteIn(BaseModel):
    metric_id: str = Field(pattern=r"^M-(0[1-9]|1[0-7])$")
    note: str = Field(min_length=1, max_length=500)


class HealthResponse(BaseModel):
    status: str
    db: str
    version: str
