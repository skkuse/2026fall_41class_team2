"""LLM_MODE=record / replay (README 10.1). 카세트: tests/cassettes/<용도>/<프롬프트 해시>.json"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Literal

from skkey.llm.base import LLM, LLMUnavailable, Prompt, Purpose, T
from skkey.llm.fake import FakeEmbedder

log = logging.getLogger("skkey.llm")


def _key(purpose: str, text: str, extra: str = "") -> str:
    return hashlib.sha256(f"{purpose}\n{extra}\n{text}".encode()).hexdigest()[:32]


class _Cassettes:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def path(self, purpose: str, key: str) -> Path:
        return self.root / purpose / f"{key}.json"

    def load(self, purpose: str, key: str) -> Any:
        p = self.path(purpose, key)
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))

    def save(self, purpose: str, key: str, data: Any) -> None:
        p = self.path(purpose, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


class RecordingLLM:
    mode = "record"

    def __init__(self, inner: LLM, root: str) -> None:
        self.inner = inner
        self.c = _Cassettes(root)

    async def generate_json(
        self, purpose: Purpose, prompt: Prompt, schema: type[T], budget: Any = None
    ) -> T | None:
        res = await self.inner.generate_json(purpose, prompt, schema, budget)
        self.c.save(
            purpose, _key(purpose, prompt.render(), schema.__name__), res.model_dump() if res else None
        )
        return res

    async def stream_text(self, purpose: Purpose, prompt: Prompt, budget: Any = None) -> AsyncIterator[str]:
        parts: list[str] = []
        async for t in self.inner.stream_text(purpose, prompt, budget):
            parts.append(t)
            yield t
        self.c.save(purpose, _key(purpose, prompt.render(), "stream"), parts)

    async def embed(
        self, texts: list[str], task: Literal["document", "query"] = "document"
    ) -> list[list[float]]:
        out = await self.inner.embed(texts, task)
        for t, v in zip(texts, out, strict=True):
            self.c.save("embed", _key("embed", t), v)
        return out


class ReplayLLM:
    """카세트에서만 읽는다. 실제 호출 0회. 카세트가 없으면 LLM을 쓸 수 없는 것으로 보고 대안으로 넘어간다."""

    mode = "replay"

    def __init__(self, root: str) -> None:
        self.c = _Cassettes(root)
        self.misses: list[str] = []
        self.fallback_embedder = FakeEmbedder()

    async def generate_json(
        self, purpose: Purpose, prompt: Prompt, schema: type[T], budget: Any = None
    ) -> T | None:
        if budget is not None and not await budget.check(purpose):
            raise LLMUnavailable("budget")
        data = self.c.load(purpose, _key(purpose, prompt.render(), schema.__name__))
        if data is None:
            self.misses.append(purpose)
            raise LLMUnavailable("cassette_missing")
        return schema.model_validate(data)

    async def stream_text(self, purpose: Purpose, prompt: Prompt, budget: Any = None) -> AsyncIterator[str]:
        if budget is not None and not await budget.check(purpose):
            raise LLMUnavailable("budget")
        data = self.c.load(purpose, _key(purpose, prompt.render(), "stream"))
        if data is None:
            self.misses.append(purpose)
            raise LLMUnavailable("cassette_missing")
        for t in data:
            yield t

    async def embed(
        self, texts: list[str], task: Literal["document", "query"] = "document"
    ) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            v = self.c.load("embed", _key("embed", t))
            out.append(v if v is not None else self.fallback_embedder.vector(t))
        return out
