"""이벤트 기록 헬퍼와 지표 정의 (README 14.2)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal

from skkey.rules.semester import to_kst


@dataclass(frozen=True)
class MetricDef:
    id: str
    name: str
    target: float
    direction: Literal["gte", "lte", "eq"]
    unit: Literal["%", "건", "명", "점"]
    sampled: bool


METRICS: list[MetricDef] = [
    MetricDef("M-01", "마감 일시 일치율", 98, "gte", "%", True),
    MetricDef("M-02", "기한 추출 정확도", 90, "gte", "%", True),
    MetricDef("M-03", "주간 완료율", 85, "gte", "%", False),
    MetricDef("M-04", "지난 행사 노출", 0, "eq", "건", False),
    MetricDef("M-05", "카드 저장 비율", 40, "gte", "%", False),
    MetricDef("M-06", "만족도", 4.0, "gte", "점", True),
    MetricDef("M-07", "진단 일치율", 95, "gte", "%", True),
    MetricDef("M-08", "근거 조항 정확도", 100, "gte", "%", True),
    MetricDef("M-09", "진단 일관성", 100, "gte", "%", False),
    MetricDef("M-10", "로드맵 제약 위반", 0, "eq", "건", False),
    MetricDef("M-11", "추천 과목 적합률", 100, "gte", "%", True),
    MetricDef("M-12", "탐색 시간 단축률", 50, "gte", "%", True),
    MetricDef("M-13", "탐색 정답률", 95, "gte", "%", True),
    MetricDef("M-14", "주간 활성 사용자", 10, "gte", "명", False),
    MetricDef("M-15", "재방문율", 50, "gte", "%", False),
    MetricDef("M-16", "링크 정상률", 99, "gte", "%", False),
    MetricDef("M-17", "오류 신고율", 5, "lte", "%", False),
]
METRIC_BY_ID = {m.id: m for m in METRICS}

# 이벤트 행의 target: 관련 지표의 목표값
EVENT_TARGET: dict[str, float] = {
    "login": 10,
    "task_done": 85,
    "plan_reset": 0,
    "card_shown": 0,
    "card_reaction": 40,
    "M-04-check": 0,
    "roadmap_generated": 0,
    "llm_call": 0,
    "links_alive": 99,
}
LATENCY_TARGET_MS: dict[str, float] = {
    "home": 3000,
    "save": 2000,
    "chat_first": 3000,
    "chat_total": 20000,
    "plan_reset": 5000,
    "roadmap_verify": 10000,
}


def meets(m: MetricDef, value: float) -> bool:
    if m.direction == "gte":
        return value >= m.target
    if m.direction == "lte":
        return value <= m.target
    return value == m.target


def week_period(d: date | datetime) -> str:
    if isinstance(d, datetime):
        d = to_kst(d).date()
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def week_bounds(period: str) -> tuple[date, date]:
    y, w = period.split("-W")
    monday = date.fromisocalendar(int(y), int(w), 1)
    return monday, monday + timedelta(days=6)


async def record_event(
    conn: Any,
    metric_id: str,
    value: float,
    period: str,
    subject: str | None = None,
    note: str | None = None,
    target: float | None = None,
) -> None:
    t = target if target is not None else EVENT_TARGET.get(metric_id, 0)
    await conn.execute(
        "insert into private.metric_logs (metric_id, value, target, period, subject, note) values ($1,$2,$3,$4,$5,$6)",
        metric_id,
        value,
        t,
        period,
        subject,
        note,
    )
