"""LLM 구조화 출력 스키마 (README 10.3). strict 스키마라 선택 필드는 X | None으로 두고 기본값을 쓰지 않는다."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CleanupEvent(BaseModel):
    kind: Literal["event", "lecture", "club"]
    title: str
    starts_at: str | None
    ends_at: str | None
    apply_deadline: str | None
    place: str | None
    topics: list[str]


class CleanupPosting(BaseModel):
    category: Literal["undergrad_researcher", "research_assistant", "intern", "ta", "short_project"]
    title: str
    field: str | None
    headcount: str | None
    apply_method: str | None
    deadline: str | None


class CleanupItem(BaseModel):
    id: int
    category: Literal["school", "department", "scholarship", "club", "freshman"]
    summary: str = Field(max_length=80)
    deadline: str | None
    events: list[CleanupEvent]
    posting: CleanupPosting | None
    grad_change: bool


class CleanupOut(BaseModel):
    items: list[CleanupItem]


class UnderstandOut(BaseModel):
    intent: Literal[
        "diagnose", "roadmap", "courses", "claim", "set_target", "set_credits", "question", "other"
    ]
    target_semester: str | None
    credits_per_semester: int | None
    course_code: str | None
    course_name: str | None
    claimed_area: str | None
    honors: bool | None
    facts: list[str]


class ClaimOut(BaseModel):
    supports: bool
    quote: str


class OnlyRule(BaseModel):
    kind: Literal["event", "lecture", "club"]
    topics: list[str]


class SettingsOut(BaseModel):
    include_topics: list[str]
    exclude_topics: list[str]
    exclude_kinds: list[Literal["event", "lecture", "club"]]
    only: list[OnlyRule]
    facts: list[str]


class RerankOut(BaseModel):
    event_ids: list[int]
