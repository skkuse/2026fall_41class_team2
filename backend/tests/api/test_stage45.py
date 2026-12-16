"""4·5단계: 졸업요건 채팅 SSE, 이수 내역, 로드맵, 정정, 오류 신고 (README 3.6, 3.7, 8.3). # M-07~M-11, M-17"""

from __future__ import annotations

import json
import time
from typing import Any

import asyncpg
import httpx


def parse_sse(text: str) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        ev, data = None, []
        for line in block.split("\n"):
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].strip())
        if ev and data:
            out.append((ev, json.loads("\n".join(data))))
    return out


async def chat(client: httpx.AsyncClient, s: Any, message: str) -> tuple[int, list[tuple[str, dict[str, Any]]], float]:
    t0 = time.perf_counter()
    r = await client.post("/graduation/chat", headers=s.h, json={"message": message})
    if r.status_code != 200:
        return r.status_code, [("json", r.json())], time.perf_counter() - t0
    return 200, parse_sse(r.text), time.perf_counter() - t0


TRANSCRIPT = {"records": [
    {"course_code": "SWE2015", "credit": 3, "semester": "2024-2", "area": "major_core"},
    {"course_code": "SWE2001", "credit": 3, "semester": "2025-1", "area": "major_core"},
    {"course_code": "SWE3004", "credit": 3, "semester": "2025-2", "area": "major_adv"},
    {"course_code": "TBD-DS01", "credit": 3, "semester": "2024-1", "area": "ds"},
    {"credit": 4, "area": "lib_comm"}, {"credit": 18, "area": "lib_science"}],
    "evaluations": {"internship": {"done": True}}}


async def test_meta_and_transcript(client: httpx.AsyncClient, make_student) -> None:  # type: ignore[no-untyped-def]
    s = await make_student(student_no="2024312345")
    meta = (await client.get("/graduation/meta", headers=s.h)).json()
    assert meta["supported"] and meta["roadmap_supported"] and meta["max_credits_per_semester"] == 18
    ids = {a["id"] for a in meta["areas"] if a["input"]}
    assert {"major_core", "lib_comm", "ds", "free"} <= ids and "total" not in ids
    assert any(e["id"] == "internship" and e["self_report"] for e in meta["evaluations"])
    assert any(c["code"] == "SWE3004" and c["name"] == "운영체제" for c in meta["courses"])
    r = await client.put("/transcript", headers=s.h, json=TRANSCRIPT)
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["records"]) == 6 and body["evaluations"]["internship"]["done"]
    assert next(x for x in body["records"] if x["course_code"] == "SWE3004")["course_name"] == "운영체제"  # 코드로 자동 채움
    bad = {"records": [{"course_code": "SWE2015", "credit": 3, "area": "major_core"},
                       {"course_code": "SWE2015", "credit": 3, "area": "major_core"}]}
    assert (await client.put("/transcript", headers=s.h, json=bad)).status_code == 422  # 같은 과목 코드 중복 금지
    assert (await client.put("/transcript", headers=s.h, json={"records": [{"credit": 3, "area": "없는영역"}]})).status_code == 422
    old = await make_student(student_no="2015123456")
    assert (await client.get("/graduation/meta", headers=old.h)).json() == {**(await client.get("/graduation/meta", headers=old.h)).json(), "supported": False}
    m19 = (await client.get("/graduation/meta", headers=(await make_student(student_no="2019123456")).h)).json()
    assert m19["supported"] and m19["roadmap_supported"] is False


