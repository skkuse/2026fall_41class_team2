"""하루 LLM 예산 (README 10.1). Agent는 DB에 쓰지 않으므로 API·정기 작업이 콜백을 만든다."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from skkey.contracts.agent import BudgetHandle
from skkey.llm.base import model_config


def make_budget(
    usage_today: Callable[[str | None], Awaitable[tuple[int, float]]],
    record: Callable[[str, float], Awaitable[None]],
    share: float = 1.0,
) -> BudgetHandle:
    """usage_today(purpose|None) → (오늘 호출 수, 추정 비용 합). share: 그 호출자가 쓸 수 있는 예산 비율."""
    cfg = model_config()["daily_budget"]

    async def _check(purpose: str) -> bool:
        calls, usd = await usage_today(None)
        if calls >= int(cfg["generate_calls"]) or usd >= float(cfg["usd"]):
            return False
        if purpose == "cleanup" or share < 1.0:
            s = float(cfg.get("cleanup_share", 0.5)) if purpose == "cleanup" else share
            c_calls, c_usd = await usage_today("cleanup")
            if c_calls >= int(cfg["generate_calls"]) * s or c_usd >= float(cfg["usd"]) * s:
                return False
        return True

    return BudgetHandle(_check, record)
