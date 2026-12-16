"""0단계: 뼈대 — 상태 확인, 인증 거부, DB 권한 경계 (README 7.3, 13)."""

from __future__ import annotations

import os

import asyncpg
import httpx
import pytest

from tests.conftest import create_auth_user, make_token

AGENT_DSN = os.environ.get("DATABASE_URL_AGENT", "postgresql://agent_ro:agent_ro_local@127.0.0.1:54322/postgres")
API_DSN = os.environ.get("DATABASE_URL_API", "postgresql://api_rw:api_rw_local@127.0.0.1:54322/postgres")
PRIVATE_TABLES = ["users", "memory", "tasks", "ics_links", "candidate_dismissals", "recommendations", "transcripts",
                  "roadmaps", "postings", "links", "chat_messages", "metric_logs", "reports"]
KNOWLEDGE_TABLES = ["raw_documents", "notices", "events", "offered_courses", "grad_rules", "knowledge_chunks"]


async def test_health(client: httpx.AsyncClient) -> None:
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json()["db"] == "ok"
    assert r.headers["x-content-type-options"] == "nosniff"


async def test_health_head_for_uptime_monitor(client: httpx.AsyncClient) -> None:
    r = await client.head("/health")
    assert r.status_code == 200 and r.content == b""


async def test_no_token_401(client: httpx.AsyncClient) -> None:
    r = await client.get("/home")
    assert r.status_code == 401
    assert r.json() == {"error": {"code": "unauthorized", "message": "로그인이 필요해요."}}


async def test_bad_token_401(client: httpx.AsyncClient) -> None:
    r = await client.get("/me", headers={"Authorization": "Bearer abc.def.ghi"})
    assert r.status_code == 401


async def test_non_school_email_403(client: httpx.AsyncClient) -> None:
    t = make_token("00000000-0000-0000-0000-000000000001", "someone@gmail.com")
    r = await client.get("/me", headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"


async def test_onboarding_required(client: httpx.AsyncClient, make_student) -> None:  # type: ignore[no-untyped-def]
    s = await make_student(onboard=False)
    r = await client.get("/me", headers=s.h)
    assert r.json() == {"onboarded": False, "email": s.email} | {k: None for k in r.json() if k not in ("onboarded", "email")}
    r = await client.get("/home", headers=s.h)
    assert r.status_code == 403 and r.json()["error"]["code"] == "onboarding_required"
    r = await client.get("/meta/interests", headers=s.h)
    assert r.status_code == 200 and len(r.json()["interests"]) == 12


async def test_school_email_trigger(su: asyncpg.Pool) -> None:
    """Auth 트리거가 학교 도메인이 아닌 가입을 거부한다 (16.3)."""
    with pytest.raises(asyncpg.RaiseError):
        await create_auth_user(su, "x@gmail.com")


@pytest.mark.parametrize("table", PRIVATE_TABLES)
async def test_agent_ro_cannot_read_private(table: str) -> None:
    conn = await asyncpg.connect(AGENT_DSN, statement_cache_size=0)
    try:
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.fetch(f"select * from private.{table} limit 1")
    finally:
        await conn.close()


async def test_agent_ro_cannot_write_knowledge() -> None:
    conn = await asyncpg.connect(AGENT_DSN, statement_cache_size=0)
    try:
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.execute("delete from knowledge.notices where false")
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.fetch("select * from knowledge.raw_documents limit 1")
    finally:
        await conn.close()


@pytest.mark.parametrize("role", ["anon", "authenticated"])
@pytest.mark.parametrize("table", [f"private.{t}" for t in PRIVATE_TABLES] + [f"knowledge.{t}" for t in KNOWLEDGE_TABLES])
async def test_browser_roles_denied(su: asyncpg.Pool, role: str, table: str) -> None:
    """브라우저 키(anon/authenticated)의 두 스키마 읽기 100% 거부."""
    async with su.acquire() as c:
        async with c.transaction():
            await c.execute(f"set local role {role}")
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.fetch(f"select * from {table} limit 1")


async def test_postgrest_does_not_expose_schemas() -> None:
    anon = ("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZS1kZW1vIiwicm9sZSI6ImFub24iLCJleHAiOjE5ODM4MTI5OTZ9."
            "CRXP1A7WOeoJeXxjNni43kdQwgnWNReilDMblYTn_I0")
    base = os.environ.get("SUPABASE_REST", "http://127.0.0.1:54321/rest/v1")
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            for schema, table in (("private", "users"), ("knowledge", "notices")):
                r = await c.get(f"{base}/{table}", headers={"apikey": anon, "Authorization": f"Bearer {anon}",
                                                            "Accept-Profile": schema})
                assert r.status_code >= 400, r.text
    except httpx.ConnectError:
        pytest.skip("로컬 Supabase REST 없음(CI)")


async def test_rls_blocks_without_user_id() -> None:
    """api_rw라도 app.user_id 없이 다른 학생 행은 0행 (7.3)."""
    conn = await asyncpg.connect(API_DSN, statement_cache_size=0)
    try:
        assert await conn.fetchval("select count(*) from private.users") == 0
        assert await conn.fetchval("select count(*) from private.tasks") == 0
    finally:
        await conn.close()


async def test_openapi(client: httpx.AsyncClient) -> None:
    r = await client.get("/openapi.json")
    assert r.status_code == 200
    comps = r.json()["components"]["schemas"]
    for name in ("HomeResponse", "ChatEventEnvelope", "StatusData", "DoneData", "Roadmap", "Diagnosis"):
        assert name in comps
