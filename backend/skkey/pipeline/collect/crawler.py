"""crawl --group=frequent|semester → knowledge.raw_documents (README 11.1, 11.3)."""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import yaml
from bs4 import BeautifulSoup

from skkey.pipeline.collect.fetcher import Fetcher
from skkey.pipeline.collect.sources.board import BoardSource, clean_text, parse_calendar, pdf_text
from skkey.pipeline.db import pipeline_pool

log = logging.getLogger("skkey.crawler")
SOURCES = Path(__file__).resolve().parents[1] / "sources.yaml"
SEED_DIR = Path(__file__).resolve().parents[3] / "seed"
CODE_RE = re.compile(r"^[A-Z]{3}\d{4}$")


def load_sources() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(SOURCES.read_text(encoding="utf-8"))
    return data


def content_hash(text: str) -> str:
    norm = re.sub(r"\s+", " ", text or "").strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


async def save_raw(
    conn: Any,
    source: str,
    url: str,
    title: str | None,
    posted_at: datetime | None,
    html: str,
    text: str,
    meta: dict[str, Any] | None = None,
) -> str:
    """새 글 'new', 바뀐 글 'changed', 같으면 'same'. 같은 URL은 한 번만."""
    h = content_hash(text)
    row = await conn.fetchrow("select raw_id, content_hash from knowledge.raw_documents where url = $1", url)
    if row is None:
        await conn.execute(
            """insert into knowledge.raw_documents (source, url, title, posted_at, html, text, content_hash, meta)
               values ($1,$2,$3,$4,$5,$6,$7,$8) on conflict (url) do nothing""",
            source,
            url,
            title,
            posted_at,
            html,
            text,
            h,
            meta or {},
        )
        return "new"
    if row["content_hash"] == h:
        return "same"
    await conn.execute(
        """update knowledge.raw_documents set html = $2, text = $3, content_hash = $4, fetched_at = now(),
                  processed_at = null, process_error = null, fail_count = 0, title = coalesce($5, title), meta = $6
           where raw_id = $1""",
        row["raw_id"],
        html,
        text,
        h,
        title,
        meta or {},
    )
    return "changed"


async def crawl_board(
    conn: Any, f: Fetcher, cfg: dict[str, Any], seen: set[str], refetch_days: int, limit: int | None
) -> dict[str, int]:
    src = BoardSource(cfg)
    stats = {"listed": 0, "new": 0, "changed": 0, "same": 0, "skipped": 0, "failed": 0}
    items = await src.list_urls(f)
    stats["listed"] = len(items)
    now = datetime.now(UTC)
    for it in items[: limit or None]:
        if it.url in seen or it.posted_at < now - timedelta(
            days=365
        ):  # 보관 기간(365일)이 지난 글은 받지 않는다
            stats["skipped"] += 1
            continue
        seen.add(it.url)
        existing = await conn.fetchrow("select posted_at from knowledge.raw_documents where url = $1", it.url)
        if (
            existing is not None
            and existing["posted_at"]
            and existing["posted_at"] < now - timedelta(days=refetch_days)
        ):
            stats["skipped"] += 1
            continue
        doc = await src.fetch(f, it)
        if doc is None:
            stats["failed"] += 1
            continue
        if not doc.text.strip():  # 이미지로만 된 글: 제목을 본문으로 둔다
            doc.text = doc.title
        res = await save_raw(
            conn,
            cfg["id"],
            doc.url,
            doc.title,
            doc.posted_at,
            doc.html,
            doc.text,
            {"tag": doc.tag, "pinned": it.pinned},
        )
        stats[res] += 1
    return stats


async def crawl_calendar(conn: Any, f: Fetcher, cfg: dict[str, Any]) -> dict[str, int]:
    r = await f.get(cfg["url"])
    if r is None:
        return {"failed": 1}
    items = parse_calendar(r.text)
    if not items:
        return {"failed": 1}
    res = await save_raw(
        conn, cfg["id"], cfg["url"], "학사일정", datetime.now(UTC), "", json.dumps(items, ensure_ascii=False)
    )
    return {"items": len(items), res: 1}


