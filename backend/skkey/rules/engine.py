"""RuleEngine 구현: rules/의 순수 함수 묶음. 입출력·LLM 없음."""

from __future__ import annotations

from datetime import datetime

from skkey.contracts.domain import (
    Diagnosis,
    GradRule,
    Offering,
    Plan,
    Roadmap,
    RoadmapResult,
    Task,
    Transcript,
    Violation,
    Weights,
)
from skkey.rules.diagnose import diagnose
from skkey.rules.plan import plan_today
from skkey.rules.roadmap import build_roadmap
from skkey.rules.verify import verify


class DefaultRuleEngine:
    def plan_today(self, tasks: list[Task], weights: Weights, now: datetime) -> Plan:
        return plan_today(tasks, weights, now)

    def diagnose(self, transcript: Transcript, rules: list[GradRule]) -> Diagnosis:
        return diagnose(transcript, rules)

    def build_roadmap(
        self,
        d: Diagnosis,
        target: str,
        credits: int,
        offerings: list[Offering],
        rules: list[GradRule],
        next_semester: str,
    ) -> RoadmapResult:
        return build_roadmap(d, target, credits, offerings, rules, next_semester)

    def verify(self, roadmap: Roadmap, transcript: Transcript, rules: list[GradRule]) -> list[Violation]:
        return verify(roadmap, transcript, rules)