async def test_chat_diagnose_stream(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    s = await make_student(student_no="2024312345")
    await client.put("/transcript", headers=s.h, json=TRANSCRIPT)
    code, evs, dt = await chat(client, s, "졸업까지 뭐가 남았어?")
    assert code == 200 and dt < 20  # 전체 답변 20초 안
    names = [e for e, _ in evs]
    assert names[0] == "status" and names[-1] == "done"
    assert names.index("result") < names.index("token")
    result = dict(evs)["result"]
    core = next(a for a in result["diagnosis"]["areas"] if a["area"] == "major_core")
    assert core["remaining"] == 15
    done = dict(evs)["done"]
    assert done["chat_remaining_today"] == 19 and done["text_source"] in ("llm", "code_text")
    hist = (await client.get("/graduation/history", headers=s.h)).json()["items"]
    assert [h["role"] for h in hist[-2:]] == ["user", "assistant"]
    assert hist[-1]["payload"]["result"]["diagnosis"]["admission_year"] == 2024
    assert hist[-1]["msg_id"] == done["msg_id"]
    assert "전공코어 15학점" in hist[-1]["content"]  # 답의 학점 숫자 = 규칙 엔진 결과


async def test_chat_missing_info_and_roadmap_saved(client: httpx.AsyncClient, make_student) -> None:  # type: ignore[no-untyped-def]
    s = await make_student(student_no="2024312345")
    code, evs, _ = await chat(client, s, "로드맵 짜 줘")
    assert dict(evs)["question"]["missing"] == ["transcript"]  # 이수 내역부터 묻는다
    await client.put("/transcript", headers=s.h, json=TRANSCRIPT)
    code, evs, _ = await chat(client, s, "로드맵 짜 줘")
    q = dict(evs)["question"]
    assert q["missing"] == ["target_semester"] and q["options"]
    code, evs, _ = await chat(client, s, "2030년 1학기")
    d = dict(evs)
    assert d["result"]["roadmap"] is not None, d
    me = (await client.get("/me", headers=s.h)).json()
    assert me["target_semester"] == "2030-1"  # 대화에서 받은 값이 내 기억(academic)에 저장
    rm = (await client.get("/roadmap", headers=s.h)).json()
    assert rm["plan_id"] == d["result"]["roadmap"]["plan_id"]
    # 후보 교체 → 재검증(LLM 없음)
    sem = next(x for x in rm["semesters"] if x["candidates"])
    area, cands = next(iter(sem["candidates"].items()))
    old = next(c for c in sem["courses"] if c["area"] == area and c["reason"] == "area_fill" and c["code"])
    new = next(c for c in cands)
    meta = {c["code"]: c for c in (await client.get("/graduation/meta", headers=s.h)).json()["courses"]}
    r = await client.post("/roadmap/verify", headers=s.h, json={"plan_id": rm["plan_id"], "changes": [
        {"semester": sem["semester"], "replace": old["code"], "with": new}]})
    if meta[new]["credit"] == old["credit"]:
        assert r.status_code == 200, r.text
        assert r.json()["plan_id"] != rm["plan_id"]
        assert (await client.get("/roadmap", headers=s.h)).json()["plan_id"] == r.json()["plan_id"]
    else:
        assert r.status_code in (200, 422)
    # 위반: 이미 들은 과목으로 바꾸면 중복
    r = await client.post("/roadmap/verify", headers=s.h, json={"plan_id": (await client.get("/roadmap", headers=s.h)).json()["plan_id"],
                                                                 "changes": [{"semester": sem["semester"], "replace": next(c for c in sem["courses"] if c["code"])["code"], "with": "SWE2015"}]})
    if r.status_code == 422:
        assert r.json()["error"]["code"] == "roadmap_invalid" and r.json()["error"]["details"]["violations"]
    assert (await client.post("/roadmap/verify", headers=s.h, json={"plan_id": "00000000-0000-0000-0000-000000000000",
                                                                    "changes": [{"semester": "2027-1", "replace": "A", "with": "B"}]})).status_code == 404


async def test_claim_updates_transcript_and_auto_report(client: httpx.AsyncClient, make_student, su: asyncpg.Pool, app: Any) -> None:  # type: ignore[no-untyped-def]
    s = await make_student(student_no="2024312345")
    await client.put("/transcript", headers=s.h, json=TRANSCRIPT)
    code, evs, _ = await chat(client, s, "SWE3004는 전공코어로 들었어")
    claim = dict(evs)["result"]["claim"]
    assert claim["verdict"] == "match"
    rec = next(r for r in (await client.get("/transcript", headers=s.h)).json()["records"] if r["course_code"] == "SWE3004")
    assert rec["area"] == "major_core"
    # rule_conflict → 자동 신고 (FakeAgent 시나리오로)
    from skkey.agent.fake import FakeAgent

    orig = app.state.agent
    app.state.agent = FakeAgent("claim_match_conflict")
    try:
        await chat(client, s, "SWE2010은 글로벌로 들었어")
    finally:
        app.state.agent = orig
    async with su.acquire() as c:
        n = await c.fetchval("select count(*) from private.reports where user_id = $1 and kind = 'auto'", s.user_id)
    assert n == 1


async def test_daily_limit_and_length(client: httpx.AsyncClient, make_student, su: asyncpg.Pool) -> None:  # type: ignore[no-untyped-def]
    s = await make_student()
    r = await client.post("/graduation/chat", headers=s.h, json={"message": "가" * 501})
    assert r.status_code == 422 and r.json()["error"]["code"] == "input_too_long"
    async with su.acquire() as c:
        await c.executemany("insert into private.chat_messages (user_id, role, content) values ($1, 'user', 'q')",
                            [(s.user_id,)] * 20)
    r = await client.post("/graduation/chat", headers=s.h, json={"message": "남은 학점?"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "chat_limit_exceeded"
    assert (await client.get("/me", headers=s.h)).json()["chat_remaining_today"] == 0


async def test_stream_error_and_timeout(client: httpx.AsyncClient, make_student, app: Any) -> None:  # type: ignore[no-untyped-def]
    from skkey.agent.fake import FakeAgent

    s = await make_student()
    orig, orig_t = app.state.agent, app.state.settings.chat_timeout_seconds
    try:
        app.state.agent = FakeAgent("error_midstream")
        _, evs, _ = await chat(client, s, "x")
        assert [e for e, _ in evs][-1] == "error" and "token" in [e for e, _ in evs]
        app.state.agent = FakeAgent("timeout")
        app.state.settings.chat_timeout_seconds = 1.0
        _, evs, dt = await chat(client, s, "x")
        assert evs[-1] == ("error", {"code": "timeout", "message": "응답이 늦어지고 있어요. 잠시 후 다시 시도해 주세요."})
        assert evs[0][0] == "status" and dt < 5
    finally:
        app.state.agent, app.state.settings.chat_timeout_seconds = orig, orig_t


async def test_reports_flow(client: httpx.AsyncClient, make_student) -> None:  # type: ignore[no-untyped-def]
    s = await make_student(student_no="2024312345")
    admin = await make_student(email="admin-test@g.skku.edu")
    await client.put("/transcript", headers=s.h, json=TRANSCRIPT)
    _, evs, _ = await chat(client, s, "졸업까지 뭐가 남았어?")
    msg_id = dict(evs)["done"]["msg_id"]
    r = await client.post("/reports", headers=s.h, json={"msg_id": msg_id, "content": "실험실습 학점이 이상해요"})
    assert r.status_code == 201
    rid = r.json()["report_id"]
    other = await make_student()
    assert (await client.post("/reports", headers=other.h, json={"msg_id": msg_id, "content": "x"})).status_code == 404
    lst = (await client.get("/admin/reports", headers=admin.h, params={"status": "open", "kind": "student"})).json()["items"]
    item = next(i for i in lst if i["report_id"] == rid)
    assert item["question"] == "졸업까지 뭐가 남았어?" and item["answer"] and "user_id" not in item
    r = await client.patch(f"/admin/reports/{rid}", headers=admin.h, json={"resolution": "student_misunderstanding", "admin_note": "영역 입력 확인"})
    assert r.json()["status"] == "resolved"
    mine = (await client.get("/reports/mine", headers=s.h)).json()["items"]
    assert mine[0]["resolution"] == "student_misunderstanding" and mine[0]["admin_note"] == "영역 입력 확인"
