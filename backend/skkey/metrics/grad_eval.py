"""졸업요건 평가 사례로 M-07~M-11 계산 (README 14.2, 14.3). DB 없이 YAML 규칙으로 돈다."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from skkey.contracts.domain import Diagnosis, EvalInput, Transcript, TranscriptRecord

CASES = Path(__file__).resolve().parents[3] / "evaluation" / "grad_cases"


def load_cases() -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(CASES.glob("c*.json"))]


def transcript_of(case: dict[str, Any]) -> Transcript:
    return Transcript(
        records=[
            TranscriptRecord(
                course_code=r.get("course_code"),
                credit=float(r["credit"]),
                area=r["area"],
                semester=r.get("semester"),
            )
            for r in case["records"]
        ],
        evaluations={k: EvalInput(**v) for k, v in (case.get("evaluations") or {}).items()},
    )


def compare(d: Diagnosis, exp: dict[str, Any]) -> list[str]:
    errs: list[str] = []
    rem = {a.area: a.remaining for a in d.areas}
    for area, want in exp["areas"].items():
        if rem.get(area) != float(want):
            errs.append(f"area {area}: {rem.get(area)} != {want}")
    nc = {a.area: a.needs_check_credit for a in d.areas}
    for area, want in (exp.get("needs_check_credit") or {}).items():
        if nc.get(area) != float(want):
            errs.append(f"needs_check_credit {area}: {nc.get(area)} != {want}")
    cond = {a.area: a.condition_met for a in d.areas}
    for area, want in (exp.get("conditions") or {}).items():
        if cond.get(area) != want:
            errs.append(f"condition {area}: {cond.get(area)} != {want}")
    req = {r.code: r.status for r in d.required_courses}
    if req != exp["required"]:
        errs.append(f"required {req} != {exp['required']}")
    ev = {e.id: e.status for e in d.evaluations}
    if ev != exp["evaluations"]:
        errs.append(f"evaluations {ev} != {exp['evaluations']}")
    if d.graduation_ready != exp["ready"]:
        errs.append(f"ready {d.graduation_ready} != {exp['ready']}")
    if d.total_earned != float(exp["total_earned"]):
        errs.append(f"total_earned {d.total_earned} != {exp['total_earned']}")
    return errs


def evaluate_all() -> dict[str, dict[str, Any]]:
    from skkey.pipeline.jobs.load_rules import build_rules
    from skkey.rules.diagnose import diagnose

    cases = load_cases()
    ok, fails, consistent = 0, [], 0
    for c in cases:
        rules = build_rules(c["admission_year"])
        d = diagnose(transcript_of(c), rules)
        errs = compare(d, c["expected"])
        if errs:
            fails.append({"id": c["id"], "errors": errs[:4]})
        else:
            ok += 1
        runs = {diagnose(transcript_of(c), rules).model_dump_json() for _ in range(10)}
        consistent += len(runs) == 1
    out: dict[str, dict[str, Any]] = {
        "M-07": {"value": round(100 * ok / len(cases), 2), "sample": len(cases), "failures": fails},
        "M-09": {"value": round(100 * consistent / len(cases), 2), "sample": len(cases), "failures": []},
    }
    return out
