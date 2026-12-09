"""RAG 공통 처리: 의미 단위 청킹, 임베딩, pgvector 검색."""
from __future__ import annotations

import re

from .. import config, db
from . import ai
from .extractors import extract_document


def _split_sections(text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    heading, buffer = "", []
    for line in text.splitlines():
        match = re.match(r"^\s*#{1,6}\s+(.*)", line)
        if match:
            if "".join(buffer).strip():
                sections.append((heading, "\n".join(buffer).strip()))
            heading, buffer = match.group(1).strip(), []
        else:
            buffer.append(line)
    if "".join(buffer).strip():
        sections.append((heading, "\n".join(buffer).strip()))
    return sections or [("", text.strip())]


def _split_long_paragraph(text: str, size: int) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+|\n+", text) if s.strip()]
    units: list[str] = []
    for sentence in sentences or [text]:
        if len(sentence) <= size:
            units.append(sentence)
            continue
        fragment = ""
        for word in sentence.split():
            if len(word) > size:
                if fragment:
                    units.append(fragment)
                    fragment = ""
                units.extend(word[i:i + size] for i in range(0, len(word), size))
            elif fragment and len(fragment) + len(word) + 1 > size:
                units.append(fragment)
                fragment = word
            else:
                fragment = f"{fragment} {word}".strip()
        if fragment:
            units.append(fragment)

    parts: list[str] = []
    current = ""
    for unit in units:
        if current and len(current) + len(unit) + 1 > size:
            parts.append(current)
            current = unit
        else:
            current = f"{current}\n{unit}".strip()
    if current:
        parts.append(current)
    return parts


def chunk_text(text: str) -> list[tuple[str, str]]:
    """제목·문단·문장 순으로 경계를 유지하고 같은 섹션 안에서만 약간 겹친다."""
    rag_cfg = config.get()["rag"]
    size, overlap = rag_cfg["chunk_chars"], rag_cfg["chunk_overlap"]
    output: list[tuple[str, str]] = []
    for heading, body in _split_sections(text):
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        current = ""
        for paragraph in paragraphs:
            parts = _split_long_paragraph(paragraph, size) if len(paragraph) > size else [paragraph]
            for part in parts:
                if current and len(current) + len(part) + 1 > size:
                    output.append((heading, current))
                    tail = current[-overlap:].lstrip() if overlap else ""
                    current = f"{tail}\n{part}" if tail and len(tail) + len(part) + 1 <= size else part
                else:
                    current = f"{current}\n{part}".strip()
        if current:
            output.append((heading, current))
    return output


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{float(value):.8f}" for value in values) + "]"


def _pieces(doc: dict) -> list[tuple[str, dict, str]]:
    """형식별 결과를 공통 청크로 바꾼다. 한 이미지 요소는 한 청크로 유지한다."""
    items = extract_document(doc)
    pieces: list[tuple[str, dict, str]] = []
    for item in items:
        if not item.chunkable:
            pieces.append((item.text, item.meta, item.chunk_type))
            continue
        for section, content in chunk_text(item.text):
            if not content.strip():
                continue
            meta = {**item.meta, "section": section} if section else dict(item.meta)
            prefix = doc["title"]
            if item.meta.get("page"):
                prefix += f" (p.{item.meta['page']})"
            if item.chunk_type == "table":
                prefix += f" 표 {item.meta.get('table', '')}".strip()
            elif section:
                prefix += f" > {section}"
            pieces.append((f"{prefix}\n{content}", meta, item.chunk_type))
    return pieces


def ingest(doc_id: int) -> int:
    """원본을 추출·분할·임베딩한 뒤 pgvector 청크를 트랜잭션으로 교체한다."""
    doc = db.one("SELECT * FROM knowledge_docs WHERE id = ?", (doc_id,))
    if not doc:
        raise ValueError("문서 없음")
    pieces = _pieces(doc)
    if not pieces:
        raise ValueError("추출된 텍스트나 이미지가 없습니다.")

    vectors = ai.embed([text for text, _, _ in pieces], company_id=doc["company_id"])
    expected_dim = config.get()["embedding"].get("dim", 1024)
    if any(len(vector) != expected_dim for vector in vectors):
        actual = sorted({len(vector) for vector in vectors})
        raise ValueError(f"임베딩 차원 불일치: 모델={actual}, DB 설정={expected_dim}. 같은 임베딩 모델로 재색인하세요.")

    rows = []
    for seq, ((text, meta, chunk_type), vector) in enumerate(zip(pieces, vectors)):
        rows.append((doc["company_id"], seq, text, db.jdump(meta), chunk_type, _vector_literal(vector)))
    db.replace_chunks(doc_id, rows)
    db.update("knowledge_docs", doc_id, {"chunk_count": len(pieces), "status": "ready", "error": None})
    return len(pieces)


