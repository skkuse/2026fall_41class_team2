"""졸업요건: 규정 메타, 이수 내역 검사, 채팅 스트림 조립, 로드맵 후보 교체 (README 3.6, 3.7, 8.3)."""

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from skkey.api.errors import ApiError
from skkey.api.services.memory import build_context, mem_dict, save_proposals
from skkey.api.services.tasks import today_start
from skkey.contracts.agent import AgentEvent, BudgetHandle, ChatTurn
from skkey.contracts.api import (
    GradAreaMeta,
    GradCourseMeta,
    GradEvaluationMeta,
    GradSource,
    GraduationMetaResponse,
    TranscriptPut,
)
from skkey.contracts.domain import (
    CurriculumCourse,
    EvalInput,
    GradRule,
    Roadmap,
    RoadmapCourse,
    Transcript,
    TranscriptRecord,
)
from skkey.db.pool import tx
from skkey.db.repos import grad as grad_repo
from skkey.db.repos import knowledge as kn
from skkey.db.repos import users as user_repo
from skkey.metrics.events import record_event
from skkey.rules.semester import to_kst

log = logging.getLogger("skkey.grad")
CODE_RE = re.compile(r"^([A-Z]{3}\d{4}|TBD-[A-Z0-9]{2,8})$")
SOURCE_NAMES = {
    "guide2026": "2026 학사제도 안내",
    "dept_require": "학과 졸업요건",
    "dept_terms": "졸업평가 지침",
    "dept_roadmap": "학과 로드맵",
}


def rules_from_rows(rows: list[Any]) -> list[GradRule]:
    return [
        GradRule(
            rule_id=r["rule_id"],
            admission_year=r["admission_year"],
            area=r["area"],
            kind=r["kind"],
            required_credit=float(r["required_credit"]),
            required_courses=list(r["required_courses"]),
            article=r["article"],
            source_url=r["source_url"],
            detail=dict(r["detail"] or {}),
        )
        for r in rows
    ]


def meta_row(rules: list[GradRule]) -> dict[str, Any]:
    for r in rules:
        if r.kind == "meta":
            return r.detail
    return {}


def curriculum(rules: list[GradRule]) -> list[CurriculumCourse]:
    return [CurriculumCourse(**c) for c in meta_row(rules).get("courses") or []]


def input_areas(rules: list[GradRule]) -> list[GradRule]:
    return [r for r in rules if r.kind == "credit" and r.detail.get("input", True)]


def build_meta(rules: list[GradRule], year: int | None) -> GraduationMetaResponse:
    if not rules or year is None:
        return GraduationMetaResponse(supported=False, admission_year=year)
    m = meta_row(rules)
    areas = [
        GradAreaMeta(
            id=r.area,
            name=str(r.detail.get("name", r.area)),
            group=str(r.detail.get("group", "")),
            required_credit=r.required_credit,
            input=bool(r.detail.get("input", True)),
            rule_id=r.rule_id,
            sum_of=list(r.detail.get("sum_of") or (r.detail.get("pick") or {}).get("areas") or []),
        )
        for r in sorted((x for x in rules if x.kind == "credit"), key=lambda x: int(x.detail.get("order", 0)))
    ]
    evals = []
    for r in rules:
        if r.kind != "evaluation":
            continue
        cond = r.detail.get("condition") or {}
        evals.append(
            GradEvaluationMeta(
                id=r.area,
                name=str(r.detail.get("name", r.area)),
                type=str(cond.get("type", "")),
                self_report=cond.get("type") == "self_report",
                detail=cond.get("detail"),
            )
        )
    courses = [
        GradCourseMeta(
            code=c.code,
            name=c.name,
            credit=c.credit,
            area=c.area,
            area_verified=c.area_verified,
            rec=(
                f"{c.rec_year}-{c.rec_term}"
                if c.rec_year and c.rec_term
                else (f"{c.rec_year}학년" if c.rec_year else None)
            ),
        )
        for c in curriculum(rules)
    ]
    srcs = [GradSource(name=SOURCE_NAMES.get(k, k), url=v) for k, v in (m.get("sources") or {}).items()]
    mx = m.get("max_credits_per_semester") or {}
    return GraduationMetaResponse(
        supported=True,
        admission_year=year,
        roadmap_supported=bool(courses),
        areas=areas,
        evaluations=evals,
        courses=courses,
        max_credits_per_semester=int(mx.get("normal", 18)),
        max_credits_honors=int(mx.get("honors", 21)),
        sources=srcs,
    )


