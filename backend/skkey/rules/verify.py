"""검증기 verify (README 9.8): 학기당 학점 상한, 선수과목, 중복, 교육과정, 개설, 요건 충족. 위반 목록을 돌려준다."""

from __future__ import annotations

from skkey.contracts.domain import GradRule, Roadmap, Transcript, TranscriptRecord, Violation
from skkey.rules import semester as sem
from skkey.rules.diagnose import diagnose, split_rules


def verify(roadmap: Roadmap, transcript: Transcript, rules: list[GradRule]) -> list[Violation]:
    _, _, _, meta = split_rules(rules)
    courses = {c["code"]: c for c in meta.get("courses") or []}
    mx = meta.get("max_credits_per_semester") or {"normal": 18, "honors": 21}
    cap = int(mx.get("honors", 21))
    out: list[Violation] = []
    cps = roadmap.credits_per_semester
    if cps > cap:
        out.append(Violation(type="credit_cap", detail=f"학기당 학점 {cps}은 최대 {cap}학점을 넘어요"))
    completed = {r.course_code for r in transcript.records if r.course_code}
    seen: set[str] = set()
    placed_before: set[str] = set(completed)
    sems = sorted(roadmap.semesters, key=lambda s: sem.key(s.semester))
    if [s.semester for s in sems] != [s.semester for s in roadmap.semesters]:
        out.append(Violation(type="prerequisite", detail="학기 순서가 맞지 않아요"))
    for s in sems:
        total = sum(c.credit for c in s.courses)
        if total > cps or total > cap:
            out.append(
                Violation(
                    type="credit_cap",
                    semester=s.semester,
                    detail=f"{s.semester} {total:g}학점이 상한 {min(cps, cap)}학점을 넘어요",
                )
            )
        for c in s.courses:
            if c.code is None:
                continue
            if c.code in seen or c.code in completed:
                out.append(
                    Violation(
                        type="duplicate", semester=s.semester, course=c.code, detail=f"{c.code}가 중복돼요"
                    )
                )
            seen.add(c.code)
            info = courses.get(c.code)
            if info is None:
                out.append(
                    Violation(
                        type="unknown_course",
                        semester=s.semester,
                        course=c.code,
                        detail=f"{c.code}는 교육과정에 없는 과목이에요",
                    )
                )
                continue
            for p in info.get("prereq") or []:
                if p not in placed_before:
                    out.append(
                        Violation(
                            type="prerequisite",
                            semester=s.semester,
                            course=c.code,
                            detail=f"{c.code}의 선수과목 {p}가 앞 학기에 없어요",
                        )
                    )
            if c.offered is False:
                out.append(
                    Violation(
                        type="not_offered",
                        semester=s.semester,
                        course=c.code,
                        detail=f"{c.code}는 {s.semester}에 개설되지 않아요",
                    )
                )
        placed_before |= {c.code for c in s.courses if c.code}
    # 로드맵 끝에 모든 영역 남은 학점 0 ∧ 필수 과목 모두 이수
    before = diagnose(transcript, rules)
    extra = [
        TranscriptRecord(
            course_code=c.code, course_name=c.name, credit=c.credit, semester=s.semester, area=c.area
        )
        for s in sems
        for c in s.courses
    ]
    after = diagnose(
        Transcript(records=list(transcript.records) + extra, evaluations=transcript.evaluations), rules
    )
    for a in after.areas:
        if a.remaining > 0:
            out.append(Violation(type="requirement_unmet", detail=f"{a.name} {a.remaining:g}학점이 남아요"))
        elif not a.condition_met:
            out.append(Violation(type="requirement_unmet", detail=f"{a.name} {a.condition} 조건이 남아요"))
    placed = {c.code for s in sems for c in s.courses if c.code}
    for r in before.required_courses:
        if r.status == "missing" and r.code not in placed:
            out.append(
                Violation(
                    type="requirement_unmet", course=r.code, detail=f"필수 과목 {r.code}가 로드맵에 없어요"
                )
            )
    return out
