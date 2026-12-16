"""code_text: 코드 결과를 템플릿으로 쓴 설명 글 (README 9.5-8). LLM이 없거나 숫자 검사에 걸리면 이 글을 보낸다."""

from __future__ import annotations

from typing import Any

from skkey.contracts.domain import ClaimCheck, Diagnosis, Roadmap
from skkey.rules.semester import to_korean


def _n(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(x)


def diagnosis_text(d: Diagnosis) -> str:
    parts: list[str] = []
    detail = [
        a for a in d.areas if a.remaining > 0 and a.group not in ("major_total", "liberal_total", "total")
    ]
    total = next((a for a in d.areas if a.group == "total"), None)
    if d.graduation_ready:
        parts.append(
            f"{d.admission_year}학번 기준으로 영역별 졸업 학점과 필수 과목, 학과 졸업평가 항목을 모두 채웠습니다."
        )
    elif detail:
        listed = ", ".join(f"{a.name} {_n(a.remaining)}학점" for a in detail[:8])
        more = f" 외 {len(detail) - 8}개 영역" if len(detail) > 8 else ""
        parts.append(f"{d.admission_year}학번 기준으로 졸업까지 영역별 남은 학점은 {listed}{more}입니다.")
    elif total and total.remaining > 0:
        parts.append(
            f"{d.admission_year}학번 기준으로 영역 학점은 채웠고 졸업 총학점이 {_n(total.remaining)}학점 남았습니다."
        )
    else:
        parts.append(f"{d.admission_year}학번 기준으로 영역별 학점은 모두 채웠습니다.")
    if total and not d.graduation_ready:
        parts.append(f"졸업 총학점은 {_n(total.required)}학점 중 {_n(total.earned)}학점을 취득했습니다.")
    cond = [a for a in d.areas if not a.condition_met]
    for a in cond:
        parts.append(f"{a.name}은 {a.condition} 조건을 아직 채우지 못했습니다.")
    missing = [r for r in d.required_courses if r.status == "missing"]
    if missing:
        parts.append(
            "필수 과목 중 " + ", ".join(f"{r.code}({r.name})" for r in missing) + "를 아직 듣지 않았습니다."
        )
    unknown = [r for r in d.required_courses if r.status == "unknown"]
    if unknown:
        parts.append(
            "영역 단위로만 입력해 필수 과목 "
            + ", ".join(r.code for r in unknown)
            + "의 이수 여부는 확인이 필요합니다."
        )
    unmet = [e for e in d.evaluations if e.status == "unmet"]
    if unmet:
        parts.append("아직 충족하지 않은 졸업 평가 항목은 " + ", ".join(e.name for e in unmet) + "입니다.")
    nc = [e for e in d.evaluations if e.status == "needs_check"]
    if nc:
        parts.append(
            ", ".join(e.name for e in nc[:4]) + (" 등" if len(nc) > 4 else "") + "은 직접 확인이 필요합니다."
        )
    unv = [a for a in d.areas if a.needs_check_credit > 0]
    for a in unv:
        parts.append(
            f"{a.name}의 {_n(a.needs_check_credit)}학점은 산학·창업 과목이라 영역 인정 여부를 학과에 확인해야 합니다."
        )
    return " ".join(parts)


def roadmap_text(r: Roadmap) -> str:
    if not r.semesters:
        return "남은 과목이 없어 로드맵에 넣을 과목이 없습니다."
    first = r.semesters[0]
    names = ", ".join((c.code or c.slot or "") + (f"({c.name})" if c.code else "") for c in first.courses[:6])
    return (
        f"{to_korean(r.target_semester)} 졸업을 목표로 학기당 최대 {r.credits_per_semester}학점씩 "
        f"{len(r.semesters)}개 학기 로드맵을 만들었습니다. {to_korean(first.semester)}에는 {names} 등 "
        f"{_n(first.total_credit)}학점을 추천합니다. 선택 영역 과목은 후보로 바꿀 수 있습니다."
    )


def infeasible_text(conditions: list[str], earliest: str | None, target: str | None) -> str:
    if conditions == ["no_curriculum_data"]:
        return "이 학번은 과목 자료가 없어 로드맵을 만들 수 없어요. 영역별 남은 학점 진단만 제공합니다."
    head = f"{to_korean(target)}까지는 졸업할 수 없어요. " if target else ""
    cond = "맞출 수 없는 조건: " + "; ".join(conditions[:4]) + ". " if conditions else ""
    tail = (
        f"가장 빠른 졸업 학기는 {to_korean(earliest)}입니다. 목표 학기를 {to_korean(earliest)}로 바꾸거나 학기당 학점을 늘릴까요?"
        if earliest
        else "목표 학기를 늦추거나 학기당 학점을 늘려 다시 물어봐 주세요."
    )
    return head + cond + tail


def claim_text(c: ClaimCheck, area_names: dict[str, str]) -> str:
    claimed = area_names.get(c.claimed_area, c.claimed_area)
    if c.verdict == "match":
        s = f"{c.course_code}를 {claimed}(으)로 고쳐 다시 진단했습니다."
        if c.rule_conflict:
            s += " 졸업 규정 원문이 학생 말을 지지해 우리 규칙 데이터를 운영자에게 자동으로 알렸습니다."
        return s
    if c.verdict == "mismatch":
        actual = area_names.get(c.actual_area or "", c.actual_area or "다른 영역")
        return f"졸업 규정상 {c.course_code}는 {claimed}이 아니라 {actual} 과목이라 진단을 그대로 두었습니다. 근거 조항을 확인해 주세요."
    return f"{c.course_code}가 {claimed}(으)로 인정되는지는 규정만으로 판단할 수 없어 확인이 필요합니다. 학과에 문의해 주세요."


def compose(result: dict[str, Any], area_names: dict[str, str]) -> str:
    parts: list[str] = []
    if result.get("claim"):
        parts.append(claim_text(ClaimCheck.model_validate(result["claim"]), area_names))
    if result.get("diagnosis"):
        parts.append(diagnosis_text(Diagnosis.model_validate(result["diagnosis"])))
    if result.get("roadmap"):
        parts.append(roadmap_text(Roadmap.model_validate(result["roadmap"])))
    inf = result.get("infeasible")
    if inf:
        parts.append(
            infeasible_text(inf.get("conditions") or [], inf.get("earliest_semester"), result.get("target"))
        )
    if result.get("credits_note"):
        parts.append(result["credits_note"])
    return " ".join(p for p in parts if p)
