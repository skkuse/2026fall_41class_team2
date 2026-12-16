"""내 기억 (README 3.10, 8.2)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, Response

from skkey.api.deps import CurrentUser, get_user
from skkey.api.errors import COMMON_RESPONSES, NOT_FOUND, ApiError
from skkey.api.params import Id
from skkey.api.services import memory as svc
from skkey.contracts.api import MemoryItem, MemoryPatch, MemoryResponse, TranscriptSummary
from skkey.contracts.domain import KIND_ORDER_DEFAULT
from skkey.contracts.interests import INTERESTS
from skkey.db.pool import tx
from skkey.db.repos import grad as grad_repo
from skkey.db.repos import users as repo
from skkey.rules import semester as sem

router = APIRouter(responses=COMMON_RESPONSES)


def _item(r: Any) -> MemoryItem:
    return MemoryItem(
        memory_id=r["memory_id"],
        category=r["category"],
        content=r["content"],
        source=r["source"],
        updated_at=r["updated_at"],
        editable=svc.editable(r),
        deletable=svc.deletable(r),
        key=r["key"],
        value=r["value"],
    )


@router.get("/memory", response_model=MemoryResponse)
async def list_memory(request: Request, user: CurrentUser = Depends(get_user)) -> MemoryResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await repo.list_memory(conn, user.user_id)
        tr = await grad_repo.list_transcript(conn, user.user_id)
    items = [_item(r) for r in rows if not (r["key"] or "").startswith("evaluation:") or True]
    return MemoryResponse(
        items=items,
        transcript_summary=TranscriptSummary(
            courses=sum(1 for r in tr if r["course_code"]), credits=float(sum(float(r["credit"]) for r in tr))
        ),
    )


def _structured(key: str, value: Any, now: datetime, max_credits: int = 21) -> tuple[str, Any]:
    """구조화 키 값 검사 → (content, value)."""
    if key == "student_no":
        if (
            not isinstance(value, str)
            or not value.isdigit()
            or len(value) != 10
            or not value.startswith("20")
        ):
            raise ApiError("validation_error", "학번은 20으로 시작하는 10자리 숫자예요.", {"value": "형식"})
        return svc.describe(key, value), value
    if key == "target_semester":
        if (
            not isinstance(value, str)
            or not sem.is_semester(value)
            or sem.key(value) < sem.key(sem.next_semester(now))
        ):
            raise ApiError(
                "validation_error",
                "목표 학기는 다음 학기 이후의 'YYYY-1' 또는 'YYYY-2'예요.",
                {"value": "형식"},
            )
        return svc.describe(key, value), value
    if key == "credits_per_semester":
        if not isinstance(value, int) or isinstance(value, bool) or not (1 <= value <= max_credits):
            raise ApiError("validation_error", f"학기당 학점은 1~{max_credits}이에요.", {"value": "범위"})
        return svc.describe(key, value), value
    if key == "interests":
        if (
            not isinstance(value, list)
            or not (1 <= len(value) <= 5)
            or any(v not in INTERESTS for v in value)
        ):
            raise ApiError("validation_error", "관심 분야는 목록에서 1~5개예요.", {"value": "목록"})
        return svc.describe(key, value), value
    if key == "kind_order":
        if not isinstance(value, list) or sorted(value) != sorted(KIND_ORDER_DEFAULT):
            raise ApiError("validation_error", "종류 순서는 다섯 종류의 순열이에요.", {"value": "순열"})
        return "오늘의 플랜 순서 설정", value
    if key == "honors":
        if not isinstance(value, bool):
            raise ApiError("validation_error", "참/거짓 값이에요.", {"value": "형식"})
        return svc.describe(key, value), value
    if key == "settings_text":
        if not isinstance(value, str) or len(value) > 500:
            raise ApiError("validation_error", "500자 이하 글이에요.", {"value": "길이"})
        return svc.describe(key, value), value
    if key.startswith("evaluation:"):
        if not isinstance(value, dict) or not isinstance(value.get("done"), bool):
            raise ApiError(
                "validation_error", "수행 여부(done)를 참/거짓으로 보내 주세요.", {"value": "형식"}
            )
        return "", value
    raise ApiError("forbidden", "이 항목은 고칠 수 없어요.")


@router.patch("/memory/{memory_id:int}", response_model=MemoryItem, responses=NOT_FOUND)
async def patch_memory(
    memory_id: Id, body: MemoryPatch, request: Request, user: CurrentUser = Depends(get_user)
) -> MemoryItem:
    now = datetime.now(UTC)
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        r = await repo.get_memory(conn, memory_id)
        if r is None or str(r["user_id"]) != user.user_id:
            raise ApiError("not_found")
        if not svc.editable(r):
            raise ApiError("forbidden", "이 항목은 고칠 수 없어요.")
        key = r["key"]
        if key and not key.startswith("fact:"):
            value = body.value if body.value is not None else None
            if value is None:
                raise ApiError("validation_error", "구조화 항목은 value로 고쳐 주세요.", {"value": "필요"})
            content, value = _structured(key, value, now)
            if key.startswith("evaluation:"):
                content = r["content"].rsplit(":", 1)[0] + f": {'예' if value['done'] else '아니오'}"
            await repo.update_memory(conn, memory_id, content, value)
            if key == "student_no":  # 학번을 고치면 입학년도도 다시 계산
                y = int(value[:4])
                await repo.upsert_memory_key(
                    conn,
                    user.user_id,
                    "admission_year",
                    "academic",
                    svc.describe("admission_year", y),
                    "user_edit",
                    y,
                )
        else:
            if not body.content:
                raise ApiError("validation_error", "내용을 입력해 주세요.", {"content": "필요"})
            if (
                svc.validate_proposal(
                    svc.MemoryUpdate(category=r["category"], content=body.content), None, now
                )
                is None
            ):
                raise ApiError(
                    "validation_error", "개인정보가 들어간 내용은 저장할 수 없어요.", {"content": "개인정보"}
                )
            await repo.update_memory(conn, memory_id, body.content, r["value"])
        r = await repo.get_memory(conn, memory_id)
    return _item(r)


@router.delete("/memory/{memory_id:int}", status_code=204, response_class=Response, responses=NOT_FOUND)
async def delete_memory(memory_id: Id, request: Request, user: CurrentUser = Depends(get_user)) -> Response:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        r = await repo.get_memory(conn, memory_id)
        if r is None or str(r["user_id"]) != user.user_id:
            raise ApiError("not_found")
        if not svc.deletable(r):
            raise ApiError(
                "forbidden", "학번·입학년도는 진단에 필요해서 지울 수 없어요. 고치기만 할 수 있어요."
            )
        await repo.delete_memory(conn, memory_id)
    return Response(status_code=204)
