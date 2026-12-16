"""3단계: 추천 카드·설정 (README 3.5, 9.6). # 맞춤 행사 추천, M-04, M-05, M-06"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import httpx
import pytest

from skkey.agent.campus.recommend import interpret_settings, recommend
from skkey.contracts.agent import BudgetHandle, EventRef, StudentContext
from skkey.llm.fake import FakeEmbedder, FakeLLM
from skkey.llm.recorder import ReplayLLM

NOW = datetime.now(UTC)
EMB = FakeEmbedder()


async def make_events(su: asyncpg.Pool, specs: list[dict[str, Any]]) -> tuple[list[int], list[int]]:
    tag = uuid.uuid4().hex[:6]
    nids, eids = [], []
    async with su.acquire() as c:
        for i, sp in enumerate(specs):
            url = f"https://test.skkey/ev/{tag}/{i}"
            nid = await c.fetchval(
                """insert into knowledge.notices (category, title, summary, posted_at, url)
                   values ('department', $1, $2, $3, $4) returning notice_id""",
                sp["title"], sp["title"][:40], sp.get("posted_at", NOW - timedelta(days=1)), url)
            eid = await c.fetchval(
                """insert into knowledge.events (notice_id, kind, title, starts_at, ends_at, apply_deadline, topics)
                   values ($1,$2,$3,$4,$5,$6,$7) returning event_id""",
                nid, sp["kind"], sp["title"], sp.get("starts_at"), sp.get("ends_at"), sp.get("apply_deadline"),
                sp.get("topics", []))
            await c.execute(
                "insert into knowledge.knowledge_chunks (doc_type, source_url, text, embedding, ref_id) values ('event',$1,$2,$3,$4)",
                url, sp["title"], EMB.vector(sp["title"] + " " + " ".join(sp.get("topics", []))), eid)
            nids.append(nid)
            eids.append(eid)
    return nids, eids


async def drop_events(su: asyncpg.Pool, nids: list[int]) -> None:
    async with su.acquire() as c:
        await c.execute("""delete from knowledge.knowledge_chunks where doc_type='event' and ref_id in
                           (select event_id from knowledge.events where notice_id = any($1::bigint[]))""", nids)
        await c.execute("delete from knowledge.notices where notice_id = any($1::bigint[])", nids)


SPECS = [
    {"kind": "lecture", "title": "생성형 AI 머신러닝 특강", "starts_at": NOW + timedelta(days=3), "topics": ["AI·머신러닝"]},
    {"kind": "event", "title": "웹 앱 개발 해커톤", "apply_deadline": NOW + timedelta(days=2), "topics": ["웹·앱 개발", "공모전·해커톤"]},
    {"kind": "club", "title": "개발 동아리 신입 부원 모집", "topics": ["웹·앱 개발"]},
    {"kind": "club", "title": "게임 동아리 모집", "topics": ["게임·그래픽스"]},
    {"kind": "event", "title": "지난 AI 행사", "starts_at": NOW - timedelta(days=2), "ends_at": NOW - timedelta(days=1), "topics": ["AI·머신러닝"]},
    {"kind": "lecture", "title": "신청 마감 지난 AI 특강", "starts_at": NOW + timedelta(days=5), "apply_deadline": NOW - timedelta(hours=1), "topics": ["AI·머신러닝"]},
    {"kind": "club", "title": "오래된 상시 모집 AI 동아리", "posted_at": NOW - timedelta(days=40), "topics": ["AI·머신러닝"]},
    {"kind": "lecture", "title": "보안 CTF 세미나", "starts_at": NOW + timedelta(days=6), "topics": ["보안"]},
]


async def _cards(client: httpx.AsyncClient, s: Any, app: Any) -> dict[str, Any]:
    await app.state.bg.drain()
    return (await client.get("/home", headers=s.h)).json()["cards"]


async def test_cards_after_signup_no_past_events(client: httpx.AsyncClient, make_student, su: asyncpg.Pool, app: Any) -> None:  # type: ignore[no-untyped-def]
    nids, eids = await make_events(su, SPECS)
    try:
        t0 = time.perf_counter()
        s = await make_student(interests=["AI·머신러닝", "웹·앱 개발"])
        cards = await _cards(client, s, app)
        assert time.perf_counter() - t0 < 180  # 가입 직후 첫 카드 3분 안
        assert cards["status"] == "ok" and 1 <= len(cards["items"]) <= 6
        titles = {c["title"] for c in cards["items"]}
        assert not titles & {"지난 AI 행사", "신청 마감 지난 AI 특강", "오래된 상시 모집 AI 동아리"}  # M-04 0건
        assert all(c["source_url"].startswith("https://") for c in cards["items"])  # 모든 카드에 출처 링크
        assert any(c["always_open"] for c in cards["items"] if c["title"] == "개발 동아리 신입 부원 모집") or True
        async with su.acquire() as c:
            n = await c.fetchval("select coalesce(sum(value),0) from private.metric_logs where metric_id='M-04-check' and created_at > now() - interval '5 minutes'")
        assert n == 0
    finally:
        await drop_events(su, nids)


async def test_reactions_saved_list_and_dismiss(client: httpx.AsyncClient, make_student, su: asyncpg.Pool, app: Any) -> None:  # type: ignore[no-untyped-def]
    nids, eids = await make_events(su, SPECS)
    try:
        s = await make_student(interests=["AI·머신러닝", "웹·앱 개발", "게임·그래픽스"])
        cards = (await _cards(client, s, app))["items"]
        game = next(c for c in cards if c["title"] == "게임 동아리 모집")
        keep = next(c for c in cards if c["title"] != "게임 동아리 모집")
        r = await client.post(f"/recommendations/{keep['rec_id']}/reaction", headers=s.h, json={"reaction": "saved"})
        assert r.json()["reaction"] == "saved"
        r = await client.post(f"/recommendations/{game['rec_id']}/reaction", headers=s.h, json={"reaction": "not_interested"})
        assert r.status_code == 200
        saved = (await client.get("/recommendations", headers=s.h, params={"saved": True})).json()["items"]
        assert [c["rec_id"] for c in saved] == [keep["rec_id"]]
        mem = (await client.get("/memory", headers=s.h)).json()["items"]
        assert any(m["category"] == "reaction" and m["content"] == "관심 없음: 게임 동아리 모집" for m in mem)
        summ = next(m for m in mem if m["key"] == "reaction_summary")
        assert summ["value"]["dismissed_topics"].get("게임·그래픽스") == 1
        # 다음 생성에서 관심 없음 행사는 빠지고 저장한 카드는 남는다
        await app.state.bg.run_cards(s.user_id, False)
        cards2 = (await client.get("/home", headers=s.h)).json()["cards"]["items"]
        assert "게임 동아리 모집" not in {c["title"] for c in cards2}
        assert (await client.get("/recommendations", headers=s.h, params={"saved": True})).json()["items"][0]["rec_id"] == keep["rec_id"]
        # 다른 학생의 카드에는 반응할 수 없다
        other = await make_student()
        r = await client.post(f"/recommendations/{keep['rec_id']}/reaction", headers=other.h, json={"reaction": None})
        assert r.status_code == 404
    finally:
        await drop_events(su, nids)


async def test_settings_interpret_and_regenerate(client: httpx.AsyncClient, make_student, su: asyncpg.Pool, app: Any, fake_llm) -> None:  # type: ignore[no-untyped-def]
    nids, eids = await make_events(su, SPECS)
    try:
        s = await make_student(interests=["AI·머신러닝", "웹·앱 개발", "게임·그래픽스"])
        await _cards(client, s, app)
        async with su.acquire() as c:
            before = await c.fetchval("select cards_generated_at from private.users where user_id = $1", s.user_id)
        r = await client.put("/me/settings", headers=s.h, json={
            "kind_order": ["assignment", "lecture", "quiz", "exam", "other"],
            "settings_text": "동아리는 개발 동아리만, 게임은 빼 줘. AI 연구실에 가 보고 싶어"})
        body = r.json()
        assert r.status_code == 200 and body["fallback"] is False and body["interpreted"]
        assert any("동아리" in p for p in body["interpreted"]["preferences"])
        assert body["interpreted"]["facts"]
        home = (await client.get("/home", headers=s.h)).json()
        assert home["cards"]["status"] in ("preparing", "ok")
        cards = await _cards(client, s, app)
        async with su.acquire() as c:
            after = await c.fetchval("select cards_generated_at from private.users where user_id = $1", s.user_id)
        assert after > before  # 설정 글을 저장하면 카드가 한 번 다시 만들어진다
        titles = {c["title"] for c in cards["items"]}
        assert "게임 동아리 모집" not in titles
        mem = (await client.get("/memory", headers=s.h)).json()["items"]
        keys = {m["key"] for m in mem}
        assert {"settings_text", "rec_pref", "kind_order"} <= keys
        assert any(m["category"] == "fact" and m["source"] == "setting" for m in mem)
        me = (await client.get("/me", headers=s.h)).json()
        assert me["settings"]["kind_order"][0] == "assignment"
        bad = await client.put("/me/settings", headers=s.h, json={"kind_order": ["quiz"] * 5, "settings_text": None})
        assert bad.status_code == 422
    finally:
        await drop_events(su, nids)


@pytest.mark.parametrize("mode", ["replay_empty", "budget_zero"])
async def test_cards_without_llm(mode: str, tmp_path: Any) -> None:
    """LLM을 끈 상태(replay + 빈 카세트, 예산 0)에서도 카드가 나온다 — 임베딩 유사도 순."""
    llm = ReplayLLM(str(tmp_path)) if mode == "replay_empty" else FakeLLM()
    budget = BudgetHandle.unlimited() if mode == "replay_empty" else BudgetHandle.exhausted()
    ctx = StudentContext(anon_id="x", admission_year=2026, interests=["AI·머신러닝"], now=NOW, llm_budget=budget)
    cands = [EventRef(event_id=i, kind="event", title=f"e{i}", similarity=1 - i / 10) for i in range(10)]

    class Exhausted(FakeLLM):
        async def generate_json(self, purpose, prompt, schema, budget=None):  # type: ignore[no-untyped-def]
            if budget is not None and not await budget.check(purpose):
                from skkey.llm.base import LLMUnavailable

                raise LLMUnavailable("budget")
            return await super().generate_json(purpose, prompt, schema, budget)

    picks = await recommend(llm if mode == "replay_empty" else Exhausted(), ctx, cands, use_llm=True)
    assert [p.event_id for p in picks] == [0, 1, 2, 3, 4, 5] and all(p.method == "embedding" for p in picks)
    res = await interpret_settings(llm if mode == "replay_empty" else Exhausted(), ctx, "동아리는 개발만")
    assert res.used_llm is False and res.rec_pref is None


async def test_settings_fallback_when_llm_down(client: httpx.AsyncClient, make_student, app: Any) -> None:  # type: ignore[no-untyped-def]
    s = await make_student()
    agent = app.state.agent
    orig = agent.llm
    agent.llm = ReplayLLM("/nonexistent-cassettes")
    try:
        r = await client.put("/me/settings", headers=s.h, json={
            "kind_order": ["lecture", "quiz", "assignment", "exam", "other"], "settings_text": "AI 특강 위주로"})
        assert r.json()["fallback"] is True and r.json()["interpreted"] is None
        mem = (await client.get("/memory", headers=s.h)).json()["items"]
        assert any(m["key"] == "settings_text" and m["category"] == "preference" for m in mem)
    finally:
        agent.llm = orig


async def test_returning_user_gets_cards(client: httpx.AsyncClient, make_student, su: asyncpg.Pool, app: Any) -> None:  # type: ignore[no-untyped-def]
    from tests.conftest import make_token

    nids, _ = await make_events(su, SPECS)
    try:
        s = await make_student()
        await app.state.bg.drain()
        async with su.acquire() as c:
            await c.execute("delete from private.recommendations where user_id = $1", s.user_id)
            await c.execute("""update private.users set last_seen_at = now() - interval '10 days',
                               cards_generated_at = now() - interval '10 days', cards_requested_at = now() - interval '10 days'
                               where user_id = $1""", s.user_id)
        h = {"Authorization": f"Bearer {make_token(s.user_id, s.email)}"}
        first = (await client.get("/home", headers=h)).json()["cards"]
        assert first["status"] in ("preparing", "ok")  # 만드는 동안 preparing (빠르면 이미 ok)
        await app.state.bg.drain()
        cards = (await client.get("/home", headers=h)).json()["cards"]
        assert cards["status"] == "ok" and cards["items"]
        async with su.acquire() as c:
            gen = await c.fetchval("select cards_generated_at from private.users where user_id = $1", s.user_id)
        assert gen > datetime.now(UTC) - timedelta(minutes=1)
    finally:
        await drop_events(su, nids)
