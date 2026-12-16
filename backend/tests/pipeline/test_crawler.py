"""수집·정리 파이프라인 (README 11.3, 11.5). # 학교 소식, M-02, M-12, M-13"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import asyncpg
import httpx
import pytest
import respx

from skkey.llm.fake import FakeLLM, extract_deadline, is_corporate, posting_category, topics_for
from skkey.pipeline.collect.crawler import content_hash, crawl_board, parse_curriculum
from skkey.pipeline.collect.fetcher import Fetcher
from skkey.pipeline.collect.sources.board import parse_calendar, parse_list, parse_view
from skkey.pipeline.process.chunk_embed import chunk_text
from skkey.pipeline.process.cleanup import resolve_category
from tests.conftest import PIPE_DSN  # noqa: I001

FX = Path(__file__).resolve().parents[1] / "fixtures" / "html"
KST = timezone(timedelta(hours=9))
VIEW = "https://cse.skku.edu/cse/notice.do?mode=view&articleNo={article_no}"


@pytest.mark.parametrize("name", ["skku_notice_list", "cse_notice_list", "cse_recruit_list", "cse_job_list", "cse_contest_list"])
def test_list_snapshots_parse_100pct(name: str) -> None:
    """저장한 페이지 스냅샷 100%가 기대한 제목·날짜·URL로 파싱된다."""
    expected = json.loads((FX / "expected_lists.json").read_text(encoding="utf-8"))[name]
    got = parse_list((FX / f"{name}.html").read_text(encoding="utf-8"), VIEW)
    assert len(got) == len(expected) and len(got) >= 10
    for g, e in zip(got, expected, strict=True):
        assert g.article_no == e["article_no"]
        assert g.title == e["title"]
        assert g.posted_at.date().isoformat() == e["date"]
        assert g.tag == e["tag"]
        assert g.url == VIEW.format(article_no=e["article_no"])


def test_view_snapshots() -> None:
    html, text, pdfs = parse_view((FX / "cse_notice_view.html").read_text(encoding="utf-8"), VIEW.format(article_no=228439))
    assert "연구논문작품시스템" in text and "<script" not in html
    html, text, pdfs = parse_view((FX / "skku_notice_view.html").read_text(encoding="utf-8"),
                                  "https://www.skku.edu/skku/campus/skk_comm/notice01.do?mode=view&articleNo=141887")
    assert text and len(pdfs) == 1 and pdfs[0].startswith("https://www.skku.edu/") and "attachNo=119125" in pdfs[0]


def test_calendar_snapshot() -> None:
    items = parse_calendar((FX / "academic_calendar.html").read_text(encoding="utf-8"))
    assert len(items) > 50
    assert any("수강" in i["title"] for i in items)
    assert all(i["start"] <= i["end"] for i in items)


def test_cleanup_reads_midnight_2400_as_2359() -> None:
    from skkey.pipeline.process.cleanup import _dt

    assert _dt("2026-10-16T24:00:00+09:00") == datetime(2026, 10, 16, 23, 59, tzinfo=timezone(timedelta(hours=9)))
    assert _dt("2026-10-16T24:00+09:00") == datetime(2026, 10, 16, 23, 59, tzinfo=timezone(timedelta(hours=9)))
    assert _dt("not a date") is None


def test_chunking() -> None:
    text = "\n".join(f"문단 {i} " + "가" * 300 for i in range(10))
    chunks = chunk_text(text)
    assert all(len(c) <= 900 for c in chunks) and len(chunks) >= 4
    assert chunk_text("") == []


def test_category_resolution() -> None:
    skku = {"category_from_tag": {"학사": "school", "장학": "scholarship"}, "llm_reclassify": ["club", "freshman"]}
    assert resolve_category(skku, "장학", "school") == "scholarship"
    assert resolve_category(skku, "학사", "club") == "club"
    assert resolve_category(skku, "학사", "department") == "school"
    dept = {"category_hint": "department"}
    assert resolve_category(dept, None, "school") == "department"
    assert resolve_category(dept, None, "scholarship") == "scholarship"


def test_rule_extractors() -> None:
    posted = datetime(2026, 11, 3, 9, tzinfo=KST)
    assert extract_deadline("■ 접수기간\n2026.11.09.(월) - 2026.11.30.(월)", posted) == datetime(2026, 11, 30, 23, 59, tzinfo=KST)
    assert extract_deadline("신청 기한: 11월 16일(월) 오후 1시까지", posted) == datetime(2026, 11, 16, 13, 0, tzinfo=KST)
    assert extract_deadline("행사 일시: 11월 20일(금) 14:00", posted) is None
    assert extract_deadline("[회사] 채용 (~11/18)\n본문", posted) == datetime(2026, 11, 18, 23, 59, tzinfo=KST)
    assert "AI·머신러닝" not in topics_for("email 공지")
    assert "AI·머신러닝" in topics_for("생성형 AI 특강")
    assert is_corporate("[삼성메디슨] 신입사원 채용") and not is_corporate("[소프트웨어학과] 학부연구생 모집")
    assert posting_category("[MCL 주식회사]UI 인턴모집", "") is None
    assert posting_category("○○연구실 학부연구생 모집", "") == "undergrad_researcher"


def _list_page(items: list[tuple[int, str, str]]) -> str:
    lis = "".join(
        f'<li><dl class="board-list-content-wrap"><dt class="board-list-content-title"><span class="c-board-list-category">[학사]</span>'
        f'<a href="?mode=view&amp;articleNo={no}">{title}</a></dt><dd class="board-list-content-info"><ul><li>번호</li>'
        f'<li>학과</li><li>{date}</li></ul></dd></dl></li>' for no, title, date in items)
    return f'<ul class="board-list-wrap">{lis}</ul>'


async def test_crawl_dedupe_and_robots(su: asyncpg.Pool) -> None:
    """다시 돌려도 중복 행 0건, robots.txt가 막은 주소 요청 0건."""
    now = datetime.now(KST).date().isoformat()
    cfg = {"id": "test_board", "kind": "board", "pages": 1,
           "list_url": "https://board.test/list.do?offset={offset}", "view_url": "https://board.test/view.do?articleNo={article_no}"}
    blocked_cfg = {**cfg, "id": "test_blocked", "list_url": "https://blocked.test/list.do?offset={offset}",
                   "view_url": "https://blocked.test/view.do?articleNo={article_no}"}
    async with respx.mock(assert_all_called=False) as rx:
        rx.get("https://board.test/robots.txt").mock(return_value=httpx.Response(200, text="User-agent: *\nDisallow: /private\n"))
        rx.get("https://blocked.test/robots.txt").mock(return_value=httpx.Response(200, text="User-agent: *\nDisallow: /\n"))
        rx.get("https://board.test/list.do?offset=0").mock(return_value=httpx.Response(
            200, text=_list_page([(1, "첫 글", now), (2, "둘째 글", now), (1, "첫 글", now)])))
        views = rx.get(url__regex=r"https://board\.test/view\.do\?articleNo=\d+").mock(
            return_value=httpx.Response(200, text='<div class="fr-view"><p>신청 마감: 2099.12.31.(목)</p></div>'))
        blocked = rx.get(url__regex=r"https://blocked\.test/(list|view).*").mock(return_value=httpx.Response(200, text=""))
        from skkey.db.pool import create_pool

        pool = await create_pool(PIPE_DSN, 1, 1)
        conn = await pool.acquire()
        try:
            f = Fetcher("SKKEY-test", rate_per_host=1000)
            s1 = await crawl_board(conn, f, cfg, set(), 14, None)
            s2 = await crawl_board(conn, f, cfg, set(), 14, None)
            s3 = await crawl_board(conn, f, blocked_cfg, set(), 14, None)
            await f.close()
            n = await conn.fetchval("select count(*) from knowledge.raw_documents where source = 'test_board'")
            assert s1["new"] == 2 and s2["new"] == 0 and s2["same"] == 2 and n == 2
            assert views.call_count == 4
            assert blocked.call_count == 0 and s3["listed"] == 0 and f.blocked >= 1
        finally:
            await conn.execute("delete from knowledge.raw_documents where source in ('test_board','test_blocked')")
            await pool.release(conn)
            await pool.close()


def test_content_hash_normalizes_whitespace() -> None:
    assert content_hash("a  b\n c") == content_hash("a b c")


def test_curriculum_parse() -> None:
    html = ('<table class="skku-table"><tbody><tr><td>SWE2001</td><td>시스템프로그램</td><td>3</td><td>6</td><td>전공</td>'
            '<td>학사</td><td>2</td><td></td><td>한</td><td>Yes</td></tr><tr><td colspan="10">설명</td></tr>'
            '<tr><td>AAI2011</td><td>x</td><td>3</td><td>6</td><td>전공</td><td>학사</td><td></td><td></td><td>한</td><td>Yes</td></tr>'
            "</tbody></table>")
    got = parse_curriculum(html, ["SWE", "ESW"])
    assert [c["code"] for c in got] == ["SWE2001"] and got[0]["credit"] == 3.0


async def test_process_notice_event_posting_task(su: asyncpg.Pool, make_student) -> None:  # type: ignore[no-untyped-def]
    """정리: 공지·행사·청크, 공고는 detect_postings 출처만, 졸업요건 변경은 운영자 확인 작업."""
    from skkey.pipeline.process.cleanup import save_notice

    admin = await make_student(email="admin-test@g.skku.edu")
    llm = FakeLLM()
    url = "https://test.skkey/process/1"
    async with su.acquire() as c:
        try:
            raw = await c.fetchrow(
                """insert into knowledge.raw_documents (source, url, title, posted_at, text, content_hash, meta)
                   values ('cse_recruit', $1, '○○연구실 학부연구생 모집 및 졸업요건 변경 안내', now(), $2, 'h', '{}') returning *""",
                url, "학부연구생을 모집합니다.\n연구 분야: 머신러닝\n모집 인원: 2명\n지원 방법: 이메일 제출\n신청 마감: 2099.12.31.(목) 18:00\n"
                     "일시: 2099.12.20.(일) 14:00 특강 겸 설명회")
            raw = dict(raw)
            raw["meta"] = {}
            from skkey.llm.base import Prompt
            from skkey.llm.schemas import CleanupOut

            notices = [{"id": raw["raw_id"], "hint": "department", "title": raw["title"], "posted_at": raw["posted_at"].isoformat(),
                        "body": raw["text"]}]
            out = await llm.generate_json("cleanup", Prompt("cleanup", {"notices": notices}), CleanupOut)
            assert out is not None
            stats = {"notices": 0, "events": 0, "postings": 0, "tasks": 0}
            src = {"id": "cse_recruit", "category_hint": "department", "detect_postings": True, "detect_grad_change": True}
            async with c.transaction():
                await save_notice(c, llm, raw, src, out.items[0], admin.user_id, stats)
            n = await c.fetchrow("select * from knowledge.notices where url = $1", url)
            assert n["category"] == "department" and n["deadline"] is not None and len(n["summary"]) <= 60
            p = await c.fetchrow("select * from private.postings where source_url = $1", url)
            assert p["category"] == "undergrad_researcher" and p["headcount"] == "2명"
            assert await c.fetchval("select count(*) from private.reports where kind='task' and ref_url = $1", url) == 1
            assert await c.fetchval("select count(*) from knowledge.knowledge_chunks where source_url = $1 and doc_type='notice'", url) >= 1
            # 다시 정리해도 중복 없음
            async with c.transaction():
                await save_notice(c, llm, raw, src, out.items[0], admin.user_id, stats)
            assert await c.fetchval("select count(*) from knowledge.notices where url = $1", url) == 1
            assert await c.fetchval("select count(*) from private.reports where kind='task' and ref_url = $1", url) == 1
        finally:
            await c.execute("delete from private.reports where ref_url = $1", url)
            await c.execute("delete from private.postings where source_url = $1", url)
            await c.execute("delete from knowledge.knowledge_chunks where source_url = $1", url)
            await c.execute("delete from knowledge.notices where url = $1", url)
            await c.execute("delete from knowledge.raw_documents where url = $1", url)


async def test_m02_target() -> None:
    from skkey.metrics.evaluate import m02

    r = await m02(FakeLLM())
    assert r["sample"] == 50 and r["value"] >= 90, r["failures"]


async def test_links_check_job(su: asyncpg.Pool) -> None:
    from skkey.pipeline.collect.links_check import check

    async with respx.mock(assert_all_called=False) as rx:
        rx.head("https://ok.test/").mock(return_value=httpx.Response(405))
        rx.get("https://ok.test/").mock(return_value=httpx.Response(200))
        rx.head("https://dead.test/").mock(return_value=httpx.Response(404))
        rx.get("https://dead.test/").mock(return_value=httpx.Response(404))
        async with httpx.AsyncClient() as c:
            assert await check(c, "https://ok.test/") is True
            assert await check(c, "https://dead.test/") is False


def _args(**kw: object) -> SimpleNamespace:
    return SimpleNamespace(limit=None, source=None, group="frequent", semester=None, **kw)
