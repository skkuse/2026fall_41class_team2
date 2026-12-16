"""도메인 모델 (README 9.1). 규칙 엔진·Agent·API가 함께 쓴다."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TaskKind = Literal["lecture", "quiz", "assignment", "exam", "other"]
TaskSource = Literal["ics", "academic", "notice", "manual", "posting"]
TaskStatus = Literal["todo", "done"]
PlanGroup = Literal["imminent", "overdue", "rest"]

KIND_ORDER_DEFAULT: list[TaskKind] = ["lecture", "quiz", "assignment", "exam", "other"]
DEFAULT_MINUTES: dict[str, int] = {"lecture": 60, "quiz": 30, "assignment": 120, "exam": 120, "other": 30}


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- 할 일·플랜
class Task(_M):
    task_id: int
    source: TaskSource
    title: str
    kind: TaskKind
    due_at: datetime
    status: TaskStatus = "todo"
    done_at: datetime | None = None
    estimated_minutes: int | None = None
    course_name: str | None = None
    url: str | None = None


class Weights(_M):
    kind_order: list[TaskKind] = Field(default_factory=lambda: list(KIND_ORDER_DEFAULT))


class PlanItem(_M):
    task_id: int
    order: int
    group: PlanGroup


class Plan(_M):
    items: list[PlanItem]
    total_minutes: int


# ---------------------------------------------------------------- 졸업요건
class TranscriptRecord(_M):
    course_code: str | None = None
    course_name: str | None = None
    credit: float
    semester: str | None = None
    area: str


class EvalInput(_M):
    done: bool = False


class Transcript(_M):
    records: list[TranscriptRecord] = Field(default_factory=list)
    evaluations: dict[str, EvalInput] = Field(default_factory=dict)


class GradRule(_M):
    rule_id: str
    admission_year: int
    area: str
    kind: Literal["credit", "course", "evaluation", "meta"]
    required_credit: float = 0
    required_courses: list[str] = Field(default_factory=list)
    article: str
    source_url: str
    detail: dict[str, Any] = Field(default_factory=dict)


class CurriculumCourse(_M):
    """졸업 규정 _meta 행의 detail.courses 항목 (부록 B)"""

    code: str
    name: str
    credit: float
    area: str  # major_core / major_adv / major_lab / ds
    rec_year: int | None = None  # 권장 학년
    rec_term: int | None = None  # 권장 학기(1·2)
    category: str  # basic_required / core / lab / adv / grad_common / ds / industry / startup
    area_verified: bool = True
    prereq: list[str] = Field(default_factory=list)


class AreaStatus(_M):
    area: str
    name: str
    group: str
    required: float
    earned: float
    remaining: float
    rule_id: str
    needs_check_credit: float = 0  # 영역이 확인되지 않은 과목 학점(산학·창업)
    condition: str | None = None  # 추가 조건 문구(예: 최소 2개 영역)
    condition_met: bool = True


class RequiredCourseStatus(_M):
    code: str
    name: str
    status: Literal["done", "missing", "unknown"]
    rule_id: str


class EvaluationStatus(_M):
    id: str
    name: str
    applies: bool
    status: Literal["met", "unmet", "needs_check"]
    department_check: bool
    rule_id: str
    detail: str


class Diagnosis(_M):
    admission_year: int
    areas: list[AreaStatus]
    required_courses: list[RequiredCourseStatus]
    evaluations: list[EvaluationStatus]
    total_required: float
    total_earned: float
    graduation_ready: bool
    completed_courses: list[str] = Field(default_factory=list)
    course_level: bool = False  # 과목 단위 기록이 하나라도 있는지
    rule_ids: list[str] = Field(default_factory=list)


class Offering(_M):
    semester: str
    course_code: str
    course_name: str
    credit: float
    area: str
    prerequisite: list[str] = Field(default_factory=list)


RoadmapReason = Literal["required", "prereq", "evaluation", "area_fill"]


class RoadmapCourse(_M):
    code: str | None = None  # 학점 슬롯이면 None
    slot: str | None = None  # 예: "교양-소통과사고"
    name: str
    credit: float
    area: str
    rule_id: str
    reason: RoadmapReason
    offered: bool | None = None


class RoadmapSemester(_M):
    semester: str
    courses: list[RoadmapCourse]
    candidates: dict[str, list[str]] = Field(default_factory=dict)
    total_credit: float


class Roadmap(_M):
    plan_id: str
    target_semester: str
    credits_per_semester: int
    semesters: list[RoadmapSemester]
    articles: list[str]


class Violation(_M):
    type: Literal[
        "credit_cap", "prerequisite", "requirement_unmet", "duplicate", "unknown_course", "not_offered"
    ]
    semester: str | None = None
    course: str | None = None
    detail: str


class RoadmapResult(_M):
    roadmap: Roadmap | None = None
    violations: list[Violation] = Field(default_factory=list)
    infeasible_conditions: list[str] = Field(default_factory=list)
    earliest_semester: str | None = None


class Citation(_M):
    rule_id: str
    article: str
    source_url: str


class ClaimCheck(_M):
    verdict: Literal["match", "mismatch", "unverifiable"]
    course_code: str
    claimed_area: str
    actual_area: str | None = None
    citations: list[Citation] = Field(default_factory=list)
    rule_conflict: bool = False


MemoryCategory = Literal["interest", "reaction", "fact", "academic", "preference"]


class MemoryUpdate(_M):
    category: MemoryCategory
    key: str | None = None
    content: str
    value: Any = None
