"""홈·할 일·플랜 (README 3.2, 3.3, 8.2)."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request, Response

from skkey.api.deps import CurrentUser, get_user
from skkey.api.errors import COMMON_RESPONSES, NOT_FOUND, ApiError
from skkey.api.params import ISO_DT, Id, parse_dt
from skkey.api.services import tasks as svc
from skkey.api.services.cards import to_card
from skkey.api.services.memory import mem_dict
from skkey.contracts.api import (
    BannerSection,
    CandidateOut,
    CandidatesSection,
    CardsSection,
    HomeResponse,
    MustKnowItem,
    MustKnowSection,
    OkResponse,
    PlanItemOut,
    PlanOut,
    PlanResetResponse,
    PlanSection,
    TaskCreate,
    TaskListResponse,
    TaskOut,
    TaskPatch,
    TasksSection,
)
from skkey.contracts.domain import KIND_ORDER_DEFAULT, Weights
from skkey.db.pool import tx
from skkey.db.repos import knowledge as kn
from skkey.db.repos import recs as rec_repo
from skkey.db.repos import tasks as repo
from skkey.db.repos import users as user_repo
from skkey.metrics.events import record_event
from skkey.rules.semester import to_kst

router = APIRouter(responses=COMMON_RESPONSES)
log = logging.getLogger("skkey.home")
CANDIDATE_WINDOW = timedelta(days=30)


def _now() -> datetime:
    return datetime.now(UTC)


async def _plan(request: Request, conn: object, user: CurrentUser, now: datetime) -> PlanOut:
    kv = mem_dict(await user_repo.list_memory(conn, user.user_id))  # type: ignore[arg-type]
    rows = await repo.list_open_for_plan(conn, user.user_id, now + timedelta(days=7))  # type: ignore[arg-type]
    weights = Weights(kind_order=kv.get("kind_order") or KIND_ORDER_DEFAULT)
    plan = request.app.state.rules.plan_today([svc.to_domain(r) for r in rows], weights, now)
    return PlanOut(
        items=[PlanItemOut(**i.model_dump()) for i in plan.items], total_minutes=plan.total_minutes
    )


@router.get("/home", response_model=HomeResponse)
async def home(request: Request, user: CurrentUser = Depends(get_user)) -> HomeResponse:
    now = _now()
    pool = request.app.state.pool_api
    uid = user.user_id

    async def section(name: str, fn):  # type: ignore[no-untyped-def]
        try:
            async with tx(pool, uid) as conn:
                return await fn(conn)
        except Exception as e:  # noqa: BLE001  한 칸이 실패하면 그 칸만 error
            log.warning("home section %s failed: %s", name, type(e).__name__)
            return None

    async def banner(conn):  # type: ignore[no-untyped-def]
        ws, we = svc.week_range(now)
        week = await repo.list_week(conn, uid, ws, we)
        open_rows = await repo.list_open_for_plan(conn, uid, now + timedelta(hours=24))
        return svc.banner(week, open_rows, now)

    async def tasks(conn):  # type: ignore[no-untyped-def]
        rows = await repo.list_home(
            conn, uid, now - timedelta(days=14), now + timedelta(days=30), svc.today_start(now)
        )
        ics = await repo.get_ics(conn, uid)
        return TasksSection(
            items=[svc.to_out(r, now) for r in rows],
            ics_connected=ics is not None,
            last_synced_at=ics["last_synced_at"] if ics else None,
            sync_error=ics["last_error"] if ics else None,
        )

    async def candidates(conn):  # type: ignore[no-untyped-def]
        return CandidatesSection(count=await repo.count_candidates(conn, uid, now, now - CANDIDATE_WINDOW))

    async def plan(conn):  # type: ignore[no-untyped-def]
        p = await _plan(request, conn, user, now)
        return PlanSection(items=p.items, total_minutes=p.total_minutes)

    async def must(conn):  # type: ignore[no-untyped-def]
        rows = await kn.must_know(conn, now)
        return MustKnowSection(
            items=[
                MustKnowItem(
                    notice_id=r["notice_id"],
                    title=r["title"],
                    summary=r["summary"],
                    deadline=r["deadline"],
                    url=r["url"],
                )
                for r in rows
            ]
        )

    async def cards(conn):  # type: ignore[no-untyped-def]
        u = await user_repo.get_user(conn, uid)
        gen = u["cards_generated_at"] if u else None
        req = u["cards_requested_at"] if u else None
        rows = await rec_repo.current_cards(conn, uid, gen)
        items = [c for c in (to_card(r, now) for r in rows) if not c.ended][:6]
        preparing = req is not None and (gen is None or req > gen)
        status = "preparing" if preparing else ("empty" if not items else "ok")
        return CardsSection(status=status, generated_at=gen, items=items if not preparing else [])

    # Run sections concurrently: each holds its own connection, so the DB round trips
    # overlap instead of adding up (SRS 3.3.2: home P95 within 3 s).
    b, t, c, p, m, k = await asyncio.gather(
        section("banner", banner),
        section("tasks", tasks),
        section("candidates", candidates),
        section("plan", plan),
        section("must_know", must),
        section("cards", cards),
    )
    return HomeResponse(
        banner=b or BannerSection(status="error"),
        tasks=t or TasksSection(status="error"),
        candidates=c or CandidatesSection(status="error"),
        plan=p or PlanSection(status="error"),
        must_know=m or MustKnowSection(status="error"),
        cards=k or CardsSection(status="error"),
    )


@router.get("/tasks", response_model=TaskListResponse)
async def list_tasks(
    request: Request,
    from_: str | None = Query(default=None, alias="from", pattern=ISO_DT, description="ISO 8601"),
    to: str | None = Query(default=None, pattern=ISO_DT, description="ISO 8601"),
    status: str | None = Query(default=None, pattern="^(todo|done)$"),
    user: CurrentUser = Depends(get_user),
) -> TaskListResponse:
    now = _now()
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await repo.list_range(conn, user.user_id, parse_dt(from_, "from"), parse_dt(to, "to"), status)
    return TaskListResponse(items=[svc.to_out(r, now) for r in rows])


@router.post("/tasks", response_model=TaskOut, status_code=201)
async def create_task(body: TaskCreate, request: Request, user: CurrentUser = Depends(get_user)) -> TaskOut:
    now = _now()
    due = body.due_at if body.due_at.tzinfo else body.due_at.replace(tzinfo=UTC)
    if due <= now:
        raise ApiError("validation_error", "마감 일시는 지금 이후여야 해요.", {"due_at": "과거 시각"})
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        import uuid

        row = await repo.create(
            conn,
            user.user_id,
            "manual",
            body.title.strip(),
            body.kind,
            due,
            body.estimated_minutes,
            external_uid=f"manual:{uuid.uuid4()}",
        )
    assert row is not None
    return svc.to_out(row, now)


async def _own_task(conn: object, user: CurrentUser, task_id: Id):  # type: ignore[no-untyped-def]
    row = await repo.get(conn, task_id)  # type: ignore[arg-type]
    if row is None or row["user_id"] != user.user_id:
        raise ApiError("not_found")
    return row


@router.patch("/tasks/{task_id:int}", response_model=TaskOut, responses=NOT_FOUND)
async def patch_task(
    task_id: Id, body: TaskPatch, request: Request, user: CurrentUser = Depends(get_user)
) -> TaskOut:
    now = _now()
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        row = await _own_task(conn, user, task_id)
        if body.status and body.status != row["status"]:
            await repo.set_status(conn, task_id, body.status, now)
            if body.status == "done":
                on_time = 1 if now <= row["due_at"] else 0
                await record_event(
                    conn, "task_done", on_time, period=to_kst(now).date().isoformat(), subject=user.anon_id
                )
        if body.estimated_minutes is not None:
            await repo.set_minutes(conn, task_id, body.estimated_minutes)
        row = await repo.get(conn, task_id)
    return svc.to_out(row, now)


@router.delete("/tasks/{task_id:int}", status_code=204, response_class=Response, responses=NOT_FOUND)
async def delete_task(task_id: Id, request: Request, user: CurrentUser = Depends(get_user)) -> Response:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        row = await _own_task(conn, user, task_id)
        if row["source"] not in svc.DELETABLE_SOURCES:
            raise ApiError(
                "forbidden", "i-Campus·학사 일정에서 온 할 일은 지울 수 없어요. 체크만 할 수 있어요."
            )
        await repo.delete(conn, task_id)
    return Response(status_code=204)


@router.get("/tasks/candidates", response_model=list[CandidateOut])
async def candidates(request: Request, user: CurrentUser = Depends(get_user)) -> list[CandidateOut]:
    now = _now()
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await repo.list_candidates(conn, user.user_id, now, now - CANDIDATE_WINDOW)
    return [
        CandidateOut(notice_id=r["notice_id"], title=r["title"], deadline=r["deadline"], url=r["url"])
        for r in rows
    ]


@router.post(
    "/tasks/candidates/{notice_id:int}/accept", response_model=TaskOut, status_code=201, responses=NOT_FOUND
)
async def accept_candidate(notice_id: Id, request: Request, user: CurrentUser = Depends(get_user)) -> TaskOut:
    now = _now()
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        n = await kn.get_notice(conn, notice_id)
        if n is None or n["deadline"] is None:
            raise ApiError("not_found")
        uid = f"notice:{notice_id}"
        row = await repo.create(
            conn,
            user.user_id,
            "notice",
            n["title"][:300],
            "other",
            n["deadline"],
            None,
            external_uid=uid,
            url=n["url"],
        )
        if row is None:
            row = await repo.find_by_uid(conn, user.user_id, "notice", uid)
    assert row is not None
    return svc.to_out(row, now)


@router.post("/tasks/candidates/{notice_id:int}/dismiss", response_model=OkResponse, responses=NOT_FOUND)
async def dismiss_candidate(
    notice_id: Id, request: Request, user: CurrentUser = Depends(get_user)
) -> OkResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        if await kn.get_notice(conn, notice_id) is None:
            raise ApiError("not_found")
        await repo.dismiss_candidate(conn, user.user_id, notice_id)
    return OkResponse(ok=True)


@router.post("/plan/reset", response_model=PlanResetResponse)
async def plan_reset(request: Request, user: CurrentUser = Depends(get_user)) -> PlanResetResponse:
    now = _now()
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        await record_event(conn, "plan_reset", 1, period=to_kst(now).date().isoformat(), subject=user.anon_id)
        plan = await _plan(request, conn, user, now)
    return PlanResetResponse(plan=plan)
