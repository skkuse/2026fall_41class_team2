"""retention: 보관과 정리 (README 7.6)."""

from __future__ import annotations

from typing import Any

from skkey.pipeline.db import pipeline_pool


async def run(settings: Any, args: Any) -> dict[str, int]:
    async with pipeline_pool(settings) as pool, pool.acquire() as conn, conn.transaction():
        urls = [
            r[0]
            for r in await conn.fetch(
                "select url from knowledge.notices where posted_at < now() - interval '365 days'"
            )
        ]
        await conn.execute(
            "delete from knowledge.knowledge_chunks where doc_type in ('notice','event') and source_url = any($1::text[])",
            urls,
        )
        notices = await conn.execute(
            "delete from knowledge.notices where posted_at < now() - interval '365 days'"
        )
        html = await conn.execute(
            "update knowledge.raw_documents set html = null where html is not null and processed_at < now() - interval '30 days'"
        )
        # 카드가 가리키던 행사가 사라졌으면 반응 없는 카드는 정리(스키마 간 FK 대신)
        cards = await conn.execute(
            """delete from private.recommendations r where r.reaction is null
               and not exists (select 1 from knowledge.events e where e.event_id = r.event_id)"""
        )
    return {
        "notices_deleted": int(notices.split()[-1]),
        "html_cleared": int(html.split()[-1]),
        "orphan_cards": int(cards.split()[-1]),
    }
