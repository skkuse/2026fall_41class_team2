"""HttpAgentClient: AGENT_MODE=remote용(사용자 증가 시 Agent를 별도 컨테이너로, README 17). 지금은 쓰지 않는다."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
from pydantic import TypeAdapter

from skkey.contracts.agent import AgentEvent, CardPick, ChatTurn, EventRef, SettingsResult, StudentContext
from skkey.contracts.domain import ClaimCheck, Transcript

_EVENT = TypeAdapter(AgentEvent)


class HttpAgentClient:
    def __init__(self, base_url: str | None) -> None:
        if not base_url:
            raise ValueError("AGENT_URL이 필요합니다.")
        self.base = base_url.rstrip("/")

    async def _post(self, path: str, body: dict[str, Any]) -> Any:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{self.base}{path}", json=body)
            r.raise_for_status()
            return r.json()

    async def recommend(
        self, ctx: StudentContext, candidates: list[EventRef], use_llm: bool
    ) -> list[CardPick]:
        data = await self._post(
            "/agent/recommend",
            {
                "ctx": ctx.model_dump(mode="json"),
                "candidates": [c.model_dump(mode="json") for c in candidates],
                "use_llm": use_llm,
            },
        )
        return [CardPick(**d) for d in data]

    async def interpret_settings(self, ctx: StudentContext, text: str) -> SettingsResult:
        return SettingsResult(
            **await self._post("/agent/settings", {"ctx": ctx.model_dump(mode="json"), "text": text})
        )

    async def check_claim(self, ctx: StudentContext, course_code: str, claimed_area: str) -> ClaimCheck:
        return ClaimCheck(
            **await self._post(
                "/agent/claim",
                {
                    "ctx": ctx.model_dump(mode="json"),
                    "course_code": course_code,
                    "claimed_area": claimed_area,
                },
            )
        )

    async def graduation_chat(
        self, ctx: StudentContext, transcript: Transcript, history: list[ChatTurn], message: str
    ) -> AsyncIterator[AgentEvent]:
        body = {
            "ctx": ctx.model_dump(mode="json"),
            "transcript": transcript.model_dump(mode="json"),
            "history": [h.model_dump() for h in history],
            "message": message,
        }
        async with (
            httpx.AsyncClient(timeout=25) as c,
            c.stream("POST", f"{self.base}/agent/chat", json=body) as r,
        ):
            async for line in r.aiter_lines():
                if line.strip():
                    yield _EVENT.validate_python(json.loads(line))
