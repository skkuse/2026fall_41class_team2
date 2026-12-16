"""학교·학과 게시판(같은 CMS) 크롤러: 목록 → 글 (README 11.3)."""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from skkey.pipeline.collect.fetcher import Fetcher

log = logging.getLogger("skkey.board")
KST = timezone(timedelta(hours=9))
PDF_MAX = 10 * 1024 * 1024


@dataclass
class ListItem:
    article_no: int
    url: str
    title: str
    posted_at: datetime
    tag: str | None = None
    pinned: bool = False


@dataclass
class RawDoc:
    source: str
    url: str
    title: str
    posted_at: datetime | None
    html: str
    text: str
    tag: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def clean_text(node: Any) -> str:
    for t in node.find_all(["script", "style", "nav", "noscript", "iframe"]):
        t.decompose()
    for br in node.find_all("br"):
        br.replace_with("\n")
    for p in node.find_all(["p", "div", "li", "tr", "h1", "h2", "h3", "h4"]):
        p.append("\n")
    text = node.get_text("")
    text = text.replace("\xa0", " ")
    lines = [re.sub(r"[ \t​]+", " ", ln).strip() for ln in text.splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip()


def parse_list(html: str, view_url: str) -> list[ListItem]:
    soup = BeautifulSoup(html, "lxml")
    items: list[ListItem] = []
    for dl in soup.select("dl.board-list-content-wrap"):
        a = dl.select_one("dt a[href*='articleNo=']")
        if a is None:
            continue
        qs = parse_qs(urlparse(a["href"].replace("&amp;", "&")).query)
        if "articleNo" not in qs:
            continue
        no = int(qs["articleNo"][0])
        title = re.sub(r"\s+", " ", a.get_text(" ")).strip()
        tag_el = dl.select_one(".c-board-list-category")
        tag = tag_el.get_text(strip=True).strip("[]") if tag_el else None
        date = None
        info = [li.get_text(" ", strip=True) for li in dl.select("dd.board-list-content-info li")]
        for txt in info:
            m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", txt)
            if m:
                date = datetime(int(m[1]), int(m[2]), int(m[3]), 9, 0, tzinfo=KST)
        if date is None:
            continue
        items.append(
            ListItem(
                article_no=no,
                url=view_url.format(article_no=no),
                title=title,
                posted_at=date,
                tag=tag,
                pinned="공지" in info[:1],
            )
        )
    return items


def parse_view(html: str, page_url: str) -> tuple[str, str, list[str]]:
    """(본문 html, 본문 text, 첨부 PDF 주소)"""
    soup = BeautifulSoup(html, "lxml")
    body = (
        soup.select_one(".fr-view")
        or soup.select_one(".board-view-content-wrap")
        or soup.select_one(".board_view")
    )
    if body is None:
        return "", "", []
    body_html = str(body)
    text = clean_text(BeautifulSoup(body_html, "lxml"))
    pdfs: list[str] = []
    for a in soup.select("a[href*='mode=download']"):
        name = a.get_text(" ", strip=True).lower()
        if name.endswith(".pdf"):
            pdfs.append(urljoin(page_url, a["href"].replace("&amp;", "&")))
    return body_html, text, pdfs


def pdf_text(data: bytes) -> str:
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return "\n".join((p.extract_text() or "") for p in pdf.pages[:40]).strip()
    except Exception:  # noqa: BLE001
        return ""


class BoardSource:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.id: str = cfg["id"]

    async def list_urls(self, f: Fetcher) -> list[ListItem]:
        items: dict[int, ListItem] = {}
        for page in range(int(self.cfg.get("pages", 1))):
            r = await f.get(self.cfg["list_url"].format(offset=page * 10))
            if r is None:
                continue
            for it in parse_list(r.text, self.cfg["view_url"]):
                items.setdefault(it.article_no, it)
        return list(items.values())

    async def fetch(self, f: Fetcher, item: ListItem) -> RawDoc | None:
        r = await f.get(item.url)
        if r is None:
            return None
        body_html, text, pdfs = parse_view(r.text, item.url)
        for u in pdfs[:3]:
            pr = await f.get(u, max_bytes=PDF_MAX)
            if pr is not None:
                t = pdf_text(pr.content)
                if t:
                    text += "\n\n[첨부 PDF]\n" + t
        return RawDoc(
            source=self.id,
            url=item.url,
            title=item.title,
            posted_at=item.posted_at,
            html=body_html,
            text=text,
            tag=item.tag,
        )


def parse_calendar(html: str) -> list[dict[str, Any]]:
    """학사일정 페이지의 articleText(JSON)에서 {title, start, end}를 뽑는다."""
    import html as htmllib
    import json

    soup = BeautifulSoup(html, "lxml")
    ta = soup.select_one("textarea[name=articleText]")
    if ta is None:
        return []
    data = json.loads(htmllib.unescape(ta.get_text()))
    out: list[dict[str, Any]] = []
    for key, groups in data.items():
        m = re.match(r"bachelor_(\d+)", key)
        if not m:
            continue
        mon = m.group(1)
        for g in groups:
            for i in range(int(g.get("size", 0))):
                sd, ed, con = g.get(f"sd_{mon}_{i}"), g.get(f"ed_{mon}_{i}"), g.get(f"con_{mon}_{i}")
                if not sd or not con:
                    continue
                start = datetime.combine(datetime.fromisoformat(sd).date(), time(0, 0), tzinfo=KST)
                end_d = datetime.fromisoformat(ed).date() if ed else start.date()
                end = datetime.combine(end_d, time(23, 59), tzinfo=KST)
                out.append({"title": con.strip(), "start": start.isoformat(), "end": end.isoformat()})
    out.sort(key=lambda x: (x["start"], x["title"]))
    return out
