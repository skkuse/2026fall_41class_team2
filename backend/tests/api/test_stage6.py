"""6단계: 공고, 내 기억, 관리자, 지표 (README 3.8, 3.10, 3.11, 14.2). # 인턴십·연구실, 내 기억, 관리자, M-01~M-17"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import asyncpg
import httpx

from tests.conftest import pipeline_settings  # noqa: I001

NOW = datetime.now(UTC)


async def _postings(su: asyncpg.Pool) -> tuple[str, list[int]]:
    tag = uuid.uuid4().hex[:6]
    ids = []
    async with su.acquire() as c:
        for i, (cat, dl) in enumerate([("undergrad_researcher", NOW + timedelta(days=3)), ("ta", NOW + timedelta(days=1)),
                                       ("intern", None), ("research_assistant", NOW - timedelta(days=1))]):
            ids.append(await c.fetchval(
                """insert into private.postings (source_url, fetched_at, title, category, field, headcount, apply_method, deadline)
                   values ($1, now(), $2, $3, '머신러닝', '2명', '이메일 지원', $4) returning posting_id""",
                f"https://test.skkey/p/{tag}/{i}", f"{tag} 공고 {i}", cat, dl))
    return tag, ids


async def test_postings_list_and_to_tasks(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    tag, ids = await _postings(su)
    try:
        s = await make_student()
        admin = await make_student(email="admin-test@g.skku.edu")
        items = [p for p in (await client.get("/postings", headers=s.h)).json()["items"] if p["title"].startswith(tag)]
        assert [p["posting_id"] for p in items] == [ids[1], ids[0], ids[2]]  # 마감 임박순, 마감 없는 공고는 뒤로, 지난 공고 없음
        only = (await client.get("/postings", headers=s.h, params={"category": "ta"})).json()["items"]
        assert all(p["category"] == "ta" for p in only)
        r = await client.post(f"/postings/{ids[0]}/to-tasks", headers=s.h)
        assert r.json()["already"] is False
        assert (await client.post(f"/postings/{ids[0]}/to-tasks", headers=s.h)).json()["already"] is True
        t = next(t for t in (await client.get("/tasks", headers=s.h)).json()["items"] if t["source"] == "posting")
        assert t["title"] == f"[공고] {tag} 공고 0" and t["kind"] == "other" and t["deletable"]
        assert (await client.post(f"/postings/{ids[2]}/to-tasks", headers=s.h)).status_code == 422  # 마감일 없는 공고
        # 운영자가 내린 공고는 학생 목록에서 사라진다
        assert (await client.patch(f"/admin/postings/{ids[1]}", headers=s.h, json={"status": "removed"})).status_code == 403
        r = await client.patch(f"/admin/postings/{ids[1]}", headers=admin.h, json={"status": "removed", "category": "intern"})
        assert r.json()["status"] == "removed" and r.json()["category"] == "intern"
        assert ids[1] not in [p["posting_id"] for p in (await client.get("/postings", headers=s.h)).json()["items"]]
        await client.patch(f"/admin/postings/{ids[1]}", headers=admin.h, json={"status": "open"})
        assert ids[1] in [p["posting_id"] for p in (await client.get("/postings", headers=s.h)).json()["items"]]
        # postings-close: 마감 지난 공고 closed
        from skkey.pipeline.jobs.postings_close import run

        await run(pipeline_settings(), None)
        async with su.acquire() as c:
            assert await c.fetchval("select status from private.postings where posting_id = $1", ids[3]) == "closed"
    finally:
        async with su.acquire() as c:
            await c.execute("delete from private.postings where posting_id = any($1::bigint[])", ids)


async def test_memory_edit_delete(client: httpx.AsyncClient, make_student, fake_llm) -> None:  # type: ignore[no-untyped-def]
    s = await make_student(student_no="2024312345")
    items = (await client.get("/memory", headers=s.h)).json()["items"]
    sno = next(m for m in items if m["key"] == "student_no")
    assert sno["editable"] and not sno["deletable"]
    assert (await client.delete(f"/memory/{sno['memory_id']}", headers=s.h)).status_code == 403
    r = await client.patch(f"/memory/{sno['memory_id']}", headers=s.h, json={"value": "2025111111"})
    assert r.json()["source"] == "user_edit" and r.json()["value"] == "2025111111"
    me = (await client.get("/me", headers=s.h)).json()
    assert me["admission_year"] == 2025  # 학번을 고치면 입학년도도 다시 계산
    assert (await client.patch(f"/memory/{sno['memory_id']}", headers=s.h, json={"value": "123"})).status_code == 422
    interests = next(m for m in items if m["key"] == "interests")
    r = await client.patch(f"/memory/{interests['memory_id']}", headers=s.h, json={"value": ["보안"]})
    assert r.json()["value"] == ["보안"]
    await client.put("/me/settings", headers=s.h, json={"kind_order": ["lecture", "quiz", "assignment", "exam", "other"],
                                                         "settings_text": "AI 연구실에 가 보고 싶어"})
    fact = next(m for m in (await client.get("/memory", headers=s.h)).json()["items"] if m["category"] == "fact")
    r = await client.patch(f"/memory/{fact['memory_id']}", headers=s.h, json={"content": "보안 연구실에 관심"})
    assert r.json()["content"] == "보안 연구실에 관심" and r.json()["source"] == "user_edit"
    assert (await client.patch(f"/memory/{fact['memory_id']}", headers=s.h, json={"content": "연락처 010-1234-5678"})).status_code == 422
    assert (await client.delete(f"/memory/{fact['memory_id']}", headers=s.h)).status_code == 204
    left = (await client.get("/memory", headers=s.h)).json()
    assert all(m["memory_id"] != fact["memory_id"] for m in left["items"])
    assert left["transcript_summary"] == {"courses": 0, "credits": 0.0}


async def test_memory_proposal_validation() -> None:
    from skkey.api.services.memory import validate_proposal
    from skkey.contracts.domain import MemoryUpdate

    ok = validate_proposal(MemoryUpdate(category="academic", key="target_semester", value="2030-1", content="목표"), None, NOW)
    assert ok is not None
    assert validate_proposal(MemoryUpdate(category="academic", key="target_semester", value="2020-1", content="x"), None, NOW) is None
    assert validate_proposal(MemoryUpdate(category="academic", key="credits_per_semester", value=30, content="x"), None, NOW) is None
    assert validate_proposal(MemoryUpdate(category="fact", content="제 메일은 a@b.com"), None, NOW) is None
    assert validate_proposal(MemoryUpdate(category="fact", content="친구 학번 2023123456"), "2024312345", NOW) is None
    assert validate_proposal(MemoryUpdate(category="fact", content="내 학번 2024312345"), "2024312345", NOW) is not None
    assert validate_proposal(MemoryUpdate(category="academic", key="unknown_key", content="x"), None, NOW) is None
    assert validate_proposal(MemoryUpdate(category="fact", content="가" * 201), None, NOW) is None


async def test_metrics_job_and_screen(client: httpx.AsyncClient, make_student) -> None:  # type: ignore[no-untyped-def]
    from skkey.pipeline.jobs.metrics import run

    s = await make_student()
    admin = await make_student(email="admin-test@g.skku.edu")
    await client.post("/tasks", headers=s.h, json={"title": "x", "kind": "quiz", "due_at": (NOW + timedelta(hours=1)).isoformat()})
    stats = await run(pipeline_settings(),
                      SimpleNamespace())
    assert stats["written"] >= 10
    r = await client.post("/admin/metrics/samples", headers=admin.h, json={
        "metric_id": "M-06", "period": "2026-W46", "value": 4.3, "sample_size": 10, "evaluator": "팀 2조", "note": "최소 3, 최대 5"})
    assert r.status_code == 201
    await client.post("/admin/metrics/notes", headers=admin.h, json={"metric_id": "M-05", "note": "카드 저장 비율 개선"})
    m = (await client.get("/admin/metrics", headers=admin.h, params={"weeks": 12})).json()
    ids = {x["id"] for x in m["metrics"]}
    assert ids == {f"M-{i:02d}" for i in range(1, 18)}
    by = {x["id"]: x for x in m["metrics"]}
    for mid in ("M-01", "M-02", "M-07", "M-08", "M-09", "M-11", "M-14"):
        assert by[mid]["series"], mid  # 주별 값이 만들어짐
    assert by["M-07"]["latest"] == 100.0 and not by["M-07"]["below_target"]
    m06 = [p for p in by["M-06"]["series"] if p["period"] == "2026-W46"][0]
    assert m06["sample"] == 10 and m06["evaluator"] == "팀 2조"
    assert "카드 저장 비율 개선" in by["M-05"]["improvement_notes"]
    text = str(m)
    assert "subject" not in text and s.user_id not in text and "@" not in text  # 개인을 알아볼 수 있는 값 없음
    assert {row["group"] for row in m["latency"]} >= {"home", "save", "chat_first", "chat_total"}
    assert (await client.get("/admin/metrics", headers=s.h)).status_code == 403
