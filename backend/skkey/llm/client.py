"""OpenAI SDK를 감싼 LLM 클라이언트 (README 10.1). 제공사 이름을 아는 유일한 코드."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterator
from typing import Any, Literal

from skkey.llm.base import LLM, LLMUnavailable, Prompt, Purpose, T, l2_normalize, model_config

log = logging.getLogger("skkey.llm")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("openai").setLevel(logging.WARNING)


def _cost(usage: Any, kind: str = "small") -> float:
    prices = model_config()["prices_per_1m_tokens"].get(kind, {})
    if usage is None:
        return 0.0
    inp = getattr(usage, "input_tokens", None) or getattr(usage, "prompt_tokens", 0) or 0
    out = getattr(usage, "output_tokens", 0) or 0
    return float(inp) * prices.get("input", 0) / 1e6 + float(out) * prices.get("output", 0) / 1e6


class OpenAILLM:
    mode = "live"

    def __init__(self, api_key: str | None) -> None:
        if not api_key:
            raise ValueError("OPENAI_API_KEY가 없습니다. LLM_MODE=fake로 실행하세요.")
        from openai import AsyncOpenAI

        self.client = AsyncOpenAI(api_key=api_key, timeout=20, max_retries=0)
        cfg = model_config()
        self.small = cfg["models"]["small"]
        self.embedding_model = cfg["models"]["embedding"]
        self.dim = int(cfg["embedding_dim"])
        self.efforts: dict[str, str] = dict(cfg.get("reasoning_effort") or {})

    def _reasoning(self, purpose: str) -> dict[str, Any]:
        """models.yaml의 reasoning_effort를 요청 인자로 바꾼다. 항목이 없으면 모델 기본값을 쓴다."""
        effort = self.efforts.get(purpose, self.efforts.get("default"))
        return {"reasoning": {"effort": effort}} if effort else {}

    async def _call(self, purpose: str, fn: Any) -> Any:
        """시간 초과·5xx면 한 번만 다시 시도, 429면 다시 시도하지 않고 대안으로."""
        import openai

        for attempt in (1, 2):
            t0 = time.monotonic()
            try:
                res = await fn()
                log.info(
                    "llm ok purpose=%s model=%s ms=%d", purpose, self.small, (time.monotonic() - t0) * 1000
                )
                return res
            except openai.RateLimitError as e:
                log.warning("llm 429 purpose=%s", purpose)
                raise LLMUnavailable("rate_limited") from e
            except (openai.APITimeoutError, openai.InternalServerError, openai.APIConnectionError) as e:
                log.warning("llm fail purpose=%s attempt=%d err=%s", purpose, attempt, type(e).__name__)
                if attempt == 2:
                    raise LLMUnavailable("unavailable") from e
            except openai.APIError as e:
                log.warning("llm error purpose=%s err=%s", purpose, type(e).__name__)
                raise LLMUnavailable("error") from e
        raise LLMUnavailable("unavailable")

    async def generate_json(
        self, purpose: Purpose, prompt: Prompt, schema: type[T], budget: Any = None
    ) -> T | None:
        if budget is not None and not await budget.check(purpose):
            raise LLMUnavailable("budget")
        text = prompt.render()

        async def _go() -> Any:
            return await self.client.responses.parse(
                model=self.small, input=text, text_format=schema, store=False, **self._reasoning(purpose)
            )

        res = await self._call(purpose, _go)
        if budget is not None:
            await budget.record(purpose, _cost(getattr(res, "usage", None)))
        parsed = getattr(res, "output_parsed", None)
        if parsed is None:
            return None
        return schema.model_validate(parsed.model_dump() if hasattr(parsed, "model_dump") else parsed)

    async def stream_text(self, purpose: Purpose, prompt: Prompt, budget: Any = None) -> AsyncIterator[str]:
        if budget is not None and not await budget.check(purpose):
            raise LLMUnavailable("budget")
        text = prompt.render()

        async def _go() -> Any:
            return await self.client.responses.create(
                model=self.small, input=text, stream=True, store=False, **self._reasoning(purpose)
            )

        stream = await self._call(purpose, _go)
        usage = None
        async for ev in stream:
            et = getattr(ev, "type", "")
            if et == "response.output_text.delta":
                yield ev.delta
            elif et == "response.completed":
                usage = getattr(getattr(ev, "response", None), "usage", None)
        if budget is not None:
            await budget.record(purpose, _cost(usage))

    async def embed(
        self, texts: list[str], task: Literal["document", "query"] = "document"
    ) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 100):  # 100개씩 묶어 보낸다
            batch = texts[i : i + 100]

            async def _go(b: list[str] = batch) -> Any:
                return await self.client.embeddings.create(
                    model=self.embedding_model, input=b, dimensions=self.dim
                )

            res = await self._call("embed", _go)
            out += [l2_normalize(list(d.embedding)) for d in res.data]
        return out


def build_llm(mode: str, api_key: str | None, cassette_dir: str = "tests/cassettes") -> LLM:
    from skkey.llm.fake import FakeLLM
    from skkey.llm.recorder import RecordingLLM, ReplayLLM

    if mode == "fake":
        return FakeLLM()
    if mode == "replay":
        return ReplayLLM(cassette_dir)
    if mode == "record":
        return RecordingLLM(OpenAILLM(api_key), cassette_dir)
    return OpenAILLM(api_key)
