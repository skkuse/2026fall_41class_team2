"""agent_ro로 학교 지식 읽기, 벡터 검색 (README 9.10). 쓰기 없음."""

from __future__ import annotations

from typing import Any

from skkey.contracts.domain import GradRule, Offering


class KnowledgeReader:
    def __init__(self, pool: Any) -> None:
        self.pool = pool

    async def grad_rules(self, admission_year: int) -> list[GradRule]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "select * from knowledge.grad_rules where admission_year = $1 order by rule_id",
                admission_year,
            )
        return [
            GradRule(
                rule_id=r["rule_id"],
                admission_year=r["admission_year"],
                area=r["area"],
                kind=r["kind"],
                required_credit=float(r["required_credit"]),
                required_courses=list(r["required_courses"]),
                article=r["article"],
                source_url=r["source_url"],
                detail=dict(r["detail"] or {}),
            )
            for r in rows
        ]

    async def offerings(self, semester: str) -> list[Offering]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "select * from knowledge.offered_courses where semester = $1 order by course_code", semester
            )
        return [
            Offering(
                semester=r["semester"],
                course_code=r["course_code"],
                course_name=r["course_name"],
                credit=float(r["credit"]),
                area=r["area"],
                prerequisite=list(r["prerequisite"] or []),
            )
            for r in rows
        ]

    async def search(self, vector: list[float], doc_types: list[str], k: int = 5) -> list[dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """select chunk_id, doc_type, source_url, text, 1 - (embedding <=> $1) as score
                   from knowledge.knowledge_chunks where doc_type = any($2)
                   order by embedding <=> $1 limit $3""",
                vector,
                doc_types,
                k,
            )
        return [dict(r) for r in rows]

    async def search_text(self, terms: list[str], doc_types: list[str], k: int = 5) -> list[dict[str, Any]]:
        pats = [f"%{t}%" for t in terms if t]
        if not pats:
            return []
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """select chunk_id, doc_type, source_url, text, 1.0 as score from knowledge.knowledge_chunks
                   where doc_type = any($1) and text ilike any($2) order by chunk_id limit $3""",
                doc_types,
                pats,
                k,
            )
        return [dict(r) for r in rows]
