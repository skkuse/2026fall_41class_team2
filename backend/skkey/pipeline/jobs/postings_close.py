"""postings-close: 마감 지난 공고 closed, 마감 없는 공고 60일 지나면 closed, closed 90일 지난 공고 삭제 (README 3.8)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from skkey.db.repos import ops as ops_repo
from skkey.pipeline.db import pipeline_pool


async def run(settings: Any, args: Any) -> dict[str, int]:
    async with pipeline_pool(settings) as pool, pool.acquire() as conn:
        a, b, c = await ops_repo.close_postings(conn, datetime.now(UTC))
    return {"closed_deadline": a, "closed_60d": b, "deleted_90d": c}
