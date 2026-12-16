"""청크·임베딩 (README 11.5-8): 문단 경계 우선, 800자, 겹침 100자. 임베딩은 100개씩."""

from __future__ import annotations

from typing import Any

CHUNK = 800
OVERLAP = 100


def chunk_text(text: str, size: int = CHUNK, overlap: int = OVERLAP) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    chunks: list[str] = []
    cur = ""
    for p in paras:
        while len(p) > size:  # 아주 긴 문단은 잘라 넣는다
            if cur:
                chunks.append(cur)
                cur = cur[-overlap:]
            take = size - len(cur) - 1 if len(cur) < size else size
            cur = (cur + "\n" + p[:take]).strip()
            chunks.append(cur)
            cur = cur[-overlap:]
            p = p[take:]
        if len(cur) + len(p) + 1 > size and cur:
            chunks.append(cur)
            cur = cur[-overlap:] + "\n" + p
        else:
            cur = (cur + "\n" + p).strip()
    if cur.strip():
        chunks.append(cur.strip())
    # 겹침만 남은 마지막 조각 제거
    return [c for i, c in enumerate(chunks) if i == 0 or len(c) > overlap]


async def embed_all(llm: Any, texts: list[str]) -> list[list[float]]:
    out: list[list[float]] = []
    for i in range(0, len(texts), 100):
        out += await llm.embed(texts[i : i + 100], "document")
    return out


async def replace_chunks(
    conn: Any, llm: Any, doc_type: str, source_url: str, texts: list[str], ref_id: int | None = None
) -> int:
    await conn.execute(
        "delete from knowledge.knowledge_chunks where doc_type = $1 and source_url = $2 and ($3::bigint is null or ref_id = $3)",
        doc_type,
        source_url,
        ref_id,
    )
    if not texts:
        return 0
    vecs = await embed_all(llm, texts)
    await conn.executemany(
        "insert into knowledge.knowledge_chunks (doc_type, source_url, text, embedding, ref_id) values ($1,$2,$3,$4,$5)",
        [(doc_type, source_url, t, v, ref_id) for t, v in zip(texts, vecs, strict=True)],
    )
    return len(texts)
