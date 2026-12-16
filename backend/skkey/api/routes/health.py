"""운영: GET /health (README 8.2)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from skkey.contracts.api import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse, responses={503: {"model": HealthResponse}})
async def health(request: Request) -> HealthResponse | JSONResponse:
    st = request.app.state
    try:
        async with asyncio.timeout(2):
            async with st.pool_api.acquire() as conn:
                await conn.fetchval("select 1")
        return HealthResponse(status="ok", db="ok", version=st.settings.git_sha)
    except Exception:  # noqa: BLE001
        return JSONResponse(
            HealthResponse(status="error", db="error", version=st.settings.git_sha).model_dump(),
            status_code=503,
        )


@router.head("/health", include_in_schema=False)
async def health_head(request: Request) -> Response:
    """상태 확인 서비스(UptimeRobot 등)는 HEAD로 묻는다. GET과 같은 검사를 하고 본문 없이 상태 코드만 돌려준다."""
    result = await health(request)
    return Response(status_code=result.status_code if isinstance(result, JSONResponse) else 200)
