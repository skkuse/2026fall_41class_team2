"""로드맵 빌더 build_roadmap (README 9.8). 결정적 탐욕 배치. 입출력·LLM 없음."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from skkey.contracts.domain import (
    CurriculumCourse,
    Diagnosis,
    GradRule,
    Offering,
    Roadmap,
    RoadmapCourse,
    RoadmapResult,
    RoadmapSemester,
)
from skkey.rules import semester as sem
from skkey.rules.diagnose import split_rules

CATEGORY_RANK = {
    "basic_required": 0,
    "ds": 1,
    "core": 2,
    "lab": 3,
    "adv": 4,
    "grad_common": 5,
    "industry": 6,
    "startup": 7,
}
SLOT_CHUNK = 3
MAX_EXTRA = 8


@dataclass
class Item:
    code: str | None
    slot: str | None
    name: str
    credit: float
    area: str
    rule_id: str
    reason: str
    rec_year: float
    rec_term: int | None
    rank: int
    prereq: list[str] = field(default_factory=list)

    def key(self) -> tuple[float, int, int, str]:
        return (self.rec_year, self.rec_term or 3, self.rank, self.code or f"~{self.slot}")


def _course_sort(c: CurriculumCourse, offered: set[str]) -> tuple[int, int, int, str]:
    return (0 if c.code in offered else 1, c.rec_year or 9, 1 if c.code.startswith("TBD-") else 0, c.code)


def _item(c: CurriculumCourse, reason: str, rule_id: str) -> Item:
    return Item(
        code=c.code,
        slot=None,
        name=c.name,
        credit=c.credit,
        area=c.area,
        rule_id=rule_id,
        reason=reason,
        rec_year=float(c.rec_year or 9),
        rec_term=c.rec_term,
        rank=CATEGORY_RANK.get(c.category, 8),
        prereq=list(c.prereq),
    )


def _slots(label: str, area: str, rule_id: str, credits: float, rec_year: float) -> list[Item]:
    out: list[Item] = []
    left = credits
    i = 0
    while left > 0:
        c = min(SLOT_CHUNK, left)
        out.append(
            Item(
                code=None,
                slot=label,
                name=label,
                credit=float(c),
                area=area,
                rule_id=rule_id,
                reason="area_fill",
                rec_year=rec_year + i * 0.01,
                rec_term=None,
                rank=9,
            )
        )
        left = round(left - c, 1)
        i += 1
    return out


def build_queue(
    d: Diagnosis, rules: list[GradRule], courses: list[CurriculumCourse], offered: set[str]
) -> list[Item]:
    credit_rules, course_rules, eval_rules, _ = split_rules(rules)
    by_code = {c.code: c for c in courses}
    area_rule = {r.area: r for r in credit_rules}
    done = set(d.completed_courses)
    queue: list[Item] = []
    queued: set[str] = set()

    def add(c: CurriculumCourse, reason: str) -> None:
        if c.code in done or c.code in queued:
            return
        queued.add(c.code)
        queue.append(
            _item(
                c, reason, area_rule[c.area].rule_id if c.area in area_rule else f"y{d.admission_year}.meta"
            )
        )

    # 1. 미이수 필수 과목(+ 선수과목)
    for r in d.required_courses:
        if r.status == "missing" and r.code in by_code:
            c = by_code[r.code]
            for p in c.prereq:
                if p in by_code:
                    add(by_code[p], "prereq")
            add(c, "required")
    # 2. 평가 항목에 필요한 과목
    for e in d.evaluations:
        rule = next((x for x in eval_rules if x.area == e.id), None)
        cond = (rule.detail.get("condition") if rule else None) or {}
        listed = [x for x in cond.get("courses") or [] if x in by_code]
        if e.status != "unmet" or not listed:
            continue
        if cond.get("type") == "any_course":
            add(by_code[listed[0]], "evaluation")
        elif cond.get("type") == "grade_courses":
            have = sum(1 for x in listed if x in done or x in queued)
            for x in sorted(listed, key=lambda code: _course_sort(by_code[code], offered)):
                if have >= int(cond.get("min_count", 1)):
                    break
                if x not in done and x not in queued:
                    add(by_code[x], "evaluation")
                    have += 1
    # 3. 남은 학점이 있는 영역(과목 목록이 있는 영역)
    status = {a.area: a for a in d.areas}

    def queued_credit(area: str) -> float:
        return sum(i.credit for i in queue if i.area == area)

    for a in d.areas:
        if a.remaining <= 0 or a.group not in ("major", "ds"):
            continue
        pool = sorted(
            (
                c
                for c in courses
                if c.area == a.area and c.area_verified and c.code not in done and c.code not in queued
            ),
            key=lambda c: _course_sort(c, offered),
        )
        for c in pool:
            if queued_credit(a.area) >= a.remaining:
                break
            add(c, "area_fill")
    # 전공 총이수: 세부 영역을 채우고도 모자라면 전공심화 과목을 더한다
    mt = next((a for a in d.areas if a.group == "major_total"), None)
    if mt is not None and mt.remaining > 0:
        members = list(area_rule[mt.area].detail.get("sum_of") or [])
        extra_area = "major_adv" if "major_adv" in members else members[-1]
        pool = sorted(
            (
                c
                for c in courses
                if c.area == extra_area and c.area_verified and c.code not in done and c.code not in queued
            ),
            key=lambda c: _course_sort(c, offered),
        )
        for c in pool:
            if sum(i.credit for i in queue if i.area in members) >= mt.remaining:
                break
            add(c, "area_fill")
    # 4. 교양 세부 영역·자유선택은 학점 슬롯 (1~2학년에 먼저)
    lib_slot_credit = 0.0
    for a in d.areas:
        if a.group == "liberal" and a.remaining > 0:
            items = _slots(f"교양-{a.name}", a.area, a.rule_id, a.remaining, 1.5)
            queue += items
            lib_slot_credit += a.remaining
        if a.group == "liberal_pick":
            members = list(area_rule[a.area].detail["pick"]["areas"])
            # 학점이 적은 하위 영역부터 채워 최소 영역 수 조건도 맞춘다
            need = a.remaining
            if need <= 0 and not a.condition_met:
                need = SLOT_CHUNK
            order = sorted(members, key=lambda m: (status[m].earned if m in status else 0, m))
            i = 0
            while need > 0:
                m = order[i % len(order)]
                chunk = min(SLOT_CHUNK, need)
                queue += _slots(
                    f"교양-균형({status[m].name if m in status else m})", m, a.rule_id, chunk, 1.5
                )
                lib_slot_credit += chunk
                need = round(need - chunk, 1)
                i += 1
    lt = next((a for a in d.areas if a.group == "liberal_total"), None)
    if lt is not None and lt.remaining > lib_slot_credit:
        queue += _slots("교양-자유", "free", lt.rule_id, lt.remaining - lib_slot_credit, 1.6)
    total = next((a for a in d.areas if a.group == "total"), None)
    if total is not None:
        planned = sum(i.credit for i in queue)
        if total.remaining > planned:
            free_rule = area_rule.get("free", total)
            queue += _slots("자유선택", "free", free_rule.rule_id, total.remaining - planned, 3.0)
    queue.sort(key=Item.key)
    return queue


def place(
    queue: list[Item],
    semesters: list[str],
    credits: int,
    admission_year: int,
    next_semester: str,
    offered: set[str],
    completed: set[str],
) -> tuple[list[list[Item]], list[Item]]:
    plan: list[list[Item]] = [[] for _ in semesters]
    left = list(queue)
    placed_before: set[str] = set(completed)
    for si, s in enumerate(semesters):
        _, term = sem.split(s)
        grade = sem.grade_of(s, admission_year)
        load = 0.0
        this: list[Item] = []
        for pass_no in (0, 1, 2):
            for it in list(left):
                if load + it.credit > credits:
                    continue
                if it.code is not None:
                    if any(p not in placed_before for p in it.prereq):
                        continue
                    if s == next_semester and offered and it.code not in offered:
                        continue
                    if pass_no == 0 and (it.rec_term not in (None, term) or it.rec_year > grade):
                        continue
                    if pass_no == 1 and it.rec_term not in (None, term):
                        continue
                elif pass_no == 0 and it.rec_year > max(grade, 2):
                    continue
                this.append(it)
                left.remove(it)
                load += it.credit
        plan[si] = this
        placed_before |= {i.code for i in this if i.code}
    return plan, left


def _candidates(
    plan: list[list[Item]],
    semesters: list[str],
    courses: list[CurriculumCourse],
    completed: set[str],
    next_semester: str,
    offered: set[str],
    credits: int,
) -> list[dict[str, list[str]]]:
    used = completed | {i.code for sem_items in plan for i in sem_items if i.code}
    out: list[dict[str, list[str]]] = []
    for s, items in zip(semesters, plan, strict=True):
        cands: dict[str, list[str]] = {}
        for it in items:
            if it.reason != "area_fill" or it.code is None:
                continue
            load = sum(x.credit for x in items)
            pool = sorted(
                (
                    c
                    for c in courses
                    if c.area == it.area
                    and c.area_verified
                    and c.code not in used
                    and not (s == next_semester and offered and c.code not in offered)
                    and load - it.credit + c.credit <= credits
                ),  # 바꿔도 학기 학점 상한을 넘지 않는 후보만
                key=lambda c: (c.credit != it.credit, *_course_sort(c, offered)),
            )
            lst = cands.setdefault(it.area, [])
            for c in pool:
                if len(lst) >= 3:
                    break
                if c.code not in lst:
                    lst.append(c.code)
        out.append({k: v for k, v in cands.items() if v})
    return out


def build_roadmap(
    d: Diagnosis,
    target: str,
    credits: int,
    offerings: list[Offering],
    rules: list[GradRule],
    next_semester: str,
) -> RoadmapResult:
    _, _, _, meta = split_rules(rules)
    courses = [CurriculumCourse(**c) for c in meta.get("courses") or []]
    if not courses:
        return RoadmapResult(infeasible_conditions=["no_curriculum_data"])
    if not sem.is_semester(target) or not sem.is_semester(next_semester) or credits <= 0:
        return RoadmapResult(infeasible_conditions=["invalid_input"])
    offered = {o.course_code for o in offerings if o.semester == next_semester}
    completed = set(d.completed_courses)
    queue = build_queue(d, rules, courses, offered)
    articles = sorted(
        {r.article for r in rules if r.rule_id in {i.rule_id for i in queue}}
        | {r.article for r in rules if r.kind == "meta"}
    )

    def attempt(t: str) -> tuple[Roadmap | None, list[Item]]:
        sems = sem.semesters_between(next_semester, t)
        if not sems:
            return None, queue
        plan, left = place(queue, sems, credits, d.admission_year, next_semester, offered, completed)
        if left:
            return None, left
        cands = _candidates(plan, sems, courses, completed, next_semester, offered, credits)
        out_sems = []
        for s, items, cd in zip(sems, plan, cands, strict=True):
            if not items:
                continue
            out_sems.append(
                RoadmapSemester(
                    semester=s,
                    courses=[
                        RoadmapCourse(
                            code=i.code,
                            slot=i.slot,
                            name=i.name,
                            credit=i.credit,
                            area=i.area,
                            rule_id=i.rule_id,
                            reason=i.reason,
                            offered=(i.code in offered)
                            if (i.code and s == next_semester and offered)
                            else None,
                        )
                        for i in items
                    ],
                    candidates=cd,
                    total_credit=round(sum(i.credit for i in items), 1),
                )
            )
        last = out_sems[-1].semester if out_sems else t
        return Roadmap(
            plan_id=str(
                uuid.uuid5(uuid.NAMESPACE_URL, f"{d.model_dump_json()}|{t}|{credits}|{sorted(offered)}")
            ),
            target_semester=last,
            credits_per_semester=credits,
            semesters=out_sems,
            articles=articles,
        ), []

    if not queue:
        return RoadmapResult(
            roadmap=Roadmap(
                plan_id=str(uuid.uuid4()),
                target_semester=max(target, next_semester, key=sem.key),
                credits_per_semester=credits,
                semesters=[],
                articles=articles,
            )
        )
    rm, left = attempt(target)
    if rm is not None:
        return RoadmapResult(roadmap=rm)
    start = target if sem.key(target) >= sem.key(next_semester) else sem.add(next_semester, -1)
    earliest = None
    for extra in range(1, MAX_EXTRA + 1 + max(0, sem.key(next_semester) - sem.key(target))):
        t = sem.add(start, extra)
        if attempt(t)[0] is not None:
            earliest = t
            break
    by_area: dict[str, float] = {}
    for it in left:
        by_area[it.area] = by_area.get(it.area, 0) + it.credit
    names = {r.area: str(r.detail.get("name", r.area)) for r in rules if r.kind == "credit"}
    conds = [
        f"{names.get(a, a)} {v:g}학점을 목표 학기 안에 배치하지 못했어요" for a, v in sorted(by_area.items())
    ]
    if sem.key(target) < sem.key(next_semester):
        conds.insert(0, f"목표 학기 {sem.to_korean(target)}는 이미 지났거나 이번 학기예요")
    return RoadmapResult(infeasible_conditions=conds, earliest_semester=earliest)
