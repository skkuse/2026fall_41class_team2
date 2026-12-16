"""오늘의 플랜 plan_today (README 3.3, 9.4). # 오늘의 플랜, M-03, M-06"""

from __future__ import annotations

import random
import time
from datetime import datetime, timedelta, timezone

from hypothesis import given, settings
from hypothesis import strategies as st

from skkey.contracts.domain import Task, Weights
from skkey.rules.plan import plan_today

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 11, 12, 10, 0, tzinfo=KST)  # 수요일 오전 10시


def t(i: int, kind: str, due: datetime, status: str = "todo", minutes: int | None = None) -> Task:
    return Task(task_id=i, source="manual", title=f"t{i}", kind=kind, due_at=due, status=status,  # type: ignore[arg-type]
                estimated_minutes=minutes)


def order(tasks: list[Task], kind_order: list[str] | None = None, now: datetime = NOW) -> list[int]:
    w = Weights(kind_order=kind_order) if kind_order else Weights()  # type: ignore[arg-type]
    return [i.task_id for i in plan_today(tasks, w, now).items]


def test_rule1_done_excluded() -> None:
    assert order([t(1, "quiz", NOW + timedelta(hours=2), status="done"), t(2, "quiz", NOW + timedelta(hours=3))]) == [2]


def test_rule2_groups_imminent_overdue_rest() -> None:
    tasks = [t(1, "lecture", NOW + timedelta(days=3)), t(2, "lecture", NOW - timedelta(hours=5)),
             t(3, "lecture", NOW + timedelta(hours=5))]
    plan = plan_today(tasks, Weights(), NOW)
    assert [i.task_id for i in plan.items] == [3, 2, 1]
    assert [i.group for i in plan.items] == ["imminent", "overdue", "rest"]


def test_rule3_earlier_deadline_first() -> None:
    # 오늘 밤 마감 퀴즈가 모레 마감 강의보다 먼저 (명세서 예)
    quiz_tonight = t(1, "quiz", datetime(2026, 11, 12, 23, 59, tzinfo=KST))
    lecture_day_after = t(2, "lecture", datetime(2026, 11, 14, 23, 59, tzinfo=KST))
    assert order([lecture_day_after, quiz_tonight]) == [1, 2]


def test_rule4_same_day_kind_order() -> None:
    # 마감이 같은 날이면 강의가 과제보다 먼저 (기본: 강의 → 퀴즈 → 과제 → 시험 → 기타)
    day = datetime(2026, 11, 15, tzinfo=KST)
    tasks = [t(1, "assignment", day + timedelta(hours=9)), t(2, "lecture", day + timedelta(hours=23)),
             t(3, "quiz", day + timedelta(hours=12)), t(4, "other", day + timedelta(hours=1)), t(5, "exam", day + timedelta(hours=2))]
    assert order(tasks) == [2, 3, 1, 5, 4]


def test_rule4_custom_kind_order() -> None:
    day = datetime(2026, 11, 15, tzinfo=KST)
    tasks = [t(1, "assignment", day + timedelta(hours=9)), t(2, "lecture", day + timedelta(hours=8))]
    assert order(tasks, ["assignment", "lecture", "quiz", "exam", "other"]) == [1, 2]


def test_rule5_shorter_minutes_then_id() -> None:
    due = datetime(2026, 11, 15, 18, 0, tzinfo=KST)
    tasks = [t(3, "assignment", due, minutes=90), t(1, "assignment", due, minutes=60), t(2, "assignment", due, minutes=60)]
    assert order(tasks) == [1, 2, 3]


def test_default_minutes_and_total() -> None:
    tasks = [t(1, "lecture", NOW + timedelta(hours=1)), t(2, "quiz", NOW + timedelta(hours=2)),
             t(3, "assignment", NOW + timedelta(hours=3)), t(4, "exam", NOW + timedelta(days=2)), t(5, "other", NOW + timedelta(days=3))]
    assert plan_today(tasks, Weights(), NOW).total_minutes == 60 + 30 + 120 + 120 + 30


def test_horizon_seven_days_and_top10_total() -> None:
    tasks = [t(1, "quiz", NOW + timedelta(days=8))] + [t(10 + i, "quiz", NOW + timedelta(hours=1 + i)) for i in range(12)]
    plan = plan_today(tasks, Weights(), NOW)
    assert 1 not in [i.task_id for i in plan.items]
    assert len(plan.items) == 12
    assert plan.total_minutes == 30 * 10  # 앞 10개 합계


def test_overdue_always_included() -> None:
    assert order([t(1, "quiz", NOW - timedelta(days=20))]) == [1]


def _random_tasks(n: int, seed: int) -> list[Task]:
    rnd = random.Random(seed)
    kinds = ["lecture", "quiz", "assignment", "exam", "other"]
    return [t(i, rnd.choice(kinds), NOW + timedelta(minutes=rnd.randint(-5000, 15000)),
              status=rnd.choice(["todo", "todo", "done"]), minutes=rnd.choice([None, 10, 60, 200])) for i in range(1, n + 1)]


def test_deterministic_and_order_independent() -> None:
    tasks = _random_tasks(200, 7)
    a = order(tasks)
    shuffled = tasks[:]
    random.Random(1).shuffle(shuffled)
    assert all(order(shuffled) == a for _ in range(10))


def test_500_tasks_under_100ms() -> None:
    tasks = _random_tasks(500, 3)
    t0 = time.perf_counter()
    plan_today(tasks, Weights(), NOW)
    assert time.perf_counter() - t0 < 0.1


@settings(max_examples=200, deadline=None)
@given(st.lists(st.tuples(st.sampled_from(["lecture", "quiz", "assignment", "exam", "other"]),
                          st.integers(-20000, 20000), st.sampled_from(["todo", "done"])), max_size=40))
def test_property_groups_sorted(spec: list[tuple[str, int, str]]) -> None:
    tasks = [t(i + 1, k, NOW + timedelta(minutes=m), status=s) for i, (k, m, s) in enumerate(spec)]
    plan = plan_today(tasks, Weights(), NOW)
    rank = {"imminent": 0, "overdue": 1, "rest": 2}
    groups = [rank[i.group] for i in plan.items]
    assert groups == sorted(groups)
    assert all(next(x for x in tasks if x.task_id == i.task_id).status == "todo" for i in plan.items)
