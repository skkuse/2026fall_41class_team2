"""LLM 인터페이스 (README 10.1). 다른 코드는 제공사 이름을 모른다."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Protocol, TypeVar

import yaml
from pydantic import BaseModel

from skkey.llm.privacy import scrub

Purpose = Literal["chat", "chat_understand", "settings", "rerank", "cleanup", "claim_check"]
T = TypeVar("T", bound=BaseModel)

PROMPT_DIR = Path(__file__).parent / "prompts"


class LLMUnavailable(Exception):
    """예산 초과, 한도(429), 장애, 시간 초과, 카세트 없음 등. 호출하는 쪽이 대안으로 넘어간다."""


class _Safe(dict):  # type: ignore[type-arg]
    def __missing__(self, k: str) -> str:
        return "{" + k + "}"


@dataclass
class Prompt:
    name: str
    vars: dict[str, Any] = field(default_factory=dict)

    def render(self) -> str:
        header = (PROMPT_DIR / "_header.md").read_text(encoding="utf-8").strip()
        body = (PROMPT_DIR / f"{self.name}.md").read_text(encoding="utf-8")
        vals = {
            k: (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str))
            for k, v in self.vars.items()
        }
        return scrub(header + "\n\n" + body.format_map(_Safe(vals)))


class Budget(Protocol):
    async def check(self, purpose: str) -> bool: ...
    async def record(self, purpose: str, cost: float) -> None: ...


class LLM(Protocol):
    mode: str

    async def generate_json(
        self, purpose: Purpose, prompt: Prompt, schema: type[T], budget: Any = None
    ) -> T | None: ...

    def stream_text(self, purpose: Purpose, prompt: Prompt, budget: Any = None) -> AsyncIterator[str]: ...

    async def embed(self, texts: list[str], task: Literal["document", "query"]) -> list[list[float]]: ...


@lru_cache
def model_config() -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((Path(__file__).parent / "models.yaml").read_text(encoding="utf-8"))
    return data


def l2_normalize(v: list[float]) -> list[float]:
    n = sum(x * x for x in v) ** 0.5
    return [x / n for x in v] if n > 0 else v
