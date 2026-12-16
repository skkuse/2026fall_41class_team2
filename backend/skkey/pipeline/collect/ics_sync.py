"""모든 학생의 i-Campus 동기화 (README 11.4)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from skkey.api.services import ics as ics_svc
from skkey.db.repos import tasks as task_repo
from skkey.pipeline.db import pipeline_pool


async def run(settings: Any, args: Any) -> dict[str, int]:
    ok = failed = created = removed = 0
    async with pipeline_pool(settings) as pool:
        async with pool.acquire() as conn:
            links = await task_repo.all_ics(conn)
        for i, link in enumerate(links):
            if i:
                await asyncio.sleep(0.2)  # 학생 사이 0.2초 간격
            now = datetime.now(UTC)
            uid = link["user_id"]
            try:
                url = ics_svc.decrypt(settings.ics_encryption_key, link["encrypted_url"])
                data = await ics_svc.fetch(url, timeout=15)
                items, start, end = ics_svc.parse(data, now)
            except ics_svc.IcsError as e:
                failed += 1
                async with pool.acquire() as conn:
                    await task_repo.mark_ics(
                        conn, uid, None, "fetch_failed" if str(e) != "parse_failed" else "parse_failed"
                    )
                continue
            async with pool.acquire() as conn, conn.transaction():
                c, r = await ics_svc.sync_items(conn, uid, items, start, end)
                await task_repo.mark_ics(conn, uid, now, None)
            created += c
            removed += r
            ok += 1
    return {"students": len(links), "ok": ok, "failed": failed, "created": created, "removed": removed}
