"""metrics: 매일 지난 주(월~일, KST)와 이번 주 진행값을 계산해 metric_logs에 upsert (README 14.2).

자동 집계: M-03, M-04, M-05, M-10, M-14, M-15, M-16, M-17 (운영 데이터)
평가 데이터 자동: M-01, M-02, M-07, M-08, M-09, M-11 (표본 입력이 없는 주에만 'auto:eval'로)
사람 측정만 가능: M-06(설문), M-12·M-13(탐색 실험) — 운영자가 관리자 화면에서 입력한다.
"""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta, timezone
from typing import Any

from skkey.db.repos.ops import upsert_metric
from skkey.metrics.events import METRIC_BY_ID, week_bounds, week_period
from skkey.pipeline.db import pipeline_pool

KST = timezone(timedelta(hours=9))


def _range(period: str) -> tuple[datetime, datetime, list[str]]:
    mon, sun = week_bounds(period)
    start = datetime.combine(mon, time(0, 0), tzinfo=KST)
    end = datetime.combine(sun, time(23, 59, 59), tzinfo=KST)
    days = [(mon + timedelta(days=i)).isoformat() for i in range(7)]
    return start, end, days


async def weekly(conn: Any, period: str, now: datetime) -> dict[str, float | None]:
    start, end, days = _range(period)
    out: dict[str, float | None] = {}
    # M-03 주간 완료율: 그 주 마감 할 일 중 마감 전에 완료한 비율(전체 학생 합)
    row = await conn.fetchrow(
        """select count(*) as n, count(*) filter (where status = 'done' and done_at <= due_at) as ok
           from private.tasks where due_at between $1 and $2 and due_at <= $3""",
        start,
        end,
        now,
    )
    out["M-03"] = round(100 * row["ok"] / row["n"], 2) if row["n"] else None
    # M-04 지난 행사 노출(카드 생성마다 검사한 걸린 수의 합)
    out["M-04"] = float(
        await conn.fetchval(
            "select coalesce(sum(value), 0) from private.metric_logs where metric_id = 'M-04-check' and period = any($1::text[])",
            days,
        )
    )
    # M-05 카드 저장 비율
    row = await conn.fetchrow(
        """select count(*) as n, count(*) filter (where value = 1) as saved from private.metric_logs
           where metric_id = 'card_reaction' and period = any($1::text[])""",
        days,
    )
    out["M-05"] = round(100 * row["saved"] / row["n"], 2) if row["n"] else None
    # M-10 로드맵 제약 위반(운영 중 로드맵 생성마다 verify 결과)
    n_rm = await conn.fetchval(
        "select count(*) from private.metric_logs where metric_id = 'roadmap_generated' and period = any($1::text[])",
        days,
    )
    out["M-10"] = (
        float(
            await conn.fetchval(
                "select coalesce(sum(value), 0) from private.metric_logs where metric_id = 'roadmap_generated' and period = any($1::text[])",
                days,
            )
        )
        if n_rm
        else None
    )
    # M-14 주간 활성 사용자, M-15 재방문율(주 3일 이상 접속)
    rows = await conn.fetch(
        """select subject, count(distinct period) as days from private.metric_logs
           where metric_id = 'login' and period = any($1::text[]) and subject is not null group by subject""",
        days,
    )
    out["M-14"] = float(len(rows))
    out["M-15"] = round(100 * sum(1 for r in rows if r["days"] >= 3) / len(rows), 2) if rows else None
    # M-16 링크 정상률(매일 점검 결과의 주별 평균)
    v = await conn.fetchval(
        "select avg(value) from private.metric_logs where metric_id = 'links_alive' and period = any($1::text[])",
        days,
    )
    out["M-16"] = round(float(v), 2) if v is not None else None
    # M-17 오류 신고율 = 학생 신고 ÷ 졸업요건 답변 수
    answers = await conn.fetchval(
        "select count(*) from private.chat_messages where role = 'assistant' and created_at between $1 and $2",
        start,
        end,
    )
    reports = await conn.fetchval(
        "select count(*) from private.reports where kind = 'student' and created_at between $1 and $2",
        start,
        end,
    )
    out["M-17"] = round(100 * reports / answers, 2) if answers else None
    return out


async def run(settings: Any, args: Any) -> dict[str, int]:
    import json

    from skkey.llm.fake import FakeLLM
    from skkey.metrics.evaluate import m01, m02
    from skkey.metrics.grad_eval import evaluate_all, load_cases
    from skkey.metrics.grad_eval_agent import run_cases

    now = datetime.now(UTC)
    this = week_period(now)
    last = week_period(now - timedelta(days=7))
    written = 0
    evals: dict[str, dict[str, Any]] = {"M-01": m01(), "M-02": await m02(FakeLLM())}
    evals.update(evaluate_all())
    evals.update(await run_cases(load_cases()))
    async with pipeline_pool(settings) as pool, pool.acquire() as conn:
        for period in (last, this):
            vals = await weekly(conn, period, now)
            for mid, v in vals.items():
                if v is None:
                    continue
                await upsert_metric(conn, mid, period, v, METRIC_BY_ID[mid].target, "auto")
                written += 1
            for mid in ("M-01", "M-02", "M-07", "M-08", "M-09", "M-11"):
                has_sample = await conn.fetchval(
                    "select exists(select 1 from private.metric_logs where metric_id = $1 and period = $2 and note like 'sample:%')",
                    mid,
                    period,
                )
                if has_sample:
                    continue
                r = evals[mid]
                note = "auto:eval " + json.dumps(
                    {"sample": r["sample"], "source": "evaluation/ 평가 데이터"}, ensure_ascii=False
                )
                await upsert_metric(conn, mid, period, r["value"], METRIC_BY_ID[mid].target, note)
                written += 1
    return {"periods": 2, "written": written}
