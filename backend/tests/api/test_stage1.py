"""1단계: 로그인·가입, 할 일, 오늘의 플랜, i-Campus, 권한 (README 3.1~3.3). # 로그인·가입 M-14·M-15, 할 일 M-01·M-03"""

from __future__ import annotations

import asyncio
import re
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import httpx
import respx

from tests.conftest import API_DSN, make_token, pipeline_settings

EVAL = Path(__file__).resolve().parents[3] / "evaluation" / "deadlines"


def iso(d: datetime) -> str:
    return d.astimezone(UTC).isoformat().replace("+00:00", "Z")


NOW = datetime.now(UTC)


async def test_onboarding_validation(client: httpx.AsyncClient, make_student) -> None:  # type: ignore[no-untyped-def]
    s = await make_student(onboard=False)
    base = {"consent": True, "student_no": "2026123456", "interests": ["보안"]}
    for bad in ({**base, "consent": False}, {**base, "student_no": "1926123456"}, {**base, "student_no": "20261234"},
                {**base, "interests": []}, {**base, "interests": ["없는 분야"]},
                {**base, "interests": ["보안", "창업", "AI·머신러닝", "웹·앱 개발", "봉사·교류", "연구·대학원"]}):
        r = await client.post("/me/onboarding", headers=s.h, json=bad)
        assert r.status_code == 422, bad
        assert r.json()["error"]["code"] == "validation_error"
    t0 = time.perf_counter()
    r = await client.post("/me/onboarding", headers=s.h, json=base)
    assert r.status_code == 201 and time.perf_counter() - t0 < 2.0  # 가입 요청 2초 안
    me = (await client.get("/me", headers=s.h)).json()
    assert me["onboarded"] and me["student_no"] == "2026123456" and me["admission_year"] == 2026
    assert me["role"] == "student" and me["chat_remaining_today"] == 20
    mem = (await client.get("/memory", headers=s.h)).json()["items"]
    assert {m["key"] for m in mem if m["source"] == "signup"} >= {"student_no", "admission_year", "interests"}
    tasks = (await client.get("/tasks", headers=s.h)).json()["items"]
    assert any(t["source"] == "academic" for t in tasks)  # 올해 입학생은 신입생 체크리스트


