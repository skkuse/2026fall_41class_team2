"""오늘의 플랜 (README 3.3, 9.4). LLM 없음, 저장하지 않음."""

from __future__ import annotations

from datetime import datetime, timedelta

from skkey.contracts.domain import (
    DEFAULT_MINUTES,
    KIND_ORDER_DEFAULT,
    Plan,
    PlanGroup,
    PlanItem,
    Task,
    Weights,
)
from skkey.rules.semester import to_kst

GROUP_NAME: dict[int, PlanGroup] = {0: "imminent", 1: "overdue", 2: "rest"}
PLAN_HORIZON = timedelta(days=7)
PLAN_SHOW = 10


def task_minutes(t: Task) -> int:
    return t.estimated_minutes or DEFAULT_MINUTES[t.kind]


def plan_today(tasks: list[Task], weights: Weights, now: datetime) -> Plan:
    kind_order = list(weights.kind_order) or list(KIND_ORDER_DEFAULT)
    for kind in KIND_ORDER_DEFAULT:  # 빠진 종류는 뒤에
        if kind not in kind_order:
            kind_order.append(kind)
    order = {k: i for i, k in enumerate(kind_order)}
    keyed: list[tuple[tuple[int, object, int, datetime, int, int], Task]] = []
    for t in tasks:
        if t.status == "done":  # ① 끝낸 일 제외
            continue
        if t.due_at < now:
            group = 1  # 지연
        elif t.due_at <= now + timedelta(hours=24):
            group = 0  # 임박
        else:
            group = 2  # 나머지
        if group == 2 and t.due_at > now + PLAN_HORIZON:  # 플랜 범위: 7일 안
            continue
        minutes = task_minutes(t)
        # ② 묶음 → ③ 마감이 이른 날(KST) → ④ 같은 날이면 종류 순서 → 마감 시각 → ⑤ 예상 시간 → id
        sort_key = (group, to_kst(t.due_at).date(), order[t.kind], t.due_at, minutes, t.task_id)
        keyed.append((sort_key, t))
    keyed.sort(key=lambda x: x[0])
    items = [
        PlanItem(task_id=t.task_id, order=i + 1, group=GROUP_NAME[k[0]]) for i, (k, t) in enumerate(keyed)
    ]
    total = sum(k[4] for k, _ in keyed[:PLAN_SHOW])
    return Plan(items=items, total_minutes=total)
