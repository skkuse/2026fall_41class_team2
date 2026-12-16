"""cards: 최근 7일 안에 접속한 학생 모두의 카드 생성(LLM rerank) (README 3.5, 11.1)."""

from __future__ import annotations

import hashlib
import hmac
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from skkey.api.services.cards import generate_for_user
from skkey.db.repos import users as user_repo
from skkey.pipeline.db import pipeline_pool
from skkey.pipeline.process.cleanup import pipeline_budget

log = logging.getLogger("skkey.cards")


def build_pipeline_agent(settings: Any, pool_agent: Any) -> Any:
    from skkey.main import build_agent

    return build_agent(settings, pool_agent)


async def run(settings: Any, args: Any) -> dict[str, int]:
    from skkey.db.pool import create_pool

    now = datetime.now(UTC)
    done = failed = cards = 0
    pool_agent = await create_pool(settings.database_url_agent, 1, 2)
    try:
        agent = build_pipeline_agent(settings, pool_agent)
        async with pipeline_pool(settings) as pool:
            budget = pipeline_budget(pool)
            async with pool.acquire() as conn:
                users = await user_repo.active_users(conn, now - timedelta(days=7))
            for uid in users:
                anon = hmac.new(settings.anon_id_secret.encode(), uid.encode(), hashlib.sha256).hexdigest()[
                    :32
                ]
                try:
                    async with pool.acquire() as conn, conn.transaction():
                        cards += await generate_for_user(
                            conn, agent, uid, anon, datetime.now(UTC), True, budget
                        )
                    done += 1
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    log.warning("cards failed: %s", type(e).__name__)
    finally:
        await pool_agent.close()
    return {"students": done, "failed": failed, "cards": cards}
