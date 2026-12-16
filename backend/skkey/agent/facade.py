"""InProcessAgent: AgentFacade 구현 (README 9.1)."""

from __future__ import annotations

from collections.abc import AsyncIterator

from skkey.agent.campus import recommend as campus
from skkey.agent.knowledge import KnowledgeReader
from skkey.contracts.agent import (
    AgentEvent,
    CardPick,
    ChatTurn,
    EventRef,
    RuleEngine,
    SettingsResult,
    StudentContext,
)
from skkey.contracts.domain import ClaimCheck, Transcript
from skkey.llm.base import LLM


class InProcessAgent:
    def __init__(self, knowledge: KnowledgeReader, llm: LLM, rules: RuleEngine) -> None:
        self.knowledge = knowledge
        self.llm = llm
        self.rules = rules

    async def recommend(
        self, ctx: StudentContext, candidates: list[EventRef], use_llm: bool
    ) -> list[CardPick]:
        return await campus.recommend(self.llm, ctx, candidates, use_llm)

    async def interpret_settings(self, ctx: StudentContext, text: str) -> SettingsResult:
        return await campus.interpret_settings(self.llm, ctx, text)

    async def check_claim(self, ctx: StudentContext, course_code: str, claimed_area: str) -> ClaimCheck:
        from skkey.agent.graduation.claim import check_claim

        return await check_claim(self.knowledge, self.llm, ctx, course_code, claimed_area)

    async def graduation_chat(
        self, ctx: StudentContext, transcript: Transcript, history: list[ChatTurn], message: str
    ) -> AsyncIterator[AgentEvent]:
        from skkey.agent.graduation.graph import run_chat

        async for ev in run_chat(self, ctx, transcript, history, message):
            yield ev