def update_image_note(doc_id: int, chunk_id: int, company_id: int, note: str, tags: str) -> None:
    row = db.one("""SELECT c.id, c.text, c.meta, c.chunk_type, d.title
                     FROM knowledge_chunks c JOIN knowledge_docs d ON d.id = c.doc_id
                     WHERE c.id = ? AND c.doc_id = ? AND c.company_id = ?""",
                 (chunk_id, doc_id, company_id))
    if not row or row["chunk_type"] != "image":
        raise ValueError("업체 이미지 청크를 찾을 수 없습니다.")
    meta = db.jload(row["meta"], {})
    meta["note"] = note.strip()
    meta["tags"] = tags.strip()
    prefix = row["title"]
    if meta.get("page"):
        prefix += f" (p.{meta['page']})"
    content = "\n".join(part for part in (
        f"{prefix} 이미지 설명", meta.get("caption", ""), meta["note"],
        f"태그: {meta['tags']}" if meta["tags"] else "",
    ) if part)
    vector = ai.embed([content], company_id=company_id)[0]
    expected_dim = config.get()["embedding"].get("dim", 1024)
    if len(vector) != expected_dim:
        raise ValueError(f"임베딩 차원 {len(vector)}이 DB 차원 {expected_dim}과 다릅니다.")
    db.update_chunk_embedding(chunk_id, content, db.jdump(meta), _vector_literal(vector))


def _bigrams(text: str) -> set[str]:
    text = re.sub(r"\s+", "", text.lower())
    return {text[i:i + 2] for i in range(len(text) - 1)}


def _codes(text: str) -> set[str]:
    return {match.lower() for match in re.findall(r"[A-Za-z][A-Za-z0-9.]*|\d+[A-Za-z]+[A-Za-z0-9]*", text)}


def lexical(query: str, text: str) -> float:
    query_bigrams = _bigrams(query)
    score = len(query_bigrams & _bigrams(text)) / len(query_bigrams) if query_bigrams else 0.0
    query_codes = _codes(query)
    if query_codes:
        score = 0.6 * score + 0.4 * len(query_codes & _codes(text)) / len(query_codes)
    return score


def search(company_id: int, query: str, top_k: int | None = None) -> list[dict]:
    """같은 업체의 pgvector 코사인 검색 후보를 가져와 키워드 점수로 재정렬한다."""
    rag_cfg = config.get()["rag"]
    top_k = top_k or rag_cfg["top_k"]
    query_vector = ai.embed([query], company_id=company_id)[0]
    expected_dim = config.get()["embedding"].get("dim", 1024)
    if len(query_vector) != expected_dim:
        raise ValueError(f"질문 임베딩 차원 {len(query_vector)}이 DB 차원 {expected_dim}과 다릅니다.")
    literal = _vector_literal(query_vector)
    candidates = max(top_k * 5, 20)
    rows = db.all("""SELECT c.id, c.text, c.meta, d.title,
                           1 - (c.embedding_vector <=> ?::vector) AS vector_score
                    FROM knowledge_chunks c JOIN knowledge_docs d ON d.id = c.doc_id
                    WHERE c.company_id = ? AND c.embedding_vector IS NOT NULL AND d.status = 'ready'
                    ORDER BY c.embedding_vector <=> ?::vector LIMIT ?""",
                  (literal, company_id, literal, candidates))
    scored = []
    vector_weight = rag_cfg.get("vector_weight", 0.7)
    for row in rows:
        vector_score = float(row["vector_score"] or 0)
        keyword_score = lexical(query, row["text"])
        score = vector_weight * vector_score + (1 - vector_weight) * keyword_score
        meta = db.jload(row["meta"], {})
        scored.append({"chunk_id": row["id"], "doc_title": row["title"], "score": round(score, 3),
                       "vector": round(vector_score, 3), "keyword": round(keyword_score, 3),
                       "text": row["text"], "meta": meta})
    scored.sort(key=lambda item: item["score"], reverse=True)
    return [item for item in scored[:top_k] if item["score"] >= rag_cfg["min_score"]]
