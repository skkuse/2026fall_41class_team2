"""diagnose (README 9.7) — 평가 사례 20개. # 졸업요건 진단, M-07, M-09"""

from __future__ import annotations

import time

import pytest

from skkey.contracts.domain import EvalInput, Transcript, TranscriptRecord
from skkey.metrics.grad_eval import compare, load_cases, transcript_of
from skkey.pipeline.jobs.load_rules import build_rules
from skkey.rules.diagnose import UnsupportedAdmissionYear, diagnose

CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case_matches_answer(case: dict) -> None:  # type: ignore[type-arg]
    d = diagnose(transcript_of(case), build_rules(case["admission_year"]))
    assert compare(d, case["expected"]) == []


def test_m07_and_m09() -> None:
    ok = sum(not compare(diagnose(transcript_of(c), build_rules(c["admission_year"])), c["expected"]) for c in CASES)
    assert ok / len(CASES) >= 0.95
    for c in CASES:
        rules = build_rules(c["admission_year"])
        assert len({diagnose(transcript_of(c), rules).model_dump_json() for _ in range(10)}) == 1


def test_order_independent_and_fast() -> None:
    c = next(x for x in CASES if x["id"] == "c03")
    rules = build_rules(2024)
    tr = transcript_of(c)
    rev = Transcript(records=list(reversed(tr.records)), evaluations=tr.evaluations)
    t0 = time.perf_counter()
    a = diagnose(tr, rules)
    assert time.perf_counter() - t0 < 1.0  # 규칙 엔진 계산 1초 안
    assert a == diagnose(rev, list(reversed(rules)))


def test_unsupported_year() -> None:
    with pytest.raises(UnsupportedAdmissionYear):
        diagnose(Transcript(), [])


def test_self_report_department_check() -> None:
    rules = build_rules(2025)
    d = diagnose(Transcript(records=[TranscriptRecord(credit=3, area="free")],
                            evaluations={"internship": EvalInput(done=True)}), rules)
    ev = {e.id: e for e in d.evaluations}
    assert ev["internship"].status == "met" and ev["internship"].department_check
    assert ev["three_virtues"].status == "unmet" and not ev["three_virtues"].department_check
    assert ev["gpa"].status == "needs_check"
