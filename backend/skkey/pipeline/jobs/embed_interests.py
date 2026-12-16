"""embed-interests: 관심 분야 목록 설명 문장 → knowledge_chunks(doc_type='interest') (README 7.1, 9.6)."""

from __future__ import annotations

from typing import Any

from skkey.contracts.interests import INTEREST_DESCRIPTIONS, INTERESTS
from skkey.llm.client import build_llm
from skkey.pipeline.db import pipeline_pool
from skkey.pipeline.process.chunk_embed import replace_chunks


async def run(settings: Any, args: Any) -> dict[str, int]:
    llm = build_llm(settings.llm_mode, settings.openai_api_key, settings.cassette_dir)
    async with pipeline_pool(settings) as pool, pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "delete from knowledge.knowledge_chunks where doc_type = 'interest' and not (source_url = any($1::text[]))",
            [f"interest:{i}" for i in INTERESTS],
        )
        for name in INTERESTS:
            await replace_chunks(
                conn, llm, "interest", f"interest:{name}", [f"{name}: {INTEREST_DESCRIPTIONS[name]}"]
            )
    return {"interests": len(INTERESTS)}
