"""정기 작업 CLI: uv run python -m skkey.pipeline <작업> (README 11.1).

작업마다 시작·끝·처리 수·실패 수를 표준 출력에 남긴다(개인정보·주소 없이).
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import logging
import sys
import time
from collections.abc import Awaitable, Callable
from typing import Any

from skkey.settings import get_settings

log = logging.getLogger("skkey.pipeline")

# 작업 이름 → (모듈, 함수). 함수는 async def run(settings, args) -> dict[str, int]
JOBS: dict[str, tuple[str, str]] = {
    "crawl": ("skkey.pipeline.collect.crawler", "run"),
    "process": ("skkey.pipeline.process.cleanup", "run"),
    "ics-sync": ("skkey.pipeline.collect.ics_sync", "run"),
    "cards": ("skkey.pipeline.jobs.cards", "run"),
    "links-check": ("skkey.pipeline.collect.links_check", "run"),
    "postings-close": ("skkey.pipeline.jobs.postings_close", "run"),
    "academic-tasks": ("skkey.pipeline.collect.academic", "run"),
    "metrics": ("skkey.pipeline.jobs.metrics", "run"),
    "backup": ("skkey.pipeline.jobs.backup", "run"),
    "retention": ("skkey.pipeline.jobs.retention", "run"),
    "load-rules": ("skkey.pipeline.jobs.load_rules", "run"),
    "embed-interests": ("skkey.pipeline.jobs.embed_interests", "run"),
}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s", stream=sys.stdout
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    p = argparse.ArgumentParser(prog="skkey.pipeline")
    p.add_argument("job", choices=sorted(JOBS))
    p.add_argument("--group", default="frequent", choices=["frequent", "semester"])
    p.add_argument("--semester", default=None)
    p.add_argument("--out", default="backup")
    p.add_argument("--limit", type=int, default=None, help="처리 개수 제한(시험용)")
    p.add_argument("--source", default=None, help="한 출처만 수집(시험용)")
    args = p.parse_args(argv)
    mod_name, fn_name = JOBS[args.job]
    fn: Callable[[Any, Any], Awaitable[dict[str, int]]] = getattr(importlib.import_module(mod_name), fn_name)
    t0 = time.monotonic()
    print(f"[{args.job}] 시작", flush=True)
    try:
        stats = asyncio.run(fn(get_settings(), args))
    except Exception as e:  # noqa: BLE001
        print(f"[{args.job}] 실패: {type(e).__name__}", flush=True)
        log.exception("job failed")
        return 1
    summary = " ".join(f"{k}={v}" for k, v in (stats or {}).items())
    print(f"[{args.job}] 끝 {time.monotonic() - t0:.1f}s {summary}", flush=True)
    return 1 if (stats or {}).get("fatal") else 0
