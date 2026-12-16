"""졸업 규칙 YAML 형식 검사 (README 7.5) — CI. # 졸업요건 진단, M-07, M-08"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest
import yaml

from skkey.pipeline.jobs.load_rules import CURR_DIR, RULES_DIR, YEARS, build_rules

CODE = re.compile(r"^([A-Z]{3}\d{4}|TBD-[A-Z0-9]+)$")
APPX = Path(__file__).resolve().parents[2] / "skkey" / "rules" / "data" / "appendix_a.csv"


@pytest.mark.parametrize("year", YEARS)
def test_year_file_structure(year: int) -> None:
    data = yaml.safe_load((RULES_DIR / f"{year}.yaml").read_text(encoding="utf-8"))
    for key in ("admission_year", "extends", "total_credits", "max_credits_per_semester", "sources"):
        assert key in data, key
    assert data["admission_year"] == year
    for ext in data["extends"]:
        assert (RULES_DIR / ext).exists(), ext  # extends 대상 존재
    if data.get("curriculum"):
        assert (RULES_DIR.parent / data["curriculum"]).exists()
    rules = build_rules(year)
    assert all(r.article.strip() for r in rules)  # article이 비어 있지 않음
    assert all(r.source_url.startswith("https://") for r in rules)
    for r in rules:
        for code in r.required_courses:
            assert CODE.match(code), code
    leaf = [r for r in rules if r.kind == "credit" and r.detail.get("input") and r.area != "free"]
    total = next(r for r in rules if r.area == "total")
    assert sum(r.required_credit for r in leaf) + sum(r.required_credit for r in rules if r.detail.get("group") == "liberal_pick") <= total.required_credit


@pytest.mark.parametrize("name", ["sw_2021_2023", "sw_2024_2025", "sw_2026"])
def test_curriculum_codes(name: str) -> None:
    data = yaml.safe_load((CURR_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
    codes = [c["code"] for c in data["courses"]]
    assert len(codes) == len(set(codes)) and all(CODE.match(c) for c in codes)
    assert all(c["area"] in ("major_core", "major_adv", "major_lab", "ds") for c in data["courses"])


def test_appendix_a_numbers_match_yaml() -> None:
    """부록 A 표의 숫자와 YAML 숫자가 같다."""
    rows = list(csv.DictReader(APPX.open(encoding="utf-8")))
    checked = 0
    for row in rows:
        a, b = map(int, row["years"].split("-"))
        for year in range(a, b + 1):
            got = {r.area: r.required_credit for r in build_rules(year) if r.kind == "credit"}
            assert got.get(row["area"]) == float(row["required"]), (year, row)
            checked += 1
    assert checked > 100


def test_unsupported_years_have_no_rules() -> None:
    assert build_rules(2015) == [] and build_rules(2027) == []
