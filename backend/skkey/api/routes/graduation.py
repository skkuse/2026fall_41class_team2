"""졸업요건 (README 3.6, 3.7, 8.2, 8.3)."""

from __future__ import annotations

import time
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from skkey.api.background import api_budget
from skkey.api.deps import CurrentUser, get_user
from skkey.api.errors import COMMON_RESPONSES, NOT_FOUND, ApiError
from skkey.api.services import graduation as svc
from skkey.api.services.memory import mem_dict
from skkey.api.services.tasks import today_start
from skkey.contracts.agent import ChatEventEnvelope
from skkey.contracts.api import (
    ChatRequest,
    ErrorResponse,
    GraduationMetaResponse,
    HistoryItem,
    HistoryResponse,
    ReportCreate,
    ReportListResponse,
    ReportOut,
    RoadmapInvalidResponse,
    RoadmapVerifyRequest,
    TranscriptPut,
    TranscriptRecordOut,
    TranscriptResponse,
)
from skkey.contracts.domain import EvalInput, Roadmap
from skkey.db.pool import tx
from skkey.db.repos import grad as repo
from skkey.db.repos import knowledge as kn
from skkey.db.repos import users as user_repo
from skkey.rules.semester import next_semester

router = APIRouter(responses=COMMON_RESPONSES)
CHAT_MAX = 500


def _now() -> datetime:
    return datetime.now(UTC)


async def _year(conn: object, user_id: str) -> int | None:
    kv = mem_dict(await user_repo.list_memory(conn, user_id))  # type: ignore[arg-type]
    y = kv.get("admission_year")
    return int(y) if y is not None else None


@router.get("/graduation/meta", response_model=GraduationMetaResponse)
async def grad_meta(request: Request, user: CurrentUser = Depends(get_user)) -> GraduationMetaResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        year = await _year(conn, user.user_id)
        rules = await svc.load_rules(conn, year)
    return svc.build_meta(rules, year)


async def _transcript(conn: object, user_id: str) -> TranscriptResponse:
    rows = await repo.list_transcript(conn, user_id)  # type: ignore[arg-type]
    kv = mem_dict(await user_repo.list_memory(conn, user_id))  # type: ignore[arg-type]
    evals = {
        k.split(":", 1)[1]: EvalInput(done=bool((v or {}).get("done")))
        for k, v in kv.items()
        if k.startswith("evaluation:")
    }
    updated = max((r["updated_at"] for r in rows), default=None)
    return TranscriptResponse(
        records=[
            TranscriptRecordOut(
                record_id=r["record_id"],
                course_code=r["course_code"],
                course_name=r["course_name"],
                credit=float(r["credit"]),
                semester=r["semester"],
                area=r["area"],
            )
            for r in rows
        ],
        evaluations=evals,
        updated_at=updated,
    )


@router.get("/transcript", response_model=TranscriptResponse)
async def get_transcript(request: Request, user: CurrentUser = Depends(get_user)) -> TranscriptResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        return await _transcript(conn, user.user_id)


@router.put("/transcript", response_model=TranscriptResponse)
async def put_transcript(
    body: TranscriptPut, request: Request, user: CurrentUser = Depends(get_user)
) -> TranscriptResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        year = await _year(conn, user.user_id)
        rules = await svc.load_rules(conn, year)
        if not rules:
            raise ApiError(
                "validation_error",
                "아직 이 학번의 졸업 규정이 준비되지 않았어요.",
                {"admission_year": str(year)},
            )
        records = svc.check_transcript(body, rules)
        await repo.replace_transcript(conn, user.user_id, records)
        names = {r.area: str(r.detail.get("name", r.area)) for r in rules if r.kind == "evaluation"}
        for k, v in body.evaluations.items():
            await user_repo.upsert_memory_key(
                conn,
                user.user_id,
                f"evaluation:{k}",
                "academic",
                f"{names.get(k, k)} 수행: {'예' if v.done else '아니오'}",
                "user_edit",
                {"done": v.done},
            )
        return await _transcript(conn, user.user_id)


