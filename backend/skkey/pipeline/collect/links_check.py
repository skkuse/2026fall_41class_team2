"""links-check: 매일 모든 바로가기를 열어 본다 (README 3.9). HEAD, 실패하면 GET, 10초 제한, 2xx·3xx면 정상."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

from skkey.db.repos import ops as ops_repo
from skkey.metrics.events import record_event
from skkey.pipeline.collect.crawler import load_sources
from skkey.pipeline.db import pipeline_pool
from skkey.rules.semester import to_kst

LINKS_YAML = Path(__file__).resolve().parents[1] / "data" / "links.yaml"


async def check(client: httpx.AsyncClient, url: str) -> bool:
    for method in ("HEAD", "GET"):
        try:
            r = await client.request(method, url)
            if r.status_code < 400:
                return True
        except httpx.HTTPError:
            pass
    return False


async def seed_links(conn: Any) -> int:
    if await conn.fetchval("select count(*) from private.links"):
        return 0
    data = yaml.safe_load(LINKS_YAML.read_text(encoding="utf-8"))
    for i, link in enumerate(data["links"]):
        await conn.execute(
            "insert into private.links (name, url, sort_order) values ($1,$2,$3)",
            link["name"],
            link["url"],
            i + 1,
        )
    return len(data["links"])


async def run(settings: Any, args: Any) -> dict[str, int]:
    ua = load_sources()["user_agent"]
    now = datetime.now(UTC)
    async with pipeline_pool(settings) as pool:
        async with pool.acquire() as conn:
            seeded = await seed_links(conn)
            links = await ops_repo.list_links(conn)
        async with httpx.AsyncClient(timeout=10, follow_redirects=True, headers={"User-Agent": ua}) as client:
            results = await asyncio.gather(*(check(client, link["url"]) for link in links))
        async with pool.acquire() as conn:
            for link, ok in zip(links, results, strict=True):
                await ops_repo.set_link_check(conn, link["link_id"], ok, now)
            alive = sum(results)
            if links:
                await record_event(
                    conn,
                    "links_alive",
                    round(100 * alive / len(links), 2),
                    period=to_kst(now).date().isoformat(),
                    note=f"{alive}/{len(links)}",
                )
    return {"seeded": seeded, "links": len(links), "alive": sum(results), "dead": len(links) - sum(results)}
