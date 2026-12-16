"""정기 작업용 DB 연결 (pipeline_rw, max_size=3)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from skkey.db.pool import create_pool


@asynccontextmanager
async def pipeline_pool(settings: Any, dsn: str | None = None) -> AsyncIterator[Any]:
    pool = await create_pool(dsn or settings.database_url_pipeline, 1, 3)
    try:
        yield pool
    finally:
        await pool.close()
