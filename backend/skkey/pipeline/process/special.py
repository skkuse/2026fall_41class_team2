"""전용 처리: 졸업 자료, 교육과정, 개설강좌 (README 11.5-6, 7.5)."""

from __future__ import annotations

import json
import logging
from typing import Any

from skkey.db.repos import grad as grad_repo
from skkey.pipeline.process.chunk_embed import chunk_text, replace_chunks

log = logging.getLogger("skkey.process.special")


async def _task(conn: Any, admin_id: str | None, content: str, ref_url: str) -> None:
    if admin_id is None:
        log.warning("운영자 계정이 없어 확인 작업을 만들지 않음")
        return
    if not await grad_repo.open_task_exists(conn, ref_url, content):
        await grad_repo.create_report(conn, admin_id, "task", content, ref_url=ref_url)


async def process_grad_docs(conn: Any, llm: Any, rows: list[Any], admin_id: str | None) -> None:
    """페이지와 PDF 본문을 청크로 만들어 doc_type=grad_rule로 넣는다. 링크가 사라진 자료의 청크는 지운다."""
    for r in rows:
        meta = r["meta"] or {}
        if meta.get("unlinked"):
            await conn.execute(
                "delete from knowledge.knowledge_chunks where doc_type = 'grad_rule' and source_url = $1",
                r["url"],
            )
            continue
        had = await conn.fetchval(
            "select count(*) from knowledge.knowledge_chunks where doc_type = 'grad_rule' and source_url = $1",
            r["url"],
        )
        await replace_chunks(
            conn, llm, meta.get("doc_type", "grad_rule"), r["url"], chunk_text(r["text"] or "")
        )
        if had:  # 바뀐 자료 → 규칙 YAML 갱신 필요 여부 확인
            await _task(
                conn,
                admin_id,
                f"졸업 규정 자료가 바뀌었어요. 졸업 규칙 YAML 갱신이 필요한지 확인해 주세요: {r['title']}",
                r["url"],
            )


async def process_curriculum(conn: Any, rows: list[Any], admin_id: str | None) -> None:
    """교육과정 페이지의 과목 코드·학점을 부록 B 과목표와 대조해 바뀐 과목을 확인 작업으로 남긴다."""
    from skkey.pipeline.jobs.load_rules import curriculum_courses

    known: dict[str, dict[str, Any]] = {}
    for name in ("sw_2021_2023", "sw_2024_2025", "sw_2026"):
        for c in curriculum_courses(name):
            known[c["code"]] = c
    for r in rows:
        try:
            crawled = json.loads(r["text"] or "[]")
        except json.JSONDecodeError:
            continue
        diffs = []
        for c in crawled:
            k = known.get(c["code"])
            if k is None:
                diffs.append(f"새 과목 {c['code']} {c['name']}")
            elif float(k["credit"]) != float(c["credit"]):
                diffs.append(f"{c['code']} 학점 {k['credit']}→{c['credit']}")
        if diffs:
            await _task(
                conn,
                admin_id,
                "교육과정 변경 확인 필요: "
                + "; ".join(diffs[:15])
                + (f" 외 {len(diffs) - 15}건" if len(diffs) > 15 else ""),
                r["url"],
            )


async def process_offered(conn: Any, rows: list[Any]) -> None:
    """운영자가 넣은 개설강좌 CSV → knowledge.offered_courses (학기 단위로 지우고 다시 넣기)."""
    from skkey.pipeline.jobs.load_rules import curriculum_courses

    area_of = {c["code"]: c["area"] for c in curriculum_courses("sw_2026")}
    for r in rows:
        data = json.loads(r["text"] or "{}")
        sem = data.get("semester")
        if not sem:
            continue
        await conn.execute("delete from knowledge.offered_courses where semester = $1", sem)
        for c in data.get("courses") or []:
            code = (c.get("code") or "").strip()
            if not code:
                continue
            prereq = [p.strip() for p in (c.get("prerequisite") or "").split(";") if p.strip()]
            await conn.execute(
                """insert into knowledge.offered_courses (semester, course_code, course_name, credit, area, prerequisite)
                   values ($1,$2,$3,$4,$5,$6) on conflict (semester, course_code) do nothing""",
                sem,
                code,
                c.get("name") or code,
                float(c.get("credit") or 3),
                c.get("area") or area_of.get(code, "unknown"),
                prereq or None,
            )
