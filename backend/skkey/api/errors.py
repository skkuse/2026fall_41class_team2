"""오류 형식은 하나: {"error": {"code", "message"}} (README 8.1)."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from skkey.contracts.api import ERROR_STATUS

log = logging.getLogger("skkey.api")

DEFAULT_MESSAGES: dict[str, str] = {
    "unauthorized": "로그인이 필요해요.",
    "session_expired": "오랫동안 쓰지 않아 로그아웃되었어요. 다시 로그인해 주세요.",
    "forbidden": "권한이 없어요.",
    "onboarding_required": "가입 단계를 먼저 마쳐 주세요.",
    "not_found": "찾을 수 없어요.",
    "validation_error": "입력 형식을 확인해 주세요.",
    "input_too_long": "입력이 너무 길어요.",
    "chat_limit_exceeded": "오늘 질문을 모두 썼어요. 내일 다시 물어봐 주세요.",
    "ics_fetch_failed": "일정 파일을 읽지 못했어요. 주소를 다시 확인해 주세요.",
    "roadmap_invalid": "바꾼 로드맵이 졸업 조건을 맞추지 못해요.",
    "llm_unavailable": "지금은 이 기능을 쓸 수 없어요.",
    "internal": "잠시 후 다시 시도해 주세요.",
    "timeout": "응답이 늦어지고 있어요. 잠시 후 다시 시도해 주세요.",
}


class ApiError(Exception):
    def __init__(self, code: str, message: str | None = None, details: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.message = message or DEFAULT_MESSAGES.get(code, DEFAULT_MESSAGES["internal"])
        self.details = details
        self.status = ERROR_STATUS.get(code, 500)


def error_body(
    code: str, message: str | None = None, details: dict[str, Any] | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message or DEFAULT_MESSAGES.get(code, "")}
    if details is not None:
        body["details"] = details
    return {"error": body}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(error_body(exc.code, exc.message, exc.details), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        details: dict[str, Any] = {}
        for e in exc.errors():
            loc = ".".join(str(x) for x in e.get("loc", []) if x not in ("body", "query", "path"))
            details[loc or "body"] = e.get("msg", "invalid")
        return JSONResponse(error_body("validation_error", None, details), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        status = exc.status_code
        if status == 400:  # 본문을 읽지 못함 → 입력 형식 오류
            status = 422
        code = {
            401: "unauthorized",
            403: "forbidden",
            404: "not_found",
            405: "not_found",
            422: "validation_error",
        }.get(status, "internal")
        return JSONResponse(error_body(code), status_code=status, headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        import asyncpg

        if isinstance(
            exc,
            (
                UnicodeError,
                asyncpg.DataError,
                asyncpg.CharacterNotInRepertoireError,
                asyncpg.UntranslatableCharacterError,
            ),
        ):
            return JSONResponse(
                error_body("validation_error", None, {"body": "쓸 수 없는 글자가 있어요"}), status_code=422
            )
        log.error("unhandled error: %s", type(exc).__name__, exc_info=exc)
        return JSONResponse(error_body("internal"), status_code=500)


def _err(desc: str) -> dict[str, Any]:
    from skkey.contracts.api import ErrorResponse

    return {"description": desc, "model": ErrorResponse}


# 모든 인증 엔드포인트에 공통으로 문서화하는 오류 응답
COMMON_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: _err("unauthorized / session_expired"),
    403: _err("forbidden / onboarding_required"),
    422: _err("validation_error"),
    500: _err("internal"),
}
NOT_FOUND = {404: _err("not_found")}