async def load_rules(conn: Any, year: int | None) -> list[GradRule]:
    if year is None:
        return []
    return rules_from_rows(await kn.grad_rules(conn, year))


def check_transcript(body: TranscriptPut, rules: list[GradRule]) -> list[dict[str, Any]]:
    areas = {r.area for r in input_areas(rules)}
    evals = {
        r.area
        for r in rules
        if r.kind == "evaluation" and (r.detail.get("condition") or {}).get("type") == "self_report"
    }
    cur = {c.code: c for c in curriculum(rules)}
    seen: set[str] = set()
    out = []
    errors: dict[str, Any] = {}
    for i, r in enumerate(body.records):
        if r.area not in areas:
            errors[f"records.{i}.area"] = "이 학번의 영역 목록에 없는 영역"
        code = (r.course_code or "").strip().upper() or None
        if code:
            if not CODE_RE.match(code):
                errors[f"records.{i}.course_code"] = "과목 코드 형식(예: SWE2001)이 아님"
            if code in seen:
                errors[f"records.{i}.course_code"] = "같은 과목 코드 중복"
            seen.add(code)
        name = r.course_name or (cur[code].name if code and code in cur else None)
        out.append(
            {
                "course_code": code,
                "course_name": name,
                "credit": r.credit,
                "semester": r.semester,
                "area": r.area,
            }
        )
    for k in body.evaluations:
        if k not in evals:
            errors[f"evaluations.{k}"] = "체크할 수 없는 평가 항목"
    if errors:
        raise ApiError("validation_error", "이수 내역을 확인해 주세요.", errors)
    return out


def transcript_from(rows: list[Any], kv: dict[str, Any]) -> Transcript:
    evals = {
        k.split(":", 1)[1]: EvalInput(done=bool((v or {}).get("done")))
        for k, v in kv.items()
        if k.startswith("evaluation:")
    }
    return Transcript(
        records=[
            TranscriptRecord(
                course_code=r["course_code"],
                course_name=r["course_name"],
                credit=float(r["credit"]),
                semester=r["semester"],
                area=r["area"],
            )
            for r in rows
        ],
        evaluations=evals,
    )


def roadmap_from_rows(rows: list[Any]) -> Roadmap | None:
    if not rows:
        return None
    first = rows[0]
    sems = []
    for r in rows:
        d = r["detail"] or {}
        if d.get("semester"):
            sems.append(d["semester"])
    cps = int((first["detail"] or {}).get("credits_per_semester") or 18)
    return Roadmap.model_validate(
        {
            "plan_id": str(first["plan_id"]),
            "target_semester": first["target_semester"],
            "credits_per_semester": cps,
            "semesters": sems,
            "articles": list(first["articles"]),
        }
    )


# ------------------------------------------------------------------ 채팅 스트림
def _sse(event: str, data: Any) -> dict[str, Any]:
    import json

    return {"event": event, "data": json.dumps(data, ensure_ascii=False, default=str)}


