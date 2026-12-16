"""같은 프로세스의 asyncio 작업 큐(동시 2개) [구현 결정, README 16.5]. 카드 즉시 생성에 쓴다."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from skkey.api.services.cards import generate_for_user
from skkey.contracts.agent import BudgetHandle
from skkey.db.pool import tx
from skkey.db.repos import ops as ops_repo
from skkey.llm.budget import make_budget
from skkey.metrics.events import record_event
from skkey.rules.semester import to_kst

log = logging.getLogger("skkey.bg")


def api_budget(pool: Any) -> BudgetHandle:
    async def usage(purpose: str | None) -> tuple[int, float]:
        async with tx(pool, None, "admin_service") as conn:
            return await ops_repo.llm_usage_today(conn, to_kst(datetime.now(UTC)).date().isoformat(), purpose)

    async def record(purpose: str, cost: float) -> None:
        async with tx(pool, None, "admin_service") as conn:
            await record_event(
                conn,
                "llm_call",
                1,
                period=to_kst(datetime.now(UTC)).date().isoformat(),
                note=f"{purpose}|{cost:.6f}",
            )

    return make_budget(usage, record)


class Background:
    def __init__(self, state: Any, workers: int = 2) -> None:
        self.state = state
        self.workers = workers
        self.queue: asyncio.Queue[tuple[str, bool]] = asyncio.Queue()
        self.pending: set[str] = set()
        self.tasks: list[asyncio.Task[None]] = []

    def start(self) -> None:
        self.tasks = [asyncio.create_task(self._worker()) for _ in range(self.workers)]

    async def stop(self) -> None:
        for t in self.tasks:
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def enqueue_cards(self, user_id: str, use_llm: bool = False) -> None:
        key = f"{user_id}:{use_llm}"
        if key in self.pending:
            return
        self.pending.add(key)
        self.queue.put_nowait((user_id, use_llm))

    async def drain(self) -> None:
        await self.queue.join()

    async def run_cards(self, user_id: str, use_llm: bool) -> int:
        from skkey.api.deps import anon_id

        st = self.state
        async with tx(st.pool_api, user_id) as conn:
            return await generate_for_user(
                conn,
                st.agent,
                user_id,
                anon_id(st.settings, user_id),
                datetime.now(UTC),
                use_llm,
                api_budget(st.pool_api),
            )

    async def _worker(self) -> None:
        while True:
            user_id, use_llm = await self.queue.get()
            self.pending.discard(f"{user_id}:{use_llm}")
            try:
                n = await self.run_cards(user_id, use_llm)
                log.info("cards generated n=%d", n)
            except Exception as e:  # noqa: BLE001
                log.warning("cards failed err=%s", type(e).__name__)
            finally:
                self.queue.task_done()
