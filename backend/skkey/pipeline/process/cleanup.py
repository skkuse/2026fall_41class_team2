"""process: processed_at이 빈 raw_documents 정리 (README 11.5).

공지 → notices, 행사 → events(+청크), 공고 → postings, 졸업요건 변경 → 운영자 확인 작업, 본문 청크(notice).
학사일정·졸업 자료·교육과정·개설강좌는 각자 전용 처리.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from skkey.contracts.interests import INTERESTS
from skkey.db.repos import grad as grad_repo
from skkey.db.repos import ops as ops_repo
from skkey.db.repos import users as user_repo
from skkey.llm.base import LLMUnavailable, Prompt
from skkey.llm.budget import make_budget
from skkey.llm.client import build_llm
from skkey.llm.fake import summarize
from skkey.llm.schemas import CleanupItem, CleanupOut
from skkey.metrics.events import record_event
from skkey.pipeline.collect.crawler import load_sources
from skkey.pipeline.db import pipeline_pool
from skkey.pipeline.process.chunk_embed import chunk_text, replace_chunks
from skkey.pipeline.process.special import process_curriculum, process_grad_docs, process_offered
from skkey.rules.semester import to_kst

log = logging.getLogger("skkey.process")
# 한 번에 정리할 공지 수. 10건이면 실제 모델 응답이 요청당 20초 제한(SRS 3.1.3)을 넘어 needs_review로 빠졌다(2026-12-06).
BATCH = 5
BODY_LIMIT = 3000
SPECIAL = {"academic_calendar", "cse_grad_docs", "cse_curriculum", "offered_courses"}


def _dt(v: str | None) -> datetime | None:
    if not v:
        return None
    # 공지의 "24:00"(그날 자정)은 ISO 형식에 없는 시각이라 그날 23:59로 읽는다
    v = re.sub(r"T24:00(:00)?", "T23:59:00", v)
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def resolve_category(src: dict[str, Any], tag: str | None, llm_cat: str) -> str:
    tag_map = src.get("category_from_tag") or {}
    if tag_map:
        base = tag_map.get(tag or "", "school")
        if llm_cat in (src.get("llm_reclassify") or []):
            return llm_cat
        if llm_cat == "scholarship" and base == "school":
            return llm_cat
        return str(base)
    hint = src.get("category_hint")
    if hint:
        if hint == "department" and llm_cat in ("scholarship", "club"):
            return llm_cat
        return str(hint)
    return llm_cat


def pipeline_budget(pool: Any) -> Any:
    async def usage(purpose: str | None) -> tuple[int, float]:
        async with pool.acquire() as conn:
            return await ops_repo.llm_usage_today(conn, to_kst(datetime.now(UTC)).date().isoformat(), purpose)

    async def record(purpose: str, cost: float) -> None:
        async with pool.acquire() as conn:
            await record_event(
                conn,
                "llm_call",
                1,
                period=to_kst(datetime.now(UTC)).date().isoformat(),
                note=f"{purpose}|{cost:.6f}",
            )

    return make_budget(usage, record)


async def cleanup_batch(
    llm: Any, rows: list[Any], hint: str | None, budget: Any
) -> dict[int, CleanupItem] | None:
    notices = [
        {
            "id": r["raw_id"],
            "hint": hint,
            "title": r["title"],
            "posted_at": r["posted_at"].isoformat() if r["posted_at"] else None,
            "body": (r["text"] or "")[:BODY_LIMIT],
        }
        for r in rows
    ]
    prompt = Prompt(
        "cleanup",
        {
            "today": to_kst(datetime.now(UTC)).date().isoformat(),
            "interests": INTERESTS,
            "notices_json": notices,
            "notices": notices,
        },
    )
    for _ in range(2):  # 두 번 실패하면 needs_review
        try:
            out = await llm.generate_json("cleanup", prompt, CleanupOut, budget=budget)
        except LLMUnavailable:
            out = None
        if out is not None:
            got = {i.id: i for i in out.items}
            if all(r["raw_id"] in got for r in rows):
                return got
    return None


async def save_notice(
    conn: Any,
    llm: Any,
    row: Any,
    src: dict[str, Any],
    item: CleanupItem | None,
    admin_id: str | None,
    stats: dict[str, int],
) -> None:
    meta = row["meta"] or {}
    tag = meta.get("tag")
    title = row["title"] or "(제목 없음)"
    text = row["text"] or ""
    posted = row["posted_at"] or row["fetched_at"]
    if item is None:
        category = resolve_category(src, tag, src.get("category_hint") or "school")
        summary, deadline, needs_review = summarize(title, text), None, True
    else:
        category = resolve_category(src, tag, item.category)
        summary, deadline, needs_review = (
            item.summary[:60] or summarize(title, text),
            _dt(item.deadline),
            False,
        )
    source_label = f"{src['id']}/{tag}" if tag else src["id"]
    nid = await conn.fetchval(
        """insert into knowledge.notices (raw_id, category, title, summary, posted_at, url, deadline, needs_review, source)
           values ($1,$2,$3,$4,$5,$6,$7,$8,$9)
           on conflict (url) do update set raw_id = excluded.raw_id, category = excluded.category, title = excluded.title,
             summary = excluded.summary, posted_at = excluded.posted_at, deadline = excluded.deadline,
             needs_review = excluded.needs_review, source = excluded.source
           returning notice_id""",
        row["raw_id"],
        category,
        title[:300],
        summary,
        posted,
        row["url"],
        deadline,
        needs_review,
        source_label,
    )
    stats["notices"] += 1
    # 행사: 그 공지 기준으로 지우고 다시 넣는다
    old = [r[0] for r in await conn.fetch("select event_id from knowledge.events where notice_id = $1", nid)]
    if old:
        await conn.execute(
            "delete from knowledge.knowledge_chunks where doc_type = 'event' and ref_id = any($1::bigint[])",
            old,
        )
    await conn.execute("delete from knowledge.events where notice_id = $1", nid)
    for ev in item.events if item else []:
        topics = [t for t in ev.topics if t in INTERESTS]
        eid = await conn.fetchval(
            """insert into knowledge.events (notice_id, kind, title, starts_at, ends_at, apply_deadline, place, topics)
               values ($1,$2,$3,$4,$5,$6,$7,$8) returning event_id""",
            nid,
            ev.kind,
            ev.title[:300],
            _dt(ev.starts_at),
            _dt(ev.ends_at),
            _dt(ev.apply_deadline),
            ev.place,
            topics,
        )
        when = " ~ ".join(x for x in (ev.starts_at, ev.ends_at) if x) or "상시"
        body = (
            f"{ev.title}\n{summary}\n일시: {when}\n장소: {ev.place or '-'}\n주제: {', '.join(topics) or '-'}"
        )
        await replace_chunks(conn, llm, "event", row["url"], [body], ref_id=eid)
        stats["events"] += 1
    # 공고 (detect_postings 출처만)
    if item and item.posting and src.get("detect_postings"):
        p = item.posting
        await ops_repo.upsert_posting(
            conn,
            {
                "source_url": row["url"],
                "fetched_at": row["fetched_at"],
                "title": p.title[:200] or title[:200],
                "category": p.category,
                "field": p.field,
                "headcount": p.headcount,
                "apply_method": p.apply_method,
                "deadline": _dt(p.deadline) or deadline,
            },
        )
        stats["postings"] += 1
    # 졸업요건 변경 (detect_grad_change 출처만) → 운영자 확인 작업
    if item and item.grad_change and src.get("detect_grad_change"):
        content = f"졸업요건·교육과정 변경 공지 확인 필요: {title[:150]}"
        if admin_id is None:
            log.warning("운영자 계정이 없어 확인 작업을 만들지 않음")
        elif not await grad_repo.open_task_exists(conn, row["url"], content):
            await grad_repo.create_report(conn, admin_id, "task", content, ref_url=row["url"])
            stats["tasks"] += 1
    # 공지 본문 청크(일반 질문 검색용)
    await replace_chunks(conn, llm, "notice", row["url"], chunk_text(f"{title}\n{text}"))


async def run(settings: Any, args: Any) -> dict[str, int]:
    cfg = load_sources()
    srcs = {s["id"]: s for g in cfg["groups"].values() for s in g}
    llm = build_llm(settings.llm_mode, settings.openai_api_key, settings.cassette_dir)
    stats = {
        "rows": 0,
        "notices": 0,
        "events": 0,
        "postings": 0,
        "tasks": 0,
        "review": 0,
        "failed": 0,
        "special": 0,
    }
    async with pipeline_pool(settings) as pool:
        budget = pipeline_budget(pool)
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """select raw_id, source, url, title, posted_at, text, fetched_at, meta, fail_count
                   from knowledge.raw_documents where processed_at is null order by source, raw_id limit $1""",
                args.limit or 100000,
            )
            admin_id = await user_repo.first_admin_id(conn, settings.admin_email_list)
        stats["rows"] = len(rows)
        special = [r for r in rows if r["source"] in SPECIAL]
        for src_id in ("academic_calendar", "cse_grad_docs", "cse_curriculum", "offered_courses"):
            part = [r for r in special if r["source"] == src_id]
            if not part:
                continue
            async with pool.acquire() as conn, conn.transaction():
                if src_id == "cse_grad_docs":
                    await process_grad_docs(conn, llm, part, admin_id)
                elif src_id == "cse_curriculum":
                    await process_curriculum(conn, part, admin_id)
                elif src_id == "offered_courses":
                    await process_offered(conn, part)
                await conn.execute(
                    "update knowledge.raw_documents set processed_at = now() where raw_id = any($1::bigint[])",
                    [r["raw_id"] for r in part],
                )
            stats["special"] += len(part)
        board = [r for r in rows if r["source"] not in SPECIAL]
        by_src: dict[str, list[Any]] = {}
        for r in board:
            by_src.setdefault(r["source"], []).append(r)
        for src_id, items in by_src.items():
            src = srcs.get(src_id, {"id": src_id})
            for i in range(0, len(items), BATCH):
                batch = items[i : i + BATCH]
                got = await cleanup_batch(llm, batch, src.get("category_hint"), budget)
                for r in batch:
                    item = got.get(r["raw_id"]) if got else None
                    try:
                        async with pool.acquire() as conn, conn.transaction():
                            await save_notice(conn, llm, r, src, item, admin_id, stats)
                            await conn.execute(
                                "update knowledge.raw_documents set processed_at = now(), process_error = null where raw_id = $1",
                                r["raw_id"],
                            )
                        if item is None:
                            stats["review"] += 1
                    except Exception as e:  # noqa: BLE001
                        stats["failed"] += 1
                        log.warning("process failed: %s", type(e).__name__)
                        async with pool.acquire() as conn:
                            await conn.execute(
                                """update knowledge.raw_documents set process_error = $2, fail_count = fail_count + 1,
                                          processed_at = case when fail_count + 1 >= 3 then now() else null end
                                   where raw_id = $1""",
                                r["raw_id"],
                                type(e).__name__[:60],
                            )
                            await conn.execute(
                                "update knowledge.notices set needs_review = true where url = $1", r["url"]
                            )
    return stats


def summary_json(stats: dict[str, int]) -> str:
    return json.dumps(stats, ensure_ascii=False)
