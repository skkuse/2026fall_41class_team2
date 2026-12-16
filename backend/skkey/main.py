"""앱 생성, 구현체 연결(build_agent, build_rule_engine), 라우터 등록 (README 6, 9.1)."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from skkey.api.background import Background
from skkey.api.deps import JWKSCache
from skkey.api.errors import install_error_handlers
from skkey.api.routes import admin, graduation, health, home, info, me, memory
from skkey.contracts.agent import AgentFacade, ChatEventEnvelope, RuleEngine
from skkey.db.pool import create_pool
from skkey.metrics.latency import LatencyRecorder, group_for
from skkey.settings import Settings, get_settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("openai").setLevel(logging.WARNING)
API_PREFIX = "/api/v1"


def build_rule_engine() -> RuleEngine:
    from skkey.rules.engine import DefaultRuleEngine

    return DefaultRuleEngine()


def build_agent(settings: Settings, pool_agent_ro: Any) -> AgentFacade:
    if settings.agent_mode == "fake":  # 시험·부하·로컬 화면 개발
        from skkey.agent.fake import FakeAgent

        return FakeAgent(scenario=settings.fake_scenario)
    if settings.agent_mode == "remote":  # 사용자 증가 시 Agent를 별도 컨테이너로 (17절)
        from skkey.agent.remote import HttpAgentClient

        return HttpAgentClient(settings.agent_url)
    from skkey.agent.facade import InProcessAgent
    from skkey.agent.knowledge import KnowledgeReader
    from skkey.llm.client import build_llm

    return InProcessAgent(
        knowledge=KnowledgeReader(pool_agent_ro),
        llm=build_llm(settings.llm_mode, settings.openai_api_key, settings.cassette_dir),
        rules=build_rule_engine(),
    )


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Any) -> Any:
        t0 = time.monotonic()
        resp = await call_next(request)
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if resp.status_code == 405:  # 같은 경로의 모든 메서드를 Allow에 적는다 (RFC 9110)
            from starlette.routing import Match

            allowed: set[str] = set()
            for route in request.app.routes:
                m, _ = route.matches({**request.scope, "method": "GET"})
                methods = getattr(route, "methods", None) or set()
                if m != Match.NONE and methods:
                    probe = next(iter(methods))
                    if route.matches({**request.scope, "method": probe})[0] == Match.FULL:
                        allowed |= methods
            allowed.discard("HEAD")
            resp.headers["Allow"] = ", ".join(sorted(allowed))
        g = group_for(request.method, request.url.path)
        if g and resp.status_code < 500:
            request.app.state.latency.add(g, (time.monotonic() - t0) * 1000)
        return resp


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        st = app.state
        st.pool_api = await create_pool(settings.database_url_api, 1, 5)
        st.pool_agent = await create_pool(settings.database_url_agent, 1, 3)
        st.agent = build_agent(settings, st.pool_agent)
        st.bg = Background(st, settings.background_workers)
        st.bg.start()
        flusher = asyncio.create_task(st.latency.run(st.pool_api, settings.metrics_flush_seconds))
        try:
            yield
        finally:
            flusher.cancel()
            await st.bg.stop()
            try:
                await st.latency.flush(st.pool_api)
            except Exception:  # noqa: BLE001
                pass
            await st.pool_api.close()
            await st.pool_agent.close()

    app = FastAPI(
        title="SKKEY API",
        version="1.0.0",
        description="소프트웨어학과 학생을 위한 대학생활 종합 지원 시스템",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.rules = build_rule_engine()
    app.state.jwks = JWKSCache(f"{settings.supabase_url}/auth/v1/.well-known/jwks.json")
    app.state.latency = LatencyRecorder()
    install_error_handlers(app)
    app.add_middleware(SecurityHeaders)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_origin_regex=settings.allowed_origin_regex or None,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=600,
    )
    app.include_router(health.router)
    app.include_router(health.router, prefix=API_PREFIX)
    for r in (me.router, home.router, info.router, graduation.router, memory.router, admin.router):
        app.include_router(r, prefix=API_PREFIX)

    # SSE 이벤트 모델을 OpenAPI 컴포넌트로 내보내 웹이 같은 타입을 쓴다 (8.3)
    original = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = original()
        defs = ChatEventEnvelope.model_json_schema(ref_template="#/components/schemas/{model}")
        comps = schema.setdefault("components", {}).setdefault("schemas", {})
        for k, v in defs.pop("$defs", {}).items():
            comps.setdefault(k, v)
        comps["ChatEventEnvelope"] = defs
        # SSE 한 이벤트 = {event: 이름, data: JSON 글}. data의 내용 스키마는 contentSchema로 적는다
        names = {
            "status": "StatusData",
            "question": "QuestionData",
            "result": "ResultData",
            "citation": "CitationData",
            "needs_check": "NeedsCheckData",
            "token": "TokenData",
            "memory": "MemoryData",
            "done": "DoneData",
            "error": "ErrorData",
        }
        comps["ChatSSEEvent"] = {
            "title": "ChatSSEEvent",
            "description": "POST /graduation/chat 스트림의 이벤트 하나 (README 8.3)",
            "oneOf": [
                {
                    "type": "object",
                    "required": ["event", "data"],
                    "properties": {
                        "event": {"const": ev},
                        "data": {
                            "type": "string",
                            "contentMediaType": "application/json",
                            "contentSchema": {"$ref": f"#/components/schemas/{model}"},
                        },
                    },
                }
                for ev, model in names.items()
            ],
        }
        chat = schema["paths"][f"{API_PREFIX}/graduation/chat"]["post"]["responses"]["200"]["content"]
        chat["text/event-stream"] = {"schema": {"$ref": "#/components/schemas/ChatSSEEvent"}}
        app.openapi_schema = schema
        return schema

    app.openapi = openapi  # type: ignore[method-assign]
    return app


app = create_app()