async def crawl_documents(conn: Any, f: Fetcher, cfg: dict[str, Any]) -> dict[str, int]:
    stats = {"pages": 0, "pdfs": 0, "changed": 0, "failed": 0}
    pdfs = list(cfg.get("pdfs") or [])
    linked: list[str] = []
    for url in cfg.get("urls") or []:
        r = await f.get(url)
        if r is None:
            stats["failed"] += 1
            continue
        soup = BeautifulSoup(r.text, "lxml")
        main = soup.select_one("#jwxe_main_content") or soup.select_one(".content") or soup.body
        if cfg.get("follow_links") and main is not None:
            for a in main.select("a[href]"):
                href = urljoin(url, a["href"])
                if href.lower().endswith(".pdf") and "cse.skku.edu" in href:
                    linked.append(href)
                    if href not in pdfs:
                        pdfs.append(href)
        text = clean_text(main) if main is not None else ""
        res = await save_raw(
            conn,
            cfg["id"],
            url,
            soup.title.get_text(strip=True) if soup.title else url,
            datetime.now(UTC),
            "",
            text,
            {"doc_type": cfg.get("doc_type", "grad_rule"), "links": linked},
        )
        stats["pages"] += 1
        stats["changed"] += res != "same"
    for url in pdfs:
        r = await f.get(url, max_bytes=10 * 1024 * 1024)
        if r is None:
            stats["failed"] += 1
            continue
        text = pdf_text(r.content)
        if not text:
            stats["failed"] += 1
            continue
        res = await save_raw(
            conn,
            cfg["id"],
            url,
            url.rsplit("/", 1)[-1],
            datetime.now(UTC),
            "",
            text,
            {"doc_type": cfg.get("doc_type", "grad_rule"), "pdf": True},
        )
        stats["pdfs"] += 1
        stats["changed"] += res != "same"
    # 페이지가 더 이상 링크하지 않는 PDF 표시(정리 단계가 청크를 지운다)
    await conn.execute(
        """update knowledge.raw_documents set meta = meta || '{"unlinked": true}', processed_at = null
           where source = $1 and url like '%.pdf' and not (url = any($2::text[]))""",
        cfg["id"],
        pdfs,
    )
    return stats


def parse_curriculum(html: str, keep: list[str]) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "lxml")
    out = []
    for tr in soup.select("table.skku-table tbody tr"):
        tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if len(tds) < 10 or not CODE_RE.match(tds[0]):
            continue
        code = tds[0]
        if not any(code.startswith(k) for k in keep):
            continue
        try:
            credit = float(tds[2])
        except ValueError:
            continue
        out.append(
            {
                "code": code,
                "name": tds[1],
                "credit": credit,
                "area": tds[4],
                "year": tds[6],
                "offered": tds[9],
            }
        )
    return out


async def crawl_curriculum(conn: Any, f: Fetcher, cfg: dict[str, Any]) -> dict[str, int]:
    courses: dict[str, dict[str, Any]] = {}
    for off in cfg.get("offsets") or [0]:
        r = await f.get(cfg["list_url"].format(offset=off))
        if r is None:
            continue
        for c in parse_curriculum(r.text, cfg.get("keep_prefixes") or []):
            courses.setdefault(c["code"], c)
    if not courses:
        return {"failed": 1}
    url = cfg["list_url"].split("?")[0]
    res = await save_raw(
        conn,
        cfg["id"],
        url,
        "교육과정",
        datetime.now(UTC),
        "",
        json.dumps(sorted(courses.values(), key=lambda c: c["code"]), ensure_ascii=False),
    )
    return {"courses": len(courses), res: 1}


async def crawl_offered(conn: Any, cfg: dict[str, Any], semester: str | None) -> dict[str, int]:
    """킹고인포는 로그인이 필요하므로 운영자가 넣은 CSV(code,name,credit,prerequisite)를 읽는다."""
    if not semester:
        return {"skipped": 1}
    path = SEED_DIR / "offered_courses" / f"{semester}.csv"
    if not path.exists():
        log.warning("offered courses csv not found for semester")
        return {"missing_csv": 1}
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    data = {"semester": semester, "courses": rows}
    res = await save_raw(
        conn,
        cfg["id"],
        f"csv://offered_courses/{semester}",
        f"개설강좌 {semester}",
        datetime.now(UTC),
        "",
        json.dumps(data, ensure_ascii=False),
    )
    return {"courses": len(rows), res: 1}


async def run(settings: Any, args: Any) -> dict[str, int]:
    cfg = load_sources()
    group = cfg["groups"][args.group]
    f = Fetcher(cfg["user_agent"], float(cfg.get("rate_limit_per_host", 1.0)))
    total: dict[str, int] = {}
    seen: set[str] = set()
    try:
        async with pipeline_pool(settings) as pool:
            for src in group:
                if args.source and src["id"] != args.source:
                    continue
                async with pool.acquire() as conn:
                    kind = src["kind"]
                    if kind == "board":
                        st = await crawl_board(
                            conn, f, src, seen, int(cfg.get("refetch_days", 14)), args.limit
                        )
                    elif kind == "calendar":
                        st = await crawl_calendar(conn, f, src)
                    elif kind == "documents":
                        st = await crawl_documents(conn, f, src)
                    elif kind == "curriculum":
                        st = await crawl_curriculum(conn, f, src)
                    elif kind == "offered_courses":
                        st = await crawl_offered(conn, src, getattr(args, "semester", None))
                    else:
                        st = {}
                print(f"  {src['id']}: " + " ".join(f"{k}={v}" for k, v in st.items()), flush=True)
                for k, v in st.items():
                    total[k] = total.get(k, 0) + v
    finally:
        await f.close()
    total["requests"] = f.requests
    total["robots_blocked"] = f.blocked
    return total
