"""2단계: 학교 소식, 꼭 알아야 할 것, 바로가기, 학사 마감 (README 3.4, 3.9). # M-12, M-13, M-16"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

import asyncpg
import httpx

from tests.conftest import pipeline_settings  # noqa: I001


async def _notices(su: asyncpg.Pool, tag: str, n: int, category: str = "club") -> list[int]:
    ids = []
    async with su.acquire() as c:
        for i in range(n):
            ids.append(await c.fetchval(
                """insert into knowledge.notices (category, title, summary, posted_at, url, source)
                   values ($1, $2, $3, now() + interval '1 day' + ($4 || ' minutes')::interval, $5, 'skku_notice/학사')
                   returning notice_id""",
                category, f"{tag} 동아리 모집 {i}", f"{tag} 요약 {i}", str(i), f"https://test.skkey/{tag}/{i}"))
    return ids


async def _cleanup(su: asyncpg.Pool, ids: list[int]) -> None:
    async with su.acquire() as c:
        await c.execute("delete from knowledge.notices where notice_id = any($1::bigint[])", ids)


async def test_news_list_search_cursor_same_for_students(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    tag = uuid.uuid4().hex[:8]
    ids = await _notices(su, tag, 25)
    try:
        a, b = await make_student(), await make_student()
        r = await client.get("/notices", headers=a.h, params={"category": "club", "q": tag})
        page1 = r.json()
        assert len(page1["items"]) == 20 and page1["next_cursor"]
        assert page1["items"][0]["title"] == f"{tag} 동아리 모집 24"  # 최신순
        page2 = (await client.get("/notices", headers=a.h, params={"category": "club", "q": tag,
                                                                   "cursor": page1["next_cursor"]})).json()
        assert len(page2["items"]) == 5 and page2["next_cursor"] is None
        assert {i["notice_id"] for i in page1["items"] + page2["items"]} == set(ids)
        rb = (await client.get("/notices", headers=b.h, params={"category": "club", "q": tag})).json()
        assert rb == page1  # 목록이 학생마다 같다
        assert all(i["url"].startswith("https://") for i in page1["items"])  # 원문 링크
        assert (await client.get("/notices", headers=a.h, params={"category": "nope"})).status_code == 422
    finally:
        await _cleanup(su, ids)


async def test_must_know_admin_flow(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    tag = uuid.uuid4().hex[:8]
    ids = await _notices(su, tag, 2, "school")
    try:
        admin = await make_student(email="admin-test@g.skku.edu")
        s = await make_student()
        now = datetime.now(UTC)
        body = {"must_from": (now - timedelta(hours=1)).isoformat(), "must_to": (now + timedelta(days=3)).isoformat()}
        assert (await client.put(f"/admin/must-know/{ids[0]}", headers=s.h, json=body)).status_code == 403
        assert (await client.put(f"/admin/must-know/{ids[0]}", headers=admin.h, json=body)).status_code == 200
        later = {"must_from": (now + timedelta(days=2)).isoformat(), "must_to": (now + timedelta(days=4)).isoformat()}
        assert (await client.put(f"/admin/must-know/{ids[1]}", headers=admin.h, json=later)).status_code == 200
        home = (await client.get("/home", headers=s.h)).json()
        shown = [i["notice_id"] for i in home["must_know"]["items"]]
        assert ids[0] in shown and ids[1] not in shown and len(shown) <= 5
        adm = (await client.get("/admin/notices", headers=admin.h, params={"q": tag})).json()
        assert {n["notice_id"] for n in adm["current"]} >= {ids[0]} and {n["notice_id"] for n in adm["scheduled"]} >= {ids[1]}
        assert adm["items"][0]["is_academic"]
        assert (await client.delete(f"/admin/must-know/{ids[0]}", headers=admin.h)).status_code == 200
        shown = [i["notice_id"] for i in (await client.get("/must-know", headers=s.h)).json()["items"]]
        assert ids[0] not in shown
        bad = {"must_from": body["must_to"], "must_to": body["must_from"]}
        assert (await client.put(f"/admin/must-know/{ids[0]}", headers=admin.h, json=bad)).status_code == 422
    finally:
        await _cleanup(su, ids)


async def test_links_hide_dead_for_students(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    admin = await make_student(email="admin-test@g.skku.edu")
    s = await make_student()
    r = await client.post("/admin/links", headers=admin.h, json={"name": "끊긴 링크 시험", "url": "https://dead.test/"})
    lid = r.json()["link_id"]
    try:
        async with su.acquire() as c:
            await c.execute("update private.links set is_alive = false, last_checked_at = now() where link_id = $1", lid)
        assert lid not in [x["link_id"] for x in (await client.get("/links", headers=s.h)).json()["items"]]
        admin_links = (await client.get("/admin/links", headers=admin.h)).json()["items"]
        assert any(x["link_id"] == lid and x["is_alive"] is False for x in admin_links)  # 관리자 화면에서 강조
        r = await client.patch(f"/admin/links/{lid}", headers=admin.h, json={"url": "https://fixed.test/"})
        assert r.json()["is_alive"] is None
    finally:
        await client.delete(f"/admin/links/{lid}", headers=admin.h)


async def test_academic_tasks_job(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    """학사 마감 → 학생 할 일(새로 생긴 항목만)."""
    from skkey.pipeline.collect.academic import run

    s = await make_student(student_no="2025123456")
    now = datetime.now(timezone(timedelta(hours=9)))
    url = "https://test.skkey/calendar"
    import json

    cal = [{"title": "수강신청 정정 기간", "start": (now + timedelta(days=3)).isoformat(),
            "end": (now + timedelta(days=5)).isoformat()},
           {"title": "개강", "start": (now + timedelta(days=9)).isoformat(), "end": (now + timedelta(days=9)).isoformat()}]
    async with su.acquire() as c:
        await c.execute("""insert into knowledge.raw_documents (source, url, title, text, content_hash, fetched_at)
                           values ('academic_calendar', $1, '학사일정', $2, 'x', now() + interval '1 hour')""",
                        url, json.dumps(cal, ensure_ascii=False))
    try:
        st = pipeline_settings()
        r1 = await run(st, SimpleNamespace())
        r2 = await run(st, SimpleNamespace())
        assert r1["added"] >= 1 and r2["added"] == 0
        titles = [t["title"] for t in (await client.get("/tasks", headers=s.h)).json()["items"] if t["source"] == "academic"]
        assert "[학사] 수강신청 정정 기간" in titles and "[학사] 개강" not in titles
    finally:
        async with su.acquire() as c:
            await c.execute("delete from knowledge.raw_documents where url = $1", url)
