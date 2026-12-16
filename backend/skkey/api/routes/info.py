"""소식·추천·공고·링크 (README 3.4, 3.5, 3.8, 3.9, 8.2)."""

from __future__ import annotations

import base64
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Request

from skkey.api.deps import CurrentUser, get_user
from skkey.api.errors import COMMON_RESPONSES, NOT_FOUND, ApiError
from skkey.api.params import Id
from skkey.api.services.cards import reaction_summary_text, summarize_reactions, to_card
from skkey.api.services.memory import mem_dict
from skkey.contracts.api import (
    LinkListResponse,
    LinkOut,
    MustKnowItem,
    MustKnowResponse,
    NoticeCategory,
    NoticeListResponse,
    NoticeOut,
    PostingCategory,
    PostingListResponse,
    PostingOut,
    ReactionRequest,
    ReactionResponse,
    RecommendationsResponse,
    ToTasksResponse,
)
from skkey.db.pool import tx
from skkey.db.repos import knowledge as kn
from skkey.db.repos import ops as ops_repo
from skkey.db.repos import recs as rec_repo
from skkey.db.repos import tasks as task_repo
from skkey.db.repos import users as user_repo
from skkey.metrics.events import record_event
from skkey.rules.semester import to_kst

router = APIRouter(responses=COMMON_RESPONSES)


def _now() -> datetime:
    return datetime.now(UTC)


def _enc_cursor(posted_at: datetime, notice_id: Id) -> str:
    return base64.urlsafe_b64encode(f"{posted_at.isoformat()}|{notice_id}".encode()).decode()


def _dec_cursor(c: str) -> tuple[datetime, int]:
    try:
        a, b = base64.urlsafe_b64decode(c.encode()).decode().split("|")
        return datetime.fromisoformat(a), int(b)
    except Exception as e:  # noqa: BLE001
        raise ApiError("validation_error", "cursor 형식이 잘못되었어요.", {"cursor": "invalid"}) from e


@router.get("/notices", response_model=NoticeListResponse)
async def notices(
    request: Request,
    category: NoticeCategory | None = None,
    q: str | None = Query(default=None, max_length=100),
    cursor: str | None = Query(default=None, max_length=200),
    user: CurrentUser = Depends(get_user),
) -> NoticeListResponse:
    cur = _dec_cursor(cursor) if cursor else None
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await kn.list_notices(conn, category, (q or "").strip() or None, cur, limit=21)
    items = [
        NoticeOut(
            notice_id=r["notice_id"],
            category=r["category"],
            title=r["title"],
            summary=r["summary"],
            posted_at=r["posted_at"],
            deadline=r["deadline"],
            url=r["url"],
        )
        for r in rows[:20]
    ]
    nxt = _enc_cursor(rows[19]["posted_at"], rows[19]["notice_id"]) if len(rows) > 20 else None
    return NoticeListResponse(items=items, next_cursor=nxt)


