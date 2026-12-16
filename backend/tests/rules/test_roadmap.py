"""build_roadmap / verify (README 9.8) — 속성 시험. # 학기별 추천 과목, M-10, M-11"""

from __future__ import annotations

import time

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from skkey.contracts.domain import Offering, Transcript, TranscriptRecord
from skkey.metrics.grad_eval_agent import suitable
from skkey.pipeline.jobs.load_rules import build_rules, curriculum_courses
from skkey.rules import semester as sem
from skkey.rules.diagnose import diagnose
from skkey.rules.roadmap import build_roadmap
from skkey.rules.verify import verify

NEXT = "2027-1"
LIB_AREAS = {2024: ["lib_leadership", "lib_classics", "lib_comm", "lib_creative", "lib_global", "lib_human", "lib_society",
                    "lib_science"],
             2026: ["lib_leadership", "lib_classics", "lib_comm", "lib_creative", "lib_global", "lib_human", "lib_society",
                    "lib_science"],
             2022: ["lib_leadership", "lib_classics", "lib_comm", "lib_creative", "lib_global", "lib_human", "lib_science"]}
CURR = {2024: "sw_2024_2025", 2026: "sw_2026", 2022: "sw_2021_2023"}


@st.composite
def scenario(draw):  # type: ignore[no-untyped-def]
    year = draw(st.sampled_from([2022, 2024, 2026]))
    courses = curriculum_courses(CURR[year])
    taken = draw(st.lists(st.sampled_from(courses), unique_by=lambda c: c["code"], max_size=30))
    recs = [TranscriptRecord(course_code=c["code"], credit=c["credit"], area=c["area"]) for c in taken]
    for a in draw(st.lists(st.sampled_from(LIB_AREAS[year]), max_size=8)):
        recs.append(TranscriptRecord(credit=float(draw(st.integers(1, 6))), area=a))
    target = sem.add(NEXT, draw(st.integers(0, 9)))
    credits = draw(st.integers(12, 21))
    return year, Transcript(records=recs), target, credits


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(scenario())
def test_property_success_means_zero_violations(sc) -> None:  # type: ignore[no-untyped-def]
    """성공한 로드맵은 항상 verify 위반 0건, 학기 학점 ≤ 상한, 선수과목은 앞 학기, 추천 과목은 모두 남은 요건(M-11)."""
    year, tr, target, credits = sc
    rules = build_rules(year)
    d = diagnose(tr, rules)
    r = build_roadmap(d, target, credits, [], rules, NEXT)
    if r.roadmap is None:
        assert r.infeasible_conditions
        if r.earliest_semester:
            assert sem.key(r.earliest_semester) > sem.key(target)
            assert build_roadmap(d, r.earliest_semester, credits, [], rules, NEXT).roadmap is not None
        return
    assert verify(r.roadmap, tr, rules) == []
    assert all(s.total_credit <= credits for s in r.roadmap.semesters)
    ok, n, bad = suitable(r.roadmap, d, rules)
    assert ok == n, bad
    assert sem.key(r.roadmap.target_semester) <= sem.key(target)


def test_deterministic_and_fast() -> None:
    rules = build_rules(2025)
    d = diagnose(Transcript(records=[TranscriptRecord(course_code="SWE2015", credit=3, area="major_core")]), rules)
    t0 = time.perf_counter()
    a = build_roadmap(d, "2030-2", 18, [], rules, NEXT)
    assert time.perf_counter() - t0 < 10
    assert a == build_roadmap(d, "2030-2", 18, [], rules, NEXT)


def test_offerings_first_semester_and_candidates() -> None:
    rules = build_rules(2024)
    d = diagnose(Transcript(records=[TranscriptRecord(course_code="SWE2015", credit=3, area="major_core")]), rules)
    offered = [Offering(semester=NEXT, course_code=c, course_name=c, credit=3, area="major_core")
               for c in ("SWE2001", "SWE3004", "SWE3022")]
    r = build_roadmap(d, "2030-2", 18, offered, rules, NEXT)
    assert r.roadmap is not None
    first = r.roadmap.semesters[0]
    assert first.semester == NEXT
    assert all(c.code is None or c.code in {"SWE2001", "SWE3004", "SWE3022"} for c in first.courses)
    adv = next(s for s in r.roadmap.semesters if any(c.reason == "area_fill" and c.area == "major_adv" for c in s.courses))
    assert 2 <= len(adv.candidates.get("major_adv", [])) <= 3


def test_verify_detects_violations() -> None:
    rules = build_rules(2024)
    tr = Transcript(records=[TranscriptRecord(course_code="SWE2015", credit=3, area="major_core")])
    d = diagnose(tr, rules)
    rm = build_roadmap(d, "2030-2", 18, [], rules, NEXT).roadmap
    assert rm is not None
    bad = rm.model_copy(deep=True)
    bad.semesters[0].courses.append(bad.semesters[0].courses[0].model_copy())
    types = {v.type for v in verify(bad, tr, rules)}
    assert {"duplicate", "credit_cap"} <= types
    bad2 = rm.model_copy(deep=True)
    bad2.semesters[-1].courses = []
    assert any(v.type == "requirement_unmet" for v in verify(bad2, tr, rules))
    bad3 = rm.model_copy(deep=True)
    bad3.semesters[0].courses[0].code = "XYZ9999"
    assert any(v.type == "unknown_course" for v in verify(bad3, tr, rules))


def test_2016_2020_no_curriculum() -> None:
    rules = build_rules(2019)
    r = build_roadmap(diagnose(Transcript(), rules), "2028-1", 18, [], rules, NEXT)
    assert r.roadmap is None and r.infeasible_conditions == ["no_curriculum_data"]
