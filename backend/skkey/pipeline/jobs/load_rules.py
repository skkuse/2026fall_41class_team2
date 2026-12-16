"""load-rules: 졸업 규칙 YAML → knowledge.grad_rules (README 7.5).

입학년도 단위로 지우고 다시 넣기(한 트랜잭션). 변환 규칙:
영역마다 kind=credit, 필수 과목마다 kind=course, 평가 항목마다 kind=evaluation, 메타는 area='_meta'(kind=meta).
"""

from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from skkey.contracts.domain import CurriculumCourse, GradRule

DATA = Path(__file__).resolve().parents[2] / "rules" / "data"
RULES_DIR = DATA / "grad_rules"
CURR_DIR = DATA / "curriculum"
YEARS = list(range(2016, 2027))
AGGREGATE_GROUPS = {"major_total", "liberal_total", "liberal_pick", "total"}


def _load(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data


def parse_rec(rec: str | None) -> tuple[int | None, int | None]:
    if not rec or rec == "—":
        return None, None
    m = re.fullmatch(r"(\d)-([12])", rec)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.match(r"(\d)학년", rec)
    if m:
        return int(m.group(1)), None
    return None, None


@lru_cache
def curriculum_courses(name: str) -> list[dict[str, Any]]:
    p = CURR_DIR / f"{name}.yaml"
    if not p.exists():
        return []
    out = []
    for c in _load(p).get("courses") or []:
        y, t = parse_rec(c.get("rec"))
        out.append(
            CurriculumCourse(
                code=c["code"],
                name=c["name"],
                credit=float(c["credit"]),
                area=c["area"],
                rec_year=y,
                rec_term=t,
                category=c["category"],
                area_verified=bool(c.get("area_verified", True)),
                prereq=list(c.get("prereq") or []),
            ).model_dump()
        )
    return out


def year_files(year: int) -> list[Path]:
    main = RULES_DIR / f"{year}.yaml"
    files = [main]
    data = _load(main)
    files += [RULES_DIR / e for e in data.get("extends") or []]
    if data.get("curriculum"):
        files.append(DATA / "grad_rules" / ".." / data["curriculum"])
    return files


def build_rules(year: int) -> list[GradRule]:
    """한 입학년도의 YAML을 GradRule 목록으로. 파일이 없으면 빈 목록."""
    main = RULES_DIR / f"{year}.yaml"
    if not main.exists():
        return []
    data = _load(main)
    sources: dict[str, str] = data.get("sources") or {}
    version = hashlib.sha256(b"".join(p.read_bytes() for p in year_files(year) if p.exists())).hexdigest()[
        :16
    ]
    areas: list[dict[str, Any]] = []
    required: list[dict[str, Any]] = []
    evaluations: list[dict[str, Any]] = []
    for ext in data.get("extends") or []:
        part = _load(RULES_DIR / ext)
        areas += part.get("areas") or []
        required += part.get("required_courses") or []
        evaluations += part.get("evaluations") or []
    cur_name = Path(data["curriculum"]).stem if data.get("curriculum") else None
    courses = curriculum_courses(cur_name) if cur_name else []
    by_area: dict[str, list[str]] = {}
    for c in courses:  # 영역이 확인되지 않은 과목(산학·창업)은 영역 과목 목록에 넣지 않는다
        if c.get("area_verified", True):
            by_area.setdefault(c["area"], []).append(c["code"])
    names = {c["code"]: c["name"] for c in courses}

    def src(key: str) -> str:
        return sources.get(key, key)

    rules: list[GradRule] = []
    free = data.get("free_area") or {}
    tot = data["total_credits"]
    areas = areas + [
        {
            "id": "free",
            "name": "자유선택",
            "group": "free",
            "required_credit": 0,
            "article": free.get("article", tot["article"]),
            "source": free.get("source", tot["source"]),
        },
        {
            "id": "total",
            "name": "졸업 총학점",
            "group": "total",
            "required_credit": tot["required"],
            "article": tot["article"],
            "source": tot["source"],
        },
    ]
    for i, a in enumerate(areas):
        detail = {
            "name": a["name"],
            "group": a["group"],
            "input": a["group"] not in AGGREGATE_GROUPS,
            "courses": by_area.get(a["id"], []),
            "order": i,
        }
        if a.get("sum_of"):
            detail["sum_of"] = a["sum_of"]
        if a.get("pick"):
            detail["pick"] = a["pick"]
        rules.append(
            GradRule(
                rule_id=f"y{year}.credit.{a['id']}",
                admission_year=year,
                area=a["id"],
                kind="credit",
                required_credit=float(a["required_credit"]),
                article=a["article"],
                source_url=src(a["source"]),
                detail=detail,
            )
        )
    for r in required:
        rules.append(
            GradRule(
                rule_id=f"y{year}.course.{r['code']}",
                admission_year=year,
                area=r["area"],
                kind="course",
                required_courses=[r["code"]],
                article=r["article"],
                source_url=src(r["source"]),
                detail={"name": names.get(r["code"], r["code"])},
            )
        )
    for e in evaluations:
        rules.append(
            GradRule(
                rule_id=f"y{year}.evaluation.{e['id']}",
                admission_year=year,
                area=e["id"],
                kind="evaluation",
                article=e["article"],
                source_url=src(e["source"]),
                detail={"name": e["name"], "condition": e["condition"]},
            )
        )
    mx = data["max_credits_per_semester"]
    rules.append(
        GradRule(
            rule_id=f"y{year}.meta",
            admission_year=year,
            area="_meta",
            kind="meta",
            article=mx["article"],
            source_url=src(mx["source"]),
            detail={
                "total_credits": tot["required"],
                "max_credits_per_semester": {"normal": mx["normal"], "honors": mx["honors"]},
                "curriculum": data.get("curriculum"),
                "courses": courses,
                "sources": sources,
            },
        )
    )
    for r in rules:
        r.detail["version"] = version
    return rules


async def run(settings: Any, args: Any) -> dict[str, int]:
    from skkey.pipeline.db import pipeline_pool

    n = 0
    async with pipeline_pool(settings) as pool, pool.acquire() as conn:
        for year in YEARS:
            rules = build_rules(year)
            if not rules:
                continue
            async with conn.transaction():
                await conn.execute("delete from knowledge.grad_rules where admission_year = $1", year)
                await conn.executemany(
                    """insert into knowledge.grad_rules (rule_id, admission_year, area, kind, required_credit, required_courses,
                                                         article, source_url, detail, version) values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)""",
                    [
                        (
                            r.rule_id,
                            r.admission_year,
                            r.area,
                            r.kind,
                            r.required_credit,
                            r.required_courses,
                            r.article,
                            r.source_url,
                            r.detail,
                            r.detail["version"],
                        )
                        for r in rules
                    ],
                )
            n += len(rules)
    return {"years": len(YEARS), "rules": n}
