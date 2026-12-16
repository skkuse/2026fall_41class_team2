"""공통 시험 설정. 로컬 Supabase(또는 CI의 pgvector + auth_stub)에 붙는다.

토큰: APP_ENV=test에서 API는 TEST_JWT_SECRET(HS256)로 서명한 토큰을 받는다. 시험은 auth.users에 행을 직접 넣고
그 사용자 토큰을 만든다.
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import httpx
import jwt
import pytest
import pytest_asyncio

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("LLM_MODE", "fake")
os.environ.setdefault("AGENT_MODE", "inprocess")
os.environ.setdefault("ADMIN_EMAILS", "admin-test@g.skku.edu")
os.environ.setdefault("METRICS_FLUSH_SECONDS", "3600")

SUPER_DSN = os.environ.get("DATABASE_URL_SUPER", "postgresql://postgres:postgres@127.0.0.1:54322/postgres")
TEST_SECRET = "skkey-test-secret-at-least-32-characters!!"
PIPE_DSN = os.environ.get("DATABASE_URL_PIPELINE", "postgresql://pipeline_rw:pipeline_rw_local@127.0.0.1:54322/postgres")
API_DSN = os.environ.get("DATABASE_URL_API", "postgresql://api_rw:api_rw_local@127.0.0.1:54322/postgres")


def pipeline_settings():  # type: ignore[no-untyped-def]
    from skkey.settings import Settings

    return Settings(database_url_pipeline=PIPE_DSN)


@pytest.fixture
def fake_llm(app):  # type: ignore[no-untyped-def]
    """LLM_MODE와 상관없이 FakeLLM으로 해석이 필요한 시험."""
    from skkey.llm.fake import FakeLLM

    agent = app.state.agent
    orig = getattr(agent, "llm", None)
    if orig is not None:
        agent.llm = FakeLLM()
    yield
    if orig is not None:
        agent.llm = orig


def make_token(user_id: str, email: str, auth_time: float | None = None, exp: int = 3600) -> str:
    now = int(time.time())
    claims = {"sub": user_id, "email": email, "aud": "authenticated", "role": "authenticated", "iat": now,
              "exp": now + exp, "amr": [{"method": "otp", "timestamp": int(auth_time or now)}]}
    return jwt.encode(claims, TEST_SECRET, algorithm="HS256")


@pytest_asyncio.fixture(scope="session")
async def su() -> AsyncIterator[asyncpg.Pool]:
    from skkey.db.pool import create_pool

    pool = await create_pool(SUPER_DSN, 1, 4)
    yield pool
    await pool.close()


@pytest_asyncio.fixture(scope="session")
async def app() -> AsyncIterator[Any]:
    from skkey.main import create_app
    from skkey.settings import Settings

    application = create_app(Settings(app_env="test"))
    async with application.router.lifespan_context(application):
        yield application


@pytest_asyncio.fixture(scope="session")
async def client(app: Any) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test/api/v1", timeout=30) as c:
        yield c


class Student:
    def __init__(self, user_id: str, email: str) -> None:
        self.user_id = user_id
        self.email = email
        self.token = make_token(user_id, email)

    @property
    def h(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


async def create_auth_user(su: asyncpg.Pool, email: str) -> str:
    uid = str(uuid.uuid4())
    async with su.acquire() as c:
        cols = {r[0] for r in await c.fetch(
            "select column_name from information_schema.columns where table_schema='auth' and table_name='users'")}
        if "instance_id" in cols:
            await c.execute(
                """insert into auth.users (instance_id, id, aud, role, email, email_confirmed_at, created_at, updated_at)
                   values ('00000000-0000-0000-0000-000000000000', $1, 'authenticated', 'authenticated', $2, now(), now(), now())""",
                uid, email,
            )
        else:
            await c.execute("insert into auth.users (id, email) values ($1, $2)", uid, email)
    return uid


@pytest_asyncio.fixture
async def make_student(su: asyncpg.Pool, client: httpx.AsyncClient) -> AsyncIterator[Any]:
    created: list[str] = []

    async def _make(student_no: str = "2024312345", interests: list[str] | None = None, onboard: bool = True,
                    email: str | None = None) -> Student:
        email = email or f"t{uuid.uuid4().hex[:10]}@g.skku.edu"
        uid = await create_auth_user(su, email)
        created.append(uid)
        s = Student(uid, email)
        if onboard:
            r = await client.post("/me/onboarding", headers=s.h, json={
                "consent": True, "student_no": student_no, "interests": interests or ["AI·머신러닝", "웹·앱 개발"]})
            assert r.status_code == 201, r.text
        return s

    yield _make
    async with su.acquire() as c:
        await c.execute("delete from auth.users where id = any($1::uuid[])", created)
