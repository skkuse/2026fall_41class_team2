"""관리자 (README 3.11, 8.2). role = admin만, 아니면 403."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response

from skkey.api.deps import CurrentUser, get_admin
from skkey.api.errors import COMMON_RESPONSES, NOT_FOUND, ApiError
from skkey.api.params import Id
from skkey.contracts.api import (
    AdminNoticeListResponse,
    AdminNoticeOut,
    AdminPostingPatch,
    AdminReportListResponse,
    AdminReportOut,
    AdminReportPatch,
    LatencyRow,
    LinkCreate,
    LinkListResponse,
    LinkOut,
    LinkPatch,
    MetricNoteIn,
    MetricPoint,
    MetricSampleIn,
    MetricSeries,
    MetricsResponse,
    MustKnowPut,
    OkResponse,
    PostingListResponse,
    PostingOut,
)
from skkey.db.pool import tx
from skkey.db.repos import grad as grad_repo
from skkey.db.repos import knowledge as kn
from skkey.db.repos import ops as ops_repo
from skkey.metrics.events import LATENCY_TARGET_MS, METRIC_BY_ID, METRICS, meets, week_period
from skkey.metrics.latency import p95

router = APIRouter(prefix="/admin", responses=COMMON_RESPONSES)


def _now() -> datetime:
    return datetime.now(UTC)


def _admin_tx(request: Request, user: CurrentUser):  # type: ignore[no-untyped-def]
    return tx(request.app.state.pool_api, user.user_id, "admin_service")


# ------------------------------------------------------------------ 신고·확인 작업
@router.get("/reports", response_model=AdminReportListResponse)
async def reports(
    request: Request,
    status: str | None = Query(default=None, pattern="^(open|resolved)$"),
    kind: str | None = Query(default=None, pattern="^(student|auto|task)$"),
    user: CurrentUser = Depends(get_admin),
) -> AdminReportListResponse:
    out = []
    async with _admin_tx(request, user) as conn:
        for r in await grad_repo.admin_reports(conn, status, kind):
            d = dict(r)
            d.pop("user_id", None)
            item = AdminReportOut(**d)
            if r["msg_id"]:
                ans = await grad_repo.get_message(conn, r["msg_id"])
                if ans:
                    item.answer = ans["content"]
                    item.answer_payload = ans["payload"]
                    q = await grad_repo.previous_user_message(conn, str(ans["user_id"]), r["msg_id"])
                    item.question = q["content"] if q else None
            out.append(item)
    return AdminReportListResponse(items=out)


@router.patch("/reports/{report_id:int}", response_model=AdminReportOut, responses=NOT_FOUND)
async def resolve(
    report_id: Id, body: AdminReportPatch, request: Request, user: CurrentUser = Depends(get_admin)
) -> AdminReportOut:
    async with _admin_tx(request, user) as conn:
        if await grad_repo.get_report(conn, report_id) is None:
            raise ApiError("not_found")
        await grad_repo.resolve_report(conn, report_id, body.resolution, body.admin_note, _now())
        r = dict(await grad_repo.get_report(conn, report_id))  # type: ignore[arg-type]
    r.pop("user_id", None)
    return AdminReportOut(**r)


# ------------------------------------------------------------------ 꼭 알아야 할 것
def _notice(r: Any) -> AdminNoticeOut:
    src = r["source"] or ""
    return AdminNoticeOut(
        notice_id=r["notice_id"],
        category=r["category"],
        title=r["title"],
        summary=r["summary"],
        posted_at=r["posted_at"],
        deadline=r["deadline"],
        url=r["url"],
        must_from=r["must_from"],
        must_to=r["must_to"],
        is_academic=src.endswith("/학사") or src == "academic_calendar",
    )


@router.get("/notices", response_model=AdminNoticeListResponse)
async def admin_notices(
    request: Request,
    q: str | None = Query(default=None, max_length=100),
    user: CurrentUser = Depends(get_admin),
) -> AdminNoticeListResponse:
    now = _now()
    async with _admin_tx(request, user) as conn:
        found = [_notice(r) for r in await kn.admin_search_notices(conn, (q or "").strip() or None)]
        allm = [_notice(r) for r in await kn.must_know_all(conn)]
    found.sort(key=lambda n: (not n.is_academic, -n.posted_at.timestamp()))
    cur = [n for n in allm if n.must_from and n.must_to and n.must_from <= now <= n.must_to]
    sch = [n for n in allm if n.must_from and n.must_from > now]
    past = [n for n in allm if n.must_to and n.must_to < now]
    return AdminNoticeListResponse(items=found, current=cur, scheduled=sch, past=past)


@router.put("/must-know/{notice_id:int}", response_model=OkResponse, responses=NOT_FOUND)
async def put_must_know(
    notice_id: Id, body: MustKnowPut, request: Request, user: CurrentUser = Depends(get_admin)
) -> OkResponse:
    if body.must_to <= body.must_from:
        raise ApiError("validation_error", "노출 끝은 시작보다 뒤여야 해요.", {"must_to": "순서"})
    async with _admin_tx(request, user) as conn:
        if not await kn.set_must_know(conn, notice_id, body.must_from, body.must_to):
            raise ApiError("not_found")
    return OkResponse(ok=True)


@router.delete("/must-know/{notice_id:int}", response_model=OkResponse, responses=NOT_FOUND)
async def delete_must_know(
    notice_id: Id, request: Request, user: CurrentUser = Depends(get_admin)
) -> OkResponse:
    async with _admin_tx(request, user) as conn:
        if not await kn.set_must_know(conn, notice_id, None, None):
            raise ApiError("not_found")
    return OkResponse(ok=True)


# ------------------------------------------------------------------ 공고
@router.get("/postings", response_model=PostingListResponse)
async def admin_postings(request: Request, user: CurrentUser = Depends(get_admin)) -> PostingListResponse:
    async with _admin_tx(request, user) as conn:
        rows = await ops_repo.all_postings(conn)
    return PostingListResponse(items=[PostingOut(**dict(r)) for r in rows])


@router.patch("/postings/{posting_id:int}", response_model=PostingOut, responses=NOT_FOUND)
async def patch_posting(
    posting_id: Id, body: AdminPostingPatch, request: Request, user: CurrentUser = Depends(get_admin)
) -> PostingOut:
    fields = body.model_dump(exclude_unset=True)
    if "title" in fields and fields["title"] is None:
        fields.pop("title")
    if "category" in fields and fields["category"] is None:
        fields.pop("category")
    if "status" in fields and fields["status"] is None:
        fields.pop("status")
    async with _admin_tx(request, user) as conn:
        if await ops_repo.get_posting(conn, posting_id) is None:
            raise ApiError("not_found")
        await ops_repo.update_posting(conn, posting_id, fields)
        r = await ops_repo.get_posting(conn, posting_id)
    return PostingOut(**dict(r))  # type: ignore[arg-type]


# ------------------------------------------------------------------ 바로가기
@router.get("/links", response_model=LinkListResponse)
async def admin_links(request: Request, user: CurrentUser = Depends(get_admin)) -> LinkListResponse:
    async with _admin_tx(request, user) as conn:
        rows = await ops_repo.list_links(conn)
    return LinkListResponse(items=[LinkOut(**dict(r)) for r in rows])


@router.post("/links", response_model=LinkOut, status_code=201)
async def create_link(body: LinkCreate, request: Request, user: CurrentUser = Depends(get_admin)) -> LinkOut:
    async with _admin_tx(request, user) as conn:
        r = await ops_repo.create_link(conn, body.name, body.url, body.sort_order)
    return LinkOut(**dict(r))


@router.patch("/links/{link_id:int}", response_model=LinkOut, responses=NOT_FOUND)
async def patch_link(
    link_id: Id, body: LinkPatch, request: Request, user: CurrentUser = Depends(get_admin)
) -> LinkOut:
    fields = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    async with _admin_tx(request, user) as conn:
        r = await ops_repo.update_link(conn, link_id, fields)
    if r is None:
        raise ApiError("not_found")
    return LinkOut(**dict(r))


@router.delete("/links/{link_id:int}", status_code=204, response_class=Response, responses=NOT_FOUND)
async def delete_link(link_id: Id, request: Request, user: CurrentUser = Depends(get_admin)) -> Response:
    async with _admin_tx(request, user) as conn:
        if not await ops_repo.delete_link(conn, link_id):
            raise ApiError("not_found")
    return Response(status_code=204)


# ------------------------------------------------------------------ 지표
def _periods(now: datetime, weeks: int) -> list[str]:
    return sorted({week_period(now - timedelta(weeks=i)) for i in range(weeks)})


@router.get("/metrics", response_model=MetricsResponse)
async def metrics(
    request: Request, weeks: int = Query(default=12, ge=1, le=52), user: CurrentUser = Depends(get_admin)
) -> MetricsResponse:
    now = _now()
    periods = _periods(now, weeks)
    async with _admin_tx(request, user) as conn:
        rows = await ops_repo.metric_rows(conn, [m.id for m in METRICS], periods)
        lat_rows = await conn.fetch(
            "select metric_id, note from private.metric_logs where metric_id like 'latency_%' and created_at >= $1",
            now - timedelta(days=7),
        )
    out = []
    for m in METRICS:
        pts: dict[str, MetricPoint] = {}
        notes: list[str] = []
        for r in rows:
            if r["metric_id"] != m.id:
                continue
            note = r["note"] or ""
            if note.startswith("improve:"):
                notes.append(note[len("improve:") :])
                continue
            sample = evaluator = None
            extra = None
            if note.startswith("sample:"):
                try:
                    d = json.loads(note[len("sample:") :])
                    sample, evaluator, extra = d.get("sample_size"), d.get("evaluator"), d.get("note")
                except json.JSONDecodeError:
                    pass
            elif note.startswith("auto:eval"):
                try:
                    sample = json.loads(note[len("auto:eval ") :]).get("sample")
                    evaluator = "평가 데이터 자동"
                except json.JSONDecodeError:
                    pass
            elif not note.startswith("auto"):
                continue
            prev = pts.get(r["period"])
            if prev is None or note.startswith("sample:") or prev.sample is None:
                pts[r["period"]] = MetricPoint(
                    period=r["period"],
                    value=round(float(r["value"]), 2),
                    sample=sample,
                    evaluator=evaluator,
                    note=extra,
                )
        series = [pts[p] for p in periods if p in pts]
        latest = series[-1].value if series else None
        out.append(
            MetricSeries(
                id=m.id,
                name=m.name,
                target=m.target,
                direction=m.direction,
                unit=m.unit,
                sampled=m.sampled,
                series=series,
                latest=latest,
                below_target=latest is not None and not meets(m, latest),
                improvement_notes=notes[-5:],
            )
        )
    samples: dict[str, list[float]] = {g: [] for g in LATENCY_TARGET_MS}
    for r in lat_rows:
        g = r["metric_id"][len("latency_") :]
        try:
            samples.setdefault(g, []).extend(json.loads(r["note"] or "{}").get("samples") or [])
        except json.JSONDecodeError:
            pass
    latency = [LatencyRow(group=g, p95_ms=p95(v), count=len(v)) for g, v in samples.items()]
    return MetricsResponse(metrics=out, latency=latency)


@router.post("/metrics/samples", response_model=OkResponse, status_code=201)
async def metric_sample(
    body: MetricSampleIn, request: Request, user: CurrentUser = Depends(get_admin)
) -> OkResponse:
    m = METRIC_BY_ID[body.metric_id]
    note = "sample:" + json.dumps(
        {
            "sample_size": body.sample_size,
            "evaluator": body.evaluator,
            "note": body.note,
            "measured_at": _now().date().isoformat(),
        },
        ensure_ascii=False,
    )
    async with _admin_tx(request, user) as conn:
        await ops_repo.upsert_metric(conn, body.metric_id, body.period, body.value, m.target, note)
    return OkResponse(ok=True)


@router.post("/metrics/notes", response_model=OkResponse, status_code=201)
async def metric_note(
    body: MetricNoteIn, request: Request, user: CurrentUser = Depends(get_admin)
) -> OkResponse:
    m = METRIC_BY_ID[body.metric_id]
    async with _admin_tx(request, user) as conn:
        await conn.execute(
            "insert into private.metric_logs (metric_id, value, target, period, note) values ($1, 0, $2, $3, $4)",
            body.metric_id,
            m.target,
            week_period(_now()),
            "improve:" + body.note,
        )
    return OkResponse(ok=True)