@router.get("/must-know", response_model=MustKnowResponse)
async def must_know(request: Request, user: CurrentUser = Depends(get_user)) -> MustKnowResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await kn.must_know(conn, _now())
    return MustKnowResponse(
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


@router.get("/recommendations", response_model=RecommendationsResponse)
async def recommendations(
    request: Request, saved: bool = False, user: CurrentUser = Depends(get_user)
) -> RecommendationsResponse:
    now = _now()
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        if saved:
            rows = await rec_repo.saved_cards(conn, user.user_id)
            return RecommendationsResponse(items=[to_card(r, now) for r in rows])
        u = await user_repo.get_user(conn, user.user_id)
        gen = u["cards_generated_at"] if u else None
        req = u["cards_requested_at"] if u else None
        rows = await rec_repo.current_cards(conn, user.user_id, gen)
    items = [c for c in (to_card(r, now) for r in rows) if not c.ended][:6]
    preparing = req is not None and (gen is None or req > gen)
    status = "preparing" if preparing else ("empty" if not items else "ok")
    return RecommendationsResponse(status=status, generated_at=gen, items=items)


@router.post("/recommendations/{rec_id:int}/reaction", response_model=ReactionResponse, responses=NOT_FOUND)
async def react(
    rec_id: Id, body: ReactionRequest, request: Request, user: CurrentUser = Depends(get_user)
) -> ReactionResponse:
    now = _now()
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        row = await rec_repo.get_rec(conn, rec_id)
        own = row is not None and await conn.fetchval(
            "select exists(select 1 from private.recommendations where rec_id = $1 and user_id = $2)",
            rec_id,
            user.user_id,
        )
        if row is None or not own:
            raise ApiError("not_found")
        prev = row["reaction"]
        if prev != body.reaction:
            await rec_repo.set_reaction(conn, rec_id, body.reaction, now)
            ev = await conn.fetchrow(
                "select topics from knowledge.events where event_id = $1", row["event_id"]
            )
            topics = list(ev["topics"]) if ev else []
            kv = mem_dict(await user_repo.list_memory(conn, user.user_id))
            s = summarize_reactions(kv.get("reaction_summary"), topics, row["kind"], body.reaction, prev)
            await user_repo.upsert_memory_key(
                conn, user.user_id, "reaction_summary", "reaction", reaction_summary_text(s), "reaction", s
            )
            if body.reaction:
                label = "저장" if body.reaction == "saved" else "관심 없음"
                await user_repo.insert_memory(
                    conn, user.user_id, "reaction", f"{label}: {row['title'][:80]}", "reaction"
                )
                await user_repo.trim_category(conn, user.user_id, "reaction", 50, keyless_only=True)
                await record_event(
                    conn,
                    "card_reaction",
                    1 if body.reaction == "saved" else 0,
                    period=to_kst(now).date().isoformat(),
                    subject=user.anon_id,
                    note=body.reaction,
                )
    return ReactionResponse(rec_id=rec_id, reaction=body.reaction)


def _posting(r: object) -> PostingOut:
    return PostingOut(**dict(r))  # type: ignore[call-overload]


@router.get("/postings", response_model=PostingListResponse)
async def postings(
    request: Request, category: PostingCategory | None = None, user: CurrentUser = Depends(get_user)
) -> PostingListResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await ops_repo.open_postings(conn, category, _now())
    return PostingListResponse(items=[_posting(r) for r in rows])


@router.post("/postings/{posting_id:int}/to-tasks", response_model=ToTasksResponse, responses=NOT_FOUND)
async def posting_to_tasks(
    posting_id: Id, request: Request, user: CurrentUser = Depends(get_user)
) -> ToTasksResponse:
    now = _now()
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        p = await ops_repo.get_posting(conn, posting_id)
        if p is None or p["status"] != "open":
            raise ApiError("not_found")
        if p["deadline"] is None or p["deadline"] <= now:
            raise ApiError(
                "validation_error", "마감일이 있는 공고만 할 일에 넣을 수 있어요.", {"deadline": "없음"}
            )
        uid = f"posting:{posting_id}"
        existing = await task_repo.find_by_uid(conn, user.user_id, "posting", uid)
        if existing:
            return ToTasksResponse(already=True, task_id=existing["task_id"])
        row = await task_repo.create(
            conn,
            user.user_id,
            "posting",
            f"[공고] {p['title']}"[:300],
            "other",
            p["deadline"],
            None,
            external_uid=uid,
            url=p["source_url"],
        )
    return ToTasksResponse(already=False, task_id=row["task_id"] if row else None)


@router.get("/links", response_model=LinkListResponse)
async def links(request: Request, user: CurrentUser = Depends(get_user)) -> LinkListResponse:
    async with tx(request.app.state.pool_api, user.user_id) as conn:
        rows = await ops_repo.list_links(conn, alive_only=True)  # 끊긴 링크는 학생 화면에서 숨긴다
    return LinkListResponse(items=[LinkOut(**dict(r)) for r in rows])
