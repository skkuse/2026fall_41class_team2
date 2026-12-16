"""평가 데이터로 지표 계산 (README 14.2, 14.3): M-01, M-02, M-07~M-11.

uv run python -m skkey.metrics.evaluate [--fail-under-target] [--record]
- --fail-under-target: 목표 미달이면 종료 코드 1 (CI 병합 차단)
- --record: 결과를 metric_logs에 기록(배포 후 운영 DB)
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from skkey.metrics.events import METRIC_BY_ID, meets, week_period

ROOT = Path(__file__).resolve().parents[3]
EVAL = ROOT / "evaluation"
KST = timezone(timedelta(hours=9))


def m01() -> dict[str, Any]:
    from skkey.api.services.ics import parse
    from skkey.rules.semester import to_kst

    items, _, _ = parse(
        (EVAL / "deadlines" / "icampus_snapshot.ics").read_bytes(), datetime(2026, 11, 2, 9, tzinfo=KST)
    )
    got = {i.external_uid: i for i in items}
    rows = list(csv.DictReader((EVAL / "deadlines" / "answers.csv").open(encoding="utf-8")))
    ok = sum(
        1
        for r in rows
        if r["external_uid"] in got
        and to_kst(got[r["external_uid"]].due_at).strftime("%Y-%m-%d %H:%M") == r["due_kst"]
    )
    return {
        "value": round(100 * ok / len(rows), 2),
        "sample": len(rows),
        "failures": [
            r["external_uid"]
            for r in rows
            if r["external_uid"] not in got
            or to_kst(got[r["external_uid"]].due_at).strftime("%Y-%m-%d %H:%M") != r["due_kst"]
        ],
    }


async def m02(llm: Any) -> dict[str, Any]:
    from skkey.contracts.interests import INTERESTS
    from skkey.llm.base import LLMUnavailable, Prompt
    from skkey.llm.schemas import CleanupOut
    from skkey.pipeline.process.cleanup import BATCH, _dt

    rows = [
        json.loads(line)
        for line in (EVAL / "notices" / "labels.jsonl").read_text(encoding="utf-8").splitlines()
        if line
    ]
    ok = 0
    fails = []
    for i in range(0, len(rows), BATCH):  # 운영 정리와 같은 묶음 크기로 잰다
        batch = rows[i : i + BATCH]
        notices = [
            {"id": r["id"], "hint": None, "title": r["title"], "posted_at": r["posted_at"], "body": r["body"]}
            for r in batch
        ]
        try:
            out = await llm.generate_json(
                "cleanup",
                Prompt(
                    "cleanup",
                    {
                        "today": "2026-11-12",
                        "interests": INTERESTS,
                        "notices_json": notices,
                        "notices": notices,
                    },
                ),
                CleanupOut,
            )
        except LLMUnavailable:
            out = None
        got = {it.id: it for it in out.items} if out else {}
        for r in batch:
            d = got.get(r["id"]).deadline if r["id"] in got else None
            dt = _dt(d)  # 운영 정리와 같은 방식으로 읽는다(읽을 수 없는 시각은 기한 없음)
            pred = dt.astimezone(KST).strftime("%Y-%m-%d %H:%M") if dt else None
            if pred == r["deadline_kst"]:
                ok += 1
            else:
                fails.append(
                    {"id": r["id"], "title": r["title"][:50], "label": r["deadline_kst"], "pred": pred}
                )
    return {"value": round(100 * ok / len(rows), 2), "sample": len(rows), "failures": fails}


def grad_metrics() -> dict[str, dict[str, Any]]:
    try:
        from skkey.metrics.grad_eval import evaluate_all
    except ImportError:
        return {}
    return evaluate_all()


async def main_async(args: argparse.Namespace) -> int:
    from skkey.llm.client import build_llm
    from skkey.settings import get_settings

    s = get_settings()
    llm = build_llm(s.llm_mode, s.openai_api_key, s.cassette_dir)
    m02_llm = llm
    if s.llm_mode == "replay" and not (Path(s.cassette_dir) / "cleanup").exists():
        # 녹화한 cleanup 응답이 아직 없으면(키를 받기 전) 규칙 기반 대체 추출기로 잰다
        from skkey.llm.fake import FakeLLM

        print("M-02: cleanup 카세트가 없어 LLM_MODE=fake 추출기로 측정합니다")
        m02_llm = FakeLLM()
    results: dict[str, dict[str, Any]] = {"M-01": m01(), "M-02": await m02(m02_llm)}
    results.update(grad_metrics())
    from skkey.metrics.grad_eval import load_cases
    from skkey.metrics.grad_eval_agent import run_cases

    # 실제 모델(live·record)로 잴 때는 졸업요건 Agent도 그 모델로 돌린다. replay(CI)는 대역 모델
    agent_llm = llm if s.llm_mode in ("live", "record") else None
    results.update(await run_cases(load_cases(), agent_llm))
    failed = False
    for mid, r in results.items():
        m = METRIC_BY_ID[mid]
        ok = meets(m, r["value"])
        failed |= not ok
        print(
            f"{mid} {m.name}: {r['value']}{m.unit} (목표 {m.target}{m.unit}, 표본 {r['sample']}) {'통과' if ok else '미달'}"
        )
        for f in (r.get("failures") or [])[:10]:
            print(f"   - {f}")
    if args.json:
        Path(args.json).write_text(
            json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
        )
    if args.record:
        from skkey.db.repos.ops import upsert_metric
        from skkey.pipeline.db import pipeline_pool

        period = week_period(datetime.now(UTC))
        async with pipeline_pool(s) as pool, pool.acquire() as conn:
            for mid, r in results.items():
                note = "sample:" + json.dumps(
                    {
                        "sample_size": r["sample"],
                        "evaluator": "CI 자동 평가",
                        "note": f"LLM_MODE={s.llm_mode}",
                        "measured_at": datetime.now(KST).date().isoformat(),
                    },
                    ensure_ascii=False,
                )
                await upsert_metric(conn, mid, period, r["value"], METRIC_BY_ID[mid].target, note)
    return 1 if (failed and args.fail_under_target) else 0


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--fail-under-target", action="store_true")
    p.add_argument("--record", action="store_true")
    p.add_argument("--json", default=None)
    sys.exit(asyncio.run(main_async(p.parse_args())))


if __name__ == "__main__":
    main()