async def test_admin_role_from_env(client: httpx.AsyncClient, make_student) -> None:  # type: ignore[no-untyped-def]
    a = await make_student(email="admin-test@g.skku.edu")
    s = await make_student()
    assert (await client.get("/me", headers=a.h)).json()["role"] == "admin"
    assert (await client.get("/admin/metrics", headers=a.h)).status_code == 200
    r = await client.get("/admin/metrics", headers=s.h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"


async def test_task_crud_and_rules(client: httpx.AsyncClient, make_student) -> None:  # type: ignore[no-untyped-def]
    s = await make_student()
    r = await client.post("/tasks", headers=s.h, json={"title": "과거", "kind": "quiz", "due_at": iso(NOW - timedelta(hours=1))})
    assert r.status_code == 422
    t0 = time.perf_counter()
    r = await client.post("/tasks", headers=s.h, json={"title": "레포트", "kind": "assignment", "due_at": iso(NOW + timedelta(hours=5))})
    assert r.status_code == 201 and time.perf_counter() - t0 < 2.0
    task = r.json()
    assert task["estimated_minutes"] == 120 and task["display_state"] == "imminent" and task["deletable"]
    tid = task["task_id"]
    r = await client.patch(f"/tasks/{tid}", headers=s.h, json={"status": "done"})
    assert r.json()["status"] == "done" and r.json()["done_at"]
    r = await client.patch(f"/tasks/{tid}", headers=s.h, json={"status": "todo"})
    assert r.json()["status"] == "todo" and r.json()["done_at"] is None
    r = await client.patch(f"/tasks/{tid}", headers=s.h, json={"estimated_minutes": 45})
    assert r.json()["estimated_minutes"] == 45
    assert (await client.patch(f"/tasks/{tid}", headers=s.h, json={"estimated_minutes": 700})).status_code == 422
    assert (await client.delete(f"/tasks/{tid}", headers=s.h)).status_code == 204
    assert (await client.delete(f"/tasks/{tid}", headers=s.h)).status_code == 404


async def test_academic_task_not_deletable(client: httpx.AsyncClient, make_student) -> None:  # type: ignore[no-untyped-def]
    s = await make_student(student_no="2026111111")
    acad = [t for t in (await client.get("/tasks", headers=s.h)).json()["items"] if t["source"] == "academic"]
    assert acad and not acad[0]["deletable"]
    r = await client.delete(f"/tasks/{acad[0]['task_id']}", headers=s.h)
    assert r.status_code == 403
    r = await client.patch(f"/tasks/{acad[0]['task_id']}", headers=s.h, json={"status": "done"})
    assert r.status_code == 200  # 체크만


async def test_home_banner_plan_and_500_tasks(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    s = await make_student()
    async with su.acquire() as c:
        # 500개 저장 가능
        await c.executemany(
            "insert into private.tasks (user_id, source, title, kind, due_at, external_uid) values ($1,'manual',$2,'quiz',$3,$4)",
            [(s.user_id, f"bulk {i}", NOW + timedelta(days=60, minutes=i), f"bulk:{i}") for i in range(496)],
        )
        await c.execute(
            """insert into private.tasks (user_id, source, title, kind, due_at, external_uid, status, done_at) values
               ($1,'manual','지연된 과제','assignment',$2,'x1','todo',null),
               ($1,'manual','오늘 밤 퀴즈','quiz',$3,'x2','todo',null),
               ($1,'manual','완료한 강의','lecture',$4,'x3','done',$5),
               ($1,'manual','모레 강의','lecture',$6,'x4','todo',null)""",
            s.user_id, NOW - timedelta(hours=3), NOW + timedelta(hours=6), NOW + timedelta(hours=2), NOW,
            NOW + timedelta(days=2, hours=1),
        )
    t0 = time.perf_counter()
    home = (await client.get("/home", headers=s.h)).json()
    assert time.perf_counter() - t0 < 3.0
    assert all(home[k]["status"] in ("ok", "preparing", "empty") for k in home)
    b = home["banner"]
    assert b["imminent"] >= 1 and b["overdue"] >= 1
    titles = [t["title"] for t in home["tasks"]["items"]]
    assert "오늘 밤 퀴즈" in titles and "완료한 강의" in titles  # 오늘 마감·오늘 완료가 클릭 없이 보인다
    plan_ids = [p["task_id"] for p in home["plan"]["items"]]
    by_title = {t["title"]: t["task_id"] for t in home["tasks"]["items"]}
    assert plan_ids.index(by_title["오늘 밤 퀴즈"]) < plan_ids.index(by_title["지연된 과제"]) < plan_ids.index(by_title["모레 강의"])
    assert by_title["완료한 강의"] not in plan_ids
    all_tasks = (await client.get("/tasks", headers=s.h)).json()["items"]
    assert len(all_tasks) == 500
    t0 = time.perf_counter()
    r = await client.post("/plan/reset", headers=s.h)
    assert r.status_code == 200 and time.perf_counter() - t0 < 5.0
    assert [p["task_id"] for p in r.json()["plan"]["items"]] == plan_ids


async def test_candidates(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    s = await make_student()
    tag = uuid.uuid4().hex[:8]
    async with su.acquire() as c:
        ids = [await c.fetchval(
            """insert into knowledge.notices (category, title, summary, posted_at, url, deadline)
               values ('scholarship', $1, '요약', now() - interval '1 day', $2, now() + interval '5 days') returning notice_id""",
            f"장학 신청 {tag}-{i}", f"https://test.skkey/{tag}/{i}") for i in range(2)]
    try:
        cands = (await client.get("/tasks/candidates", headers=s.h)).json()
        assert {c["notice_id"] for c in cands} >= set(ids)
        r = await client.post(f"/tasks/candidates/{ids[0]}/accept", headers=s.h)
        assert r.status_code == 201 and r.json()["source"] == "notice" and r.json()["deletable"]
        r2 = await client.post(f"/tasks/candidates/{ids[0]}/accept", headers=s.h)
        assert r2.json()["task_id"] == r.json()["task_id"]
        assert (await client.post(f"/tasks/candidates/{ids[1]}/dismiss", headers=s.h)).status_code == 200
        left = {c["notice_id"] for c in (await client.get("/tasks/candidates", headers=s.h)).json()}
        assert not (left & set(ids))
        assert (await client.post("/tasks/candidates/999999999/accept", headers=s.h)).status_code == 404
    finally:
        async with su.acquire() as c:
            await c.execute("delete from knowledge.notices where notice_id = any($1::bigint[])", ids)


SNAPSHOT_TAKEN = datetime(2026, 11, 2, tzinfo=UTC)  # icampus_snapshot.ics를 받은 날 (metrics.evaluate.m01과 같다)


def snapshot_as_of_today() -> str:
    """스냅숏의 일정 날짜를 '오늘 받은 것처럼' 옮긴다.

    ics 가져오기는 오늘 -14일 ~ +120일 일정만 받으므로(services/ics.py), 날짜를 고정해 두면
    날이 지날수록 이 시험이 깨진다(2026-12에 실제로 깨짐). 일정 사이의 간격은 그대로 둔다.
    """
    shift = timedelta(days=(datetime.now(UTC) - SNAPSHOT_TAKEN).days)

    def move(m: re.Match[str]) -> str:
        raw = m.group(2)
        if raw.startswith("19"):  # VTIMEZONE 기준일(1970)은 그대로
            return m.group(0)
        fmt = "%Y%m%dT%H%M%S" if "T" in raw else "%Y%m%d"
        moved = (datetime.strptime(raw.rstrip("Z"), fmt) + shift).strftime(fmt)
        return m.group(1) + moved + ("Z" if raw.endswith("Z") else "")

    text = (EVAL / "icampus_snapshot.ics").read_bytes().decode()
    return re.sub(r"^((?:DTSTART|DTEND)[^:\r\n]*:)(\d{8}(?:T\d{6}Z?)?)", move, text, flags=re.M)


async def test_ics_link_and_sync(client: httpx.AsyncClient, make_student, su: asyncpg.Pool, app) -> None:  # type: ignore[no-untyped-def]
    async with respx.mock(assert_all_called=False) as rx:
        s = await make_student()
        feed = "https://canvas.test/feeds/calendars/user_x.ics"
        route = rx.get(feed).mock(return_value=httpx.Response(200, content=snapshot_as_of_today().encode()))
        rx.get("https://canvas.test/bad.ics").mock(return_value=httpx.Response(200, content=b"<html></html>"))
        assert (await client.put("/me/ics-link", headers=s.h, json={"url": "https://canvas.test/bad.ics"})).json()["error"]["code"] == "ics_fetch_failed"
        assert (await client.put("/me/ics-link", headers=s.h, json={"url": "http://canvas.test/x.ics"})).status_code == 422
        r = await client.put("/me/ics-link", headers=s.h, json={"url": feed})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ics_connected"] and body["imported"] >= 60
        me = (await client.get("/me", headers=s.h)).json()
        assert me["ics_connected"] and "url" not in str(me).lower().replace("source_url", "")
        async with su.acquire() as c:
            enc = await c.fetchval("select encrypted_url from private.ics_links where user_id = $1", s.user_id)
        assert feed not in enc  # 암호화 저장
        # 원본에서 일정 하나가 사라지면 다음 동기화 때 미완료 할 일이 지워진다 (11.4)
        ics = snapshot_as_of_today()
        start = ics.index("BEGIN:VEVENT\r\nUID:event-assignment-1001")
        end = ics.index("END:VEVENT", start) + len("END:VEVENT\r\n")
        route.mock(return_value=httpx.Response(200, content=(ics[:start] + ics[end:]).encode()))
        from skkey.pipeline.collect.ics_sync import run as ics_run

        st = pipeline_settings()
        stats = await ics_run(st, None)
        assert stats["failed"] == 0 and stats["removed"] >= 1
        uids = {t["title"] for t in (await client.get("/tasks", headers=s.h)).json()["items"]}
        assert "과제 2" not in uids and "과제 1" in uids
        # 동기화가 실패해도 다른 칸은 정상, 할 일 칸에 마지막 동기화 시각과 오류
        route.mock(return_value=httpx.Response(500))
        await ics_run(st, None)
        home = (await client.get("/home", headers=s.h)).json()
        assert home["tasks"]["status"] == "ok" and home["tasks"]["sync_error"] == "fetch_failed"
        assert home["tasks"]["last_synced_at"] is not None and home["plan"]["status"] == "ok"
        # 연결 해제: 미완료 ics 할 일 삭제, 완료한 것은 남김
        items = (await client.get("/tasks", headers=s.h)).json()["items"]
        done_one = next(t for t in items if t["source"] == "ics")
        await client.patch(f"/tasks/{done_one['task_id']}", headers=s.h, json={"status": "done"})
        assert (await client.delete("/me/ics-link", headers=s.h)).status_code == 200
        left = [t for t in (await client.get("/tasks", headers=s.h)).json()["items"] if t["source"] == "ics"]
        assert [t["task_id"] for t in left] == [done_one["task_id"]]


async def test_other_student_access_denied(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    """다른 학생 데이터 읽기 0건 (API 404 + DB RLS)."""
    a = await make_student()
    b = await make_student()
    t = (await client.post("/tasks", headers=a.h, json={"title": "A의 일", "kind": "quiz", "due_at": iso(NOW + timedelta(days=1))})).json()
    mem = (await client.get("/memory", headers=a.h)).json()["items"]
    await client.post("/reports", headers=a.h, json={"content": "A의 신고"})
    assert (await client.patch(f"/tasks/{t['task_id']}", headers=b.h, json={"status": "done"})).status_code == 404
    assert (await client.delete(f"/tasks/{t['task_id']}", headers=b.h)).status_code == 404
    assert (await client.patch(f"/memory/{mem[0]['memory_id']}", headers=b.h, json={"content": "x"})).status_code == 404
    assert (await client.delete(f"/memory/{mem[0]['memory_id']}", headers=b.h)).status_code == 404
    assert all(x["title"] != "A의 일" for x in (await client.get("/tasks", headers=b.h)).json()["items"])
    assert (await client.get("/reports/mine", headers=b.h)).json()["items"] == []
    conn = await asyncpg.connect(API_DSN, statement_cache_size=0)
    try:
        async with conn.transaction():
            await conn.execute("select set_config('app.user_id', $1, true), set_config('app.role', 'student', true)", b.user_id)
            for table in ("tasks", "memory", "reports", "transcripts", "roadmaps", "recommendations", "chat_messages",
                          "ics_links", "candidate_dismissals", "users"):
                n = await conn.fetchval(f"select count(*) from private.{table} where user_id = $1", a.user_id)
                assert n == 0, table
            # 쓰기도 거부
            res = await conn.execute("update private.tasks set title = 'hack' where user_id = $1", a.user_id)
            assert res.endswith(" 0")
    finally:
        await conn.close()


async def test_session_expiry_and_return(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    s = await make_student()
    old_login = time.time() - 9 * 86400
    old = make_token(s.user_id, s.email, auth_time=old_login)
    async with su.acquire() as c:
        await c.execute("update private.users set last_seen_at = now() - interval '8 days', cards_generated_at = now() where user_id = $1", s.user_id)
    r = await client.get("/home", headers={"Authorization": f"Bearer {old}"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "session_expired"
    fresh = make_token(s.user_id, s.email)  # 다시 로그인
    r = await client.get("/home", headers={"Authorization": f"Bearer {fresh}"})
    assert r.status_code == 200
    async with su.acquire() as c:
        row = await c.fetchrow("select last_seen_at, cards_requested_at from private.users where user_id = $1", s.user_id)
        logins = await c.fetchval("select count(*) from private.metric_logs where metric_id = 'login' and created_at > now() - interval '1 minute'")
    assert row["last_seen_at"] > datetime.now(UTC) - timedelta(minutes=1)
    assert row["cards_requested_at"] is not None  # 복귀 시 카드 즉시 생성 예약
    assert logins >= 1


async def test_withdrawal_removes_private_rows(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    s = await make_student()
    await client.post("/tasks", headers=s.h, json={"title": "x", "kind": "quiz", "due_at": iso(NOW + timedelta(days=1))})
    await client.post("/reports", headers=s.h, json={"content": "신고"})
    r = await client.delete("/me", headers=s.h)
    assert r.status_code == 204
    from skkey.db.repos.users import count_private_rows

    async with su.acquire() as c:
        assert await count_private_rows(c, s.user_id) == 0
    r = await client.get("/home", headers=s.h)
    assert r.status_code == 403  # 행이 없으니 가입 단계로


async def test_home_sections_run_concurrently(client: httpx.AsyncClient, make_student, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    # The candidates section waits for a signal that only the later must_know section sends.
    # Run one after another, candidates would time out and show "error"; run together, both finish.
    from skkey.db.repos import knowledge as kn
    from skkey.db.repos import tasks as task_repo

    s = await make_student()
    started = asyncio.Event()
    orig_count, orig_must = task_repo.count_candidates, kn.must_know

    async def count_candidates(*args):  # type: ignore[no-untyped-def]
        await asyncio.wait_for(started.wait(), timeout=2)
        return await orig_count(*args)

    async def must_know(*args):  # type: ignore[no-untyped-def]
        started.set()
        return await orig_must(*args)

    monkeypatch.setattr(task_repo, "count_candidates", count_candidates)
    monkeypatch.setattr(kn, "must_know", must_know)
    home = (await client.get("/home", headers=s.h)).json()
    assert home["candidates"]["status"] == "ok" and home["must_know"]["status"] == "ok"


async def test_home_failed_section_does_not_break_others(client: httpx.AsyncClient, make_student, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from skkey.db.repos import knowledge as kn

    s = await make_student()

    async def broken(*args):  # type: ignore[no-untyped-def]
        raise RuntimeError("boom")

    monkeypatch.setattr(kn, "must_know", broken)
    r = await client.get("/home", headers=s.h)
    assert r.status_code == 200
    home = r.json()
    assert home["must_know"]["status"] == "error"
    assert all(home[k]["status"] != "error" for k in home if k != "must_know")
