"""응답 시간 기록: 경로 묶음별로 모아 1분 단위로 metric_logs에 남긴다 (README 8.1) [구현 결정]."""

from __future__ import annotations

import asyncio
import json
import logging
import math
from datetime import UTC, datetime
from typing import Any

from skkey.db.pool import tx
from skkey.metrics.events import LATENCY_TARGET_MS, week_period

log = logging.getLogger("skkey.latency")
MAX_SAMPLES = 300


def p95(values: list[float]) -> float | None:
    if not values:
        return None
    v = sorted(values)
    k = max(0, math.ceil(0.95 * len(v)) - 1)
    return round(v[k], 1)


def group_for(method: str, path: str) -> str | None:
    p = path.removeprefix("/api/v1")
    if method == "GET" and p == "/home":
        return "home"
    if p == "/plan/reset":
        return "plan_reset"
    if p.startswith("/graduation/chat") or p.startswith("/roadmap/verify"):
        return None  # 따로 잰다
    if method in ("POST", "PATCH", "PUT", "DELETE") and not p.startswith("/admin"):
        return "save"
    return None


class LatencyRecorder:
    def __init__(self) -> None:
        self.buf: dict[str, list[float]] = {}

    def add(self, group: str, ms: float) -> None:
        b = self.buf.setdefault(group, [])
        if len(b) < 5000:
            b.append(ms)

    async def flush(self, pool: Any) -> None:
        buf, self.buf = self.buf, {}
        if not buf:
            return
        now = datetime.now(UTC)
        async with tx(pool, None, "admin_service") as conn:
            for g, vals in buf.items():
                vals = sorted(vals)
                step = max(1, len(vals) // MAX_SAMPLES)
                note = json.dumps({"n": len(vals), "samples": [round(x, 1) for x in vals[::step]]})
                await conn.execute(
                    "insert into private.metric_logs (metric_id, value, target, period, note) values ($1,$2,$3,$4,$5)",
                    f"latency_{g}",
                    p95(vals) or 0,
                    LATENCY_TARGET_MS.get(g, 0),
                    week_period(now),
                    note,
                )

    async def run(self, pool: Any, every: float) -> None:
        while True:
            await asyncio.sleep(every)
            try:
                await self.flush(pool)
            except Exception as e:  # noqa: BLE001
                log.warning("latency flush failed: %s", type(e).__name__)
