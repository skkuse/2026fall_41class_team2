"""졸업요건 진단 diagnose (README 9.7). 순수 함수: 입출력·LLM 없음, 같은 입력에 같은 결과."""

from __future__ import annotations

from typing import Any

from skkey.contracts.domain import (
    AreaStatus,
    Diagnosis,
    EvaluationStatus,
    GradRule,
    RequiredCourseStatus,
    Transcript,
)


class UnsupportedAdmissionYear(Exception):
    pass


def _r(x: float) -> float:
    return round(float(x), 1)


def split_rules(
    rules: list[GradRule],
) -> tuple[list[GradRule], list[GradRule], list[GradRule], dict[str, Any]]:
    credit = sorted((r for r in rules if r.kind == "credit"), key=lambda r: r.rule_id)
    course = sorted((r for r in rules if r.kind == "course"), key=lambda r: r.rule_id)
    evals = sorted((r for r in rules if r.kind == "evaluation"), key=lambda r: r.rule_id)
    meta: dict[str, Any] = next((r.detail for r in rules if r.kind == "meta"), {})
    return credit, course, evals, meta


def _order(rules: list[GradRule], credit: list[GradRule]) -> list[GradRule]:
    """화면 순서: YAML에 적힌 순서(전공 → 교양 → DS → 자유 → 총)."""
    pos = {r.rule_id: i for i, r in enumerate(rules)}
    return sorted(credit, key=lambda r: (int(r.detail.get("order", pos.get(r.rule_id, 0))), r.rule_id))


def diagnose(transcript: Transcript, rules: list[GradRule]) -> Diagnosis:
    if not rules:
        raise UnsupportedAdmissionYear("졸업 규정이 없는 입학년도")
    credit, course, evals, meta = split_rules(rules)
    year = rules[0].admission_year
    courses = {c["code"]: c for c in meta.get("courses") or []}
    records = sorted(
        transcript.records, key=lambda r: (r.area, r.course_code or "", r.credit, r.semester or "")
    )
    course_level = any(r.course_code for r in records)
    completed = sorted({r.course_code for r in records if r.course_code})

    earned: dict[str, float] = {}
    unverified: dict[str, float] = {}
    for rec in records:
        earned[rec.area] = earned.get(rec.area, 0.0) + rec.credit
        c = courses.get(rec.course_code or "")
        if c is not None and not c.get("area_verified", True):
            unverified[rec.area] = unverified.get(rec.area, 0.0) + rec.credit
    total_earned = sum(r.credit for r in records)

    areas: list[AreaStatus] = []
    for rule in _order(rules, credit):
        d = rule.detail
        group = str(d.get("group", ""))
        if group == "total":
            got = total_earned
        elif d.get("sum_of"):
            got = sum(earned.get(a, 0.0) for a in d["sum_of"])
        elif d.get("pick"):
            got = sum(earned.get(a, 0.0) for a in d["pick"]["areas"])
        else:
            got = earned.get(rule.area, 0.0)
        need = rule.required_credit
        remaining = max(0.0, need - got)
        condition = None
        cond_met = True
        if d.get("pick"):
            pick = d["pick"]
            n_areas = sum(1 for a in pick["areas"] if earned.get(a, 0.0) > 0)
            condition = f"최소 {pick['min_areas']}개 영역"
            cond_met = n_areas >= int(pick["min_areas"])
        areas.append(
            AreaStatus(
                area=rule.area,
                name=str(d.get("name", rule.area)),
                group=group,
                required=_r(need),
                earned=_r(got),
                remaining=_r(remaining),
                rule_id=rule.rule_id,
                needs_check_credit=_r(unverified.get(rule.area, 0.0)),
                condition=condition,
                condition_met=cond_met,
            )
        )

    required: list[RequiredCourseStatus] = []
    for rule in course:
        code = rule.required_courses[0]
        if code in completed:
            rstatus = "done"
        elif course_level:
            rstatus = "missing"
        else:
            rstatus = "unknown"  # 영역 단위로만 입력 → 확인 필요
        required.append(
            RequiredCourseStatus(
                code=code,
                name=str(rule.detail.get("name", code)),
                status=rstatus,
                rule_id=rule.rule_id,
            )
        )

    evaluations: list[EvaluationStatus] = []
    for rule in evals:
        cond = rule.detail.get("condition") or {}
        typ = cond.get("type")
        dept = bool(cond.get("department_check", False))
        detail = str(cond.get("detail") or "")
        status: str
        if typ == "self_report":
            done = bool(transcript.evaluations.get(rule.area) and transcript.evaluations[rule.area].done)
            status = "met" if done else "unmet"
            detail = detail or "학생이 수행 여부를 체크"
        elif typ == "needs_check":
            status = "needs_check"
        elif typ == "any_course":
            listed = list(cond.get("courses") or [])
            taken = [c for c in listed if c in completed]
            if taken:
                status = "met"
            else:
                status = "unmet" if course_level else "needs_check"
            detail = f"{'/'.join(listed)} 중 1과목" + (f" (이수: {', '.join(taken)})" if taken else "")
            if cond.get("exempt_note"):
                detail += f" · {cond['exempt_note']}"
        elif typ == "grade_courses":
            listed = list(cond.get("courses") or [])
            taken = [c for c in listed if c in completed]
            need = int(cond.get("min_count", 1))
            if not course_level:
                status = "needs_check"
            elif len(taken) >= need:
                status = "needs_check"  # 성적을 받지 않으므로 성적 조건은 확인 필요
            else:
                status = "unmet"
            detail = (
                f"지정 과목 {', '.join(listed)} 중 {need}과목 이상 {cond.get('min_grade', 'B')} 이상"
                f" (이수 {len(taken)}과목: {', '.join(taken) or '없음'})"
            )
            if not cond.get("grade_rule_verified", True):
                detail += " · 2024학번 이후 조건은 원문 확인 전"
        elif typ == "one_of":
            subs = [s for s in cond.get("items") or []]
            sub_status = [transcript.evaluations.get(s) and transcript.evaluations[s].done for s in subs]
            status = "met" if any(sub_status) else "unmet"
        else:
            status = "needs_check"
        evaluations.append(
            EvaluationStatus(
                id=rule.area,
                name=str(rule.detail.get("name", rule.area)),
                applies=True,
                status=status,
                department_check=dept,
                rule_id=rule.rule_id,
                detail=detail,
            )
        )

    total_rule = next((a for a in areas if a.group == "total"), None)
    ready = (
        all(a.remaining == 0 and a.condition_met for a in areas)
        and all(r.status == "done" for r in required)
        and not any(e.status == "unmet" for e in evaluations if e.applies)
    )
    rule_ids = sorted(
        {a.rule_id for a in areas} | {r.rule_id for r in required} | {e.rule_id for e in evaluations}
    )
    return Diagnosis(
        admission_year=year,
        areas=areas,
        required_courses=required,
        evaluations=evaluations,
        total_required=total_rule.required if total_rule else 0.0,
        total_earned=_r(total_earned),
        graduation_ready=ready,
        completed_courses=completed,
        course_level=course_level,
        rule_ids=rule_ids,
    )
