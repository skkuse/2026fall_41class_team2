"""계정·메타 (README 8.2)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Request, Response

from skkey.api.deps import CurrentUser, Identity, get_identity, get_user, load_user_row, touch_session
from skkey.api.errors import COMMON_RESPONSES, ApiError
from skkey.api.services import ics as ics_svc
from skkey.api.services.memory import build_context, mem_dict, rec_pref_text
from skkey.contracts.api import (
    ErrorResponse,
    IcsLinkRequest,
    IcsLinkResponse,
    InterestsResponse,
    InterpretedSettings,
    MeResponse,
    MeSettings,
    OkResponse,
    OnboardingRequest,
    SettingsRequest,
    SettingsResponse,
)
from skkey.contracts.domain import KIND_ORDER_DEFAULT
from skkey.contracts.interests import INTERESTS
from skkey.db.pool import tx
from skkey.db.repos import grad as grad_repo
from skkey.db.repos import tasks as task_repo
from skkey.db.repos import users as repo
from skkey.rules.semester import to_kst

router = APIRouter(responses=COMMON_RESPONSES)


def _now() -> datetime:
    return datetime.now(UTC)


@router.get("/meta/interests", response_model=InterestsResponse)
async def interests(_: Identity = Depends(get_identity)) -> InterestsResponse:
    return InterestsResponse(interests=INTERESTS)


async def chat_remaining(conn: Any, request: Request, user_id: str) -> int:
    from skkey.api.services.tasks import today_start

    used = await grad_repo.count_user_messages_since(conn, user_id, today_start(_now()))
    return max(0, request.app.state.settings.chat_daily_limit - used)


@router.get("/me", response_model=MeResponse)
async def me(request: Request, ident: Identity = Depends(get_identity)) -> MeResponse:
    row = await load_user_row(request, ident.user_id)
    if row is None:
        return MeResponse(onboarded=False, email=ident.email)
    await touch_session(request, ident, row)
    async with tx(request.app.state.pool_api, ident.user_id) as conn:
        kv = mem_dict(await repo.list_memory(conn, ident.user_id))
        ics = await task_repo.get_ics(conn, ident.user_id)
        remaining = await chat_remaining(conn, request, ident.user_id)
    return MeResponse(
        onboarded=True,
        email=row["email"],
        role=row["role"],
        student_no=kv.get("student_no"),
        admission_year=kv.get("admission_year"),
        settings=MeSettings(
            kind_order=kv.get("kind_order") or KIND_ORDER_DEFAULT, settings_text=kv.get("settings_text")
        ),
        ics_connected=ics is not None,
        ics_last_synced_at=ics["last_synced_at"] if ics else None,
        chat_remaining_today=remaining,
        target_semester=kv.get("target_semester"),
        credits_per_semester=kv.get("credits_per_semester"),
    )


@router.post("/me/onboarding", response_model=OkResponse, status_code=201)
async def onboarding(
    body: OnboardingRequest, request: Request, ident: Identity = Depends(get_identity)
) -> OkResponse:
    from skkey.api.services.academic import copy_academic_tasks

    if not body.consent:
        raise ApiError(
            "validation_error", "개인정보 수집·이용에 동의해야 가입할 수 있어요.", {"consent": "동의 필요"}
        )
    bad = [i for i in body.interests if i not in INTERESTS]
    if bad or len(set(body.interests)) != len(body.interests):
        raise ApiError(
            "validation_error", "관심 분야는 목록에서 1~5개 골라 주세요.", {"interests": "목록 밖 값"}
        )
    settings = request.app.state.settings
    now = _now()
    year = int(body.student_no[:4])
    role = "admin" if ident.email.lower() in settings.admin_email_list else "student"
    async with tx(request.app.state.pool_api, ident.user_id) as conn:
        if await repo.get_user(conn, ident.user_id):
            return OkResponse(ok=True)
        await repo.create_user(conn, ident.user_id, ident.email, role, now)
        await repo.upsert_memory_key(
            conn,
            ident.user_id,
            "student_no",
            "academic",
            f"학번 {body.student_no}",
            "signup",
            body.student_no,
        )
        await repo.upsert_memory_key(
            conn, ident.user_id, "admission_year", "academic", f"{year}학번(입학년도 {year})", "signup", year
        )
        await repo.upsert_memory_key(
            conn,
            ident.user_id,
            "interests",
            "interest",
            "관심 분야: " + ", ".join(body.interests),
            "signup",
            body.interests,
        )
        await copy_academic_tasks(conn, ident.user_id, year, now)
    request.app.state.bg.enqueue_cards(ident.user_id)
    return OkResponse(ok=True)


@router.put("/me/settings", response_model=SettingsResponse)
async def put_settings(
    body: SettingsRequest, request: Request, user: CurrentUser = Depends(get_user)
) -> SettingsResponse:
    import asyncio

    from skkey.api.background import api_budget

    if sorted(body.kind_order) != sorted(KIND_ORDER_DEFAULT):
        raise ApiError(
            "validation_error", "종류 순서는 다섯 종류를 한 번씩 담아야 해요.", {"kind_order": "순열 아님"}
        )
    text = (body.settings_text or "").strip() or None
    now = _now()
    st = request.app.state
    async with tx(st.pool_api, user.user_id) as conn:
        rows = await repo.list_memory(conn, user.user_id)
        kv = mem_dict(rows)
        await repo.upsert_memory_key(
            conn,
            user.user_id,
            "kind_order",
            "preference",
            "오늘의 플랜 순서 설정",
            "setting",
            list(body.kind_order),
        )
        changed = text != kv.get("settings_text")
        if changed:
            if text:
                await repo.upsert_memory_key(
                    conn,
                    user.user_id,
                    "settings_text",
                    "preference",
                    f"추천에 바라는 점: {text}",
                    "setting",
                    text,
                )
            else:
                await repo.delete_memory_key(conn, user.user_id, "settings_text")
                await repo.delete_memory_key(conn, user.user_id, "rec_pref")
    interpreted: InterpretedSettings | None = None
    fallback = False
    if changed and text:
        ctx = build_context(rows, user.anon_id, now, api_budget(st.pool_api))
        try:
            res = await asyncio.wait_for(st.agent.interpret_settings(ctx, text), timeout=20)
        except Exception:  # noqa: BLE001
            res = None
        async with tx(st.pool_api, user.user_id) as conn:
            if res is not None and res.used_llm and res.rec_pref is not None:
                await repo.upsert_memory_key(
                    conn,
                    user.user_id,
                    "rec_pref",
                    "preference",
                    "; ".join(rec_pref_text(res.rec_pref)) or "추천 선호(해석 결과)",
                    "setting",
                    res.rec_pref,
                )
                from skkey.api.services.memory import save_proposals
                from skkey.contracts.domain import MemoryUpdate

                await save_proposals(
                    conn,
                    user.user_id,
                    [MemoryUpdate(category="fact", content=f) for f in res.facts],
                    "setting",
                    kv.get("student_no"),
                    now,
                )
                interpreted = InterpretedSettings(
                    preferences=rec_pref_text(res.rec_pref), facts=list(res.facts)
                )
            else:
                fallback = True  # 글을 그대로 preference로 저장(이미 settings_text로 저장됨)
                await repo.delete_memory_key(conn, user.user_id, "rec_pref")
            await repo.request_cards(conn, user.user_id, now)
        st.bg.enqueue_cards(user.user_id, use_llm=True)
    elif changed:
        async with tx(st.pool_api, user.user_id) as conn:
            await repo.request_cards(conn, user.user_id, now)
        st.bg.enqueue_cards(user.user_id, use_llm=True)
    return SettingsResponse(
        kind_order=body.kind_order, settings_text=text, interpreted=interpreted, fallback=fallback
    )


@router.put(
    "/me/ics-link",
    response_model=IcsLinkResponse,
    responses={422: {"model": ErrorResponse, "description": "ics_fetch_failed / validation_error"}},
)
async def put_ics(
    body: IcsLinkRequest, request: Request, user: CurrentUser = Depends(get_user)
) -> IcsLinkResponse:
    url = body.url.strip()
    if not ics_svc.valid_url(url):
        raise ApiError("ics_fetch_failed")
    now = _now()
    try:
        data = await ics_svc.fetch(url, timeout=10)
        items, start, end = ics_svc.parse(data, now)
    except ics_svc.IcsError as e:
        raise ApiError("ics_fetch_failed") from e
    key = request.app.state.settings.ics_encryption_key
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        await task_repo.upsert_ics(conn, user.user_id, ics_svc.encrypt(key, url))
        created, _ = await ics_svc.sync_items(conn, user.user_id, items, start, end)
        await task_repo.mark_ics(conn, user.user_id, now, None)
    return IcsLinkResponse(ics_connected=True, last_synced_at=now, imported=created)


@router.delete("/me/ics-link", response_model=OkResponse)
async def delete_ics(request: Request, user: CurrentUser = Depends(get_user)) -> OkResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        await task_repo.delete_ics(conn, user.user_id)
        await task_repo.delete_open_ics(conn, user.user_id)
    return OkResponse(ok=True)


@router.delete("/me", status_code=204, response_class=Response)
async def delete_me(request: Request, user: CurrentUser = Depends(get_user)) -> Response:
    st = request.app.state
    async with tx(st.pool_api, user.user_id) as conn:
        await repo.delete_user(conn, user.user_id)
    key = st.settings.supabase_service_role_key
    if key:
        try:
            async with httpx.AsyncClient(timeout=10) as c:
                await c.delete(
                    f"{st.settings.supabase_url}/auth/v1/admin/users/{user.user_id}",
                    headers={"apikey": key, "Authorization": f"Bearer {key}"},
                )
        except httpx.HTTPError:
            pass
    return Response(status_code=204)


def kst_day(now: datetime) -> str:
    return to_kst(now).date().isoformat()