@router.post(
    "/graduation/chat",
    responses={
        200: {
            "description": "text/event-stream (ChatEvent)",
            "content": {"text/event-stream": {"schema": ChatEventEnvelope.model_json_schema()}},
        },
        422: {"model": ErrorResponse, "description": "input_too_long"},
        429: {"model": ErrorResponse, "description": "chat_limit_exceeded"},
    },
)
async def chat(
    body: ChatRequest, request: Request, user: CurrentUser = Depends(get_user)
) -> EventSourceResponse:
    msg = body.message.strip()
    if len(msg) > CHAT_MAX:
        raise ApiError("input_too_long", "질문은 500자까지 쓸 수 있어요.")
    if not msg:
        raise ApiError("validation_error", "질문을 입력해 주세요.", {"message": "비어 있음"})
    st = request.app.state
    async with tx(st.pool_api, user.user_id) as conn:
        used = await repo.count_user_messages_since(conn, user.user_id, today_start(_now()))
        if used >= st.settings.chat_daily_limit:
            raise ApiError("chat_limit_exceeded")
        msg_id = await repo.add_message(conn, user.user_id, "user", msg)  # 실패해도 한 개로 센다
    stream = svc.chat_stream(st, user, msg, api_budget(st.pool_api), msg_id)
    return EventSourceResponse(
        stream, ping=15, headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.get("/graduation/history", response_model=HistoryResponse)
async def history(
    request: Request, limit: int = Query(default=30, ge=1, le=100), user: CurrentUser = Depends(get_user)
) -> HistoryResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await repo.history(conn, user.user_id, limit)
    return HistoryResponse(
        items=[
            HistoryItem(
                msg_id=r["msg_id"],
                role=r["role"],
                content=r["content"],
                created_at=r["created_at"],
                payload=r["payload"],
            )
            for r in rows
        ]
    )


@router.get("/roadmap", response_model=Roadmap | None)
async def get_roadmap(request: Request, user: CurrentUser = Depends(get_user)) -> Roadmap | None:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await repo.load_roadmap(conn, user.user_id)
    return svc.roadmap_from_rows(rows)


@router.post(
    "/roadmap/verify",
    response_model=Roadmap,
    responses={
        **NOT_FOUND,
        422: {"model": RoadmapInvalidResponse, "description": "roadmap_invalid / validation_error"},
    },
)
async def verify_roadmap(
    body: RoadmapVerifyRequest, request: Request, user: CurrentUser = Depends(get_user)
) -> Roadmap | JSONResponse:
    t0 = time.monotonic()
    st = request.app.state
    now = _now()
    async with tx(st.pool_api, user.user_id) as conn:
        try:
            rows = await repo.load_roadmap(conn, user.user_id, body.plan_id)
        except Exception:  # noqa: BLE001  잘못된 uuid
            rows = []
        rm = svc.roadmap_from_rows(rows)
        if rm is None:
            raise ApiError("not_found")
        year = await _year(conn, user.user_id)
        rules = await svc.load_rules(conn, year)
        nxt = next_semester(now)
        offered = {r["course_code"] for r in await kn.offerings(conn, nxt)}
        new = svc.apply_changes(rm, body.changes, rules, offered or None, nxt)
        kv = mem_dict(await user_repo.list_memory(conn, user.user_id))
        transcript = svc.transcript_from(await repo.list_transcript(conn, user.user_id), kv)
        violations = st.rules.verify(new, transcript, rules)
        if violations:
            st.latency.add("roadmap_verify", (time.monotonic() - t0) * 1000)
            raise ApiError("roadmap_invalid", None, {"violations": [v.model_dump() for v in violations]})
        await repo.save_roadmap(conn, user.user_id, new.model_dump(mode="json"))
    st.latency.add("roadmap_verify", (time.monotonic() - t0) * 1000)
    return new


@router.post("/reports", response_model=ReportOut, status_code=201, responses=NOT_FOUND)
async def create_report(
    body: ReportCreate, request: Request, user: CurrentUser = Depends(get_user)
) -> ReportOut:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        if body.msg_id is not None:
            m = await repo.get_message(conn, body.msg_id)
            if m is None or str(m["user_id"]) != user.user_id:
                raise ApiError("not_found")
        rid = await repo.create_report(
            conn, user.user_id, "student", body.content.strip(), msg_id=body.msg_id
        )
        rows = await repo.my_reports(conn, user.user_id)
    r = next(x for x in rows if x["report_id"] == rid)
    return ReportOut(**dict(r))


@router.get("/reports/mine", response_model=ReportListResponse)
async def my_reports(request: Request, user: CurrentUser = Depends(get_user)) -> ReportListResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await repo.my_reports(conn, user.user_id)
    return ReportListResponse(items=[ReportOut(**dict(r)) for r in rows])