async def chat_stream(
    st: Any, user: Any, message: str, budget: BudgetHandle, user_msg_id: int
) -> AsyncIterator[dict[str, Any]]:
    """Agent가 낸 이벤트를 그대로 전달하면서 모으고, 끝나면 저장한 뒤 done을 보낸다."""
    t0 = time.monotonic()
    first_sent = False
    now = datetime.now(UTC)
    async with tx(st.pool_api, user.user_id) as conn:
        mem_rows = await user_repo.list_memory(conn, user.user_id)
        kv = mem_dict(mem_rows)
        transcript = transcript_from(await grad_repo.list_transcript(conn, user.user_id), kv)
        hist_rows = await grad_repo.history(conn, user.user_id, 13)
    history = [
        ChatTurn(role=r["role"], content=r["content"]) for r in hist_rows if r["msg_id"] != user_msg_id
    ][-12:]
    ctx = build_context(mem_rows, user.anon_id, now, budget)

    collected: dict[str, Any] = {}
    text = ""
    text_source = "code_text"
    proposals: list[Any] = []
    errored = False
    agen = st.agent.graduation_chat(ctx, transcript, history, message)
    try:
        async with asyncio.timeout(st.settings.chat_timeout_seconds):
            async for ev in agen:
                ev: AgentEvent  # type: ignore[no-redef]
                if ev.event == "final":
                    text, text_source = ev.data.text, ev.data.text_source
                    continue
                if ev.event in ("result", "citation", "needs_check", "question"):
                    collected[ev.event] = ev.data.model_dump(mode="json")
                if ev.event == "memory":
                    proposals += ev.data.proposals
                if ev.event == "error":
                    errored = True
                yield _sse(ev.event, ev.data.model_dump(mode="json"))
                if not first_sent:
                    first_sent = True
                    st.latency.add("chat_first", (time.monotonic() - t0) * 1000)
                if errored:
                    return
    except TimeoutError:
        yield _sse(
            "error", {"code": "timeout", "message": "응답이 늦어지고 있어요. 잠시 후 다시 시도해 주세요."}
        )
        return
    finally:
        await agen.aclose()

    # 저장: 답, 기억, 로드맵, 정정, 자동 신고 — 끝난 뒤 done
    payload = {k: collected[k] for k in ("result", "citation", "needs_check", "question") if k in collected}
    payload["text_source"] = text_source
    async with tx(st.pool_api, user.user_id) as conn:
        msg_id = await grad_repo.add_message(conn, user.user_id, "assistant", text or "", payload)
        await save_proposals(conn, user.user_id, proposals, "chat", kv.get("student_no"), now)
        result = collected.get("result") or {}
        rm = result.get("roadmap")
        day = to_kst(now).date().isoformat()
        if rm:
            await grad_repo.save_roadmap(conn, user.user_id, rm)
            await record_event(conn, "roadmap_generated", 0, period=day, subject=user.anon_id, target=0)
        claim = result.get("claim")
        if claim and claim.get("verdict") == "match":
            await grad_repo.set_record_area(conn, user.user_id, claim["course_code"], claim["claimed_area"])
        if claim and claim.get("rule_conflict"):
            await grad_repo.create_report(
                conn,
                user.user_id,
                "auto",
                f"정정 대조 결과 규칙 데이터가 원문과 다를 수 있음: {claim['course_code']} → {claim['claimed_area']}",
                msg_id=msg_id,
                ref_url=(claim.get("citations") or [{}])[0].get("source_url"),
            )
        used = await grad_repo.count_user_messages_since(conn, user.user_id, today_start(now))
    st.latency.add("chat_total", (time.monotonic() - t0) * 1000)
    remaining = max(0, st.settings.chat_daily_limit - used)
    yield _sse("done", {"msg_id": msg_id, "chat_remaining_today": remaining, "text_source": text_source})


# ------------------------------------------------------------------ 로드맵 후보 교체
def apply_changes(
    rm: Roadmap, changes: list[Any], rules: list[GradRule], offered_next: set[str] | None, next_sem: str
) -> Roadmap:
    cur = {c.code: c for c in curriculum(rules)}
    area_rule = {r.area: r.rule_id for r in rules if r.kind == "credit"}
    data = rm.model_copy(deep=True)
    for ch in changes:
        sem = next((s for s in data.semesters if s.semester == ch.semester), None)
        if sem is None:
            raise ApiError("validation_error", "로드맵에 없는 학기예요.", {"semester": ch.semester})
        idx = next((i for i, c in enumerate(sem.courses) if c.code == ch.replace), None)
        if idx is None:
            raise ApiError("validation_error", "그 학기에 없는 과목이에요.", {"replace": ch.replace})
        new = cur.get(ch.with_)
        old = sem.courses[idx]
        if new is None:
            sem.courses[idx] = RoadmapCourse(
                code=ch.with_,
                name=ch.with_,
                credit=old.credit,
                area=old.area,
                rule_id=old.rule_id,
                reason=old.reason,
                offered=None,
            )
        else:
            offered = (ch.with_ in offered_next) if (offered_next and sem.semester == next_sem) else None
            sem.courses[idx] = RoadmapCourse(
                code=new.code,
                name=new.name,
                credit=new.credit,
                area=new.area,
                rule_id=area_rule.get(new.area, old.rule_id),
                reason=old.reason,
                offered=offered,
            )
        cands = sem.candidates.get(old.area, [])
        sem.candidates[old.area] = [c for c in cands if c != ch.with_] + ([old.code] if old.code else [])
        sem.total_credit = round(sum(c.credit for c in sem.courses), 1)
    data.plan_id = str(uuid.uuid4())
    return data
