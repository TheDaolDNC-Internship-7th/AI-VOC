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
_SENT_SPLIT = re.compile(r"(?<=[.!?。])\s+")


def _units(body: str) -> list[tuple[str, str]]:
    """본문을 문장 단위로 쪼갠다. (문장, 앞 문장과 이을 구분자) 목록.
    문단은 빈 줄, 줄(목록 항목 등)은 줄바꿈, 문장은 마침표·물음표·느낌표 뒤 공백을 경계로 본다."""
    out: list[tuple[str, str]] = []
    for pi, para in enumerate(p for p in re.split(r"\n\s*\n", body) if p.strip()):
        for li, line in enumerate(l for l in para.splitlines() if l.strip()):
            for si, sent in enumerate(x for x in _SENT_SPLIT.split(line.strip()) if x.strip()):
                sep = " " if si else "\n"          # 같은 줄 안 문장은 공백, 새 줄·새 문단은 줄바꿈
                out.append((sent.strip(), "" if (pi == li == si == 0) else sep))
    return out


def _hard_split(sent: str, size: int) -> list[str]:
    """chunk_chars 보다 긴 한 문장만 예외로 자른다. 가능하면 공백에서 자른다."""
    parts = []
    while len(sent) > size:
        cut = sent.rfind(" ", size // 2, size)
        cut = cut if cut > 0 else size
        parts.append(sent[:cut].strip())
        sent = sent[cut:].strip()
    return parts + ([sent] if sent else [])


def chunk_text(text: str) -> list[tuple[str, str]]:
    """(소제목, 청크) 목록.

    - 마크다운 제목(#)이 바뀌면 청크를 나눈다 (서로 다른 제목의 내용은 한 청크에 섞지 않음).
    - 같은 제목 안에서는 문장을 chunk_chars 이하로 이어 붙인다. 문장 중간에서는 자르지 않는다
      (한 문장이 chunk_chars 보다 길 때만 예외).
    - 겹침(chunk_overlap)도 문장 단위: 앞 청크의 마지막 문장들 중 overlap 글자 안에 드는 것만 다음 청크 앞에 반복.
    """
    rc = config.get()["rag"]
    size, overlap = rc["chunk_chars"], rc["chunk_overlap"]
    out: list[tuple[str, str]] = []
    for head, body in _split_sections(text):
        units: list[tuple[str, str]] = []
        for sent, sep in _units(body):
            pieces = _hard_split(sent, size) if len(sent) > size else [sent]
            units += [(pc, sep if i == 0 else " ") for i, pc in enumerate(pieces)]
        cur: list[tuple[str, str]] = []

        def text_of(us: list[tuple[str, str]]) -> str:
            return "".join((sep if i else "") + u for i, (u, sep) in enumerate(us))

        for unit in units:
            if cur and len(text_of(cur + [unit])) > size:
                out.append((head, text_of(cur)))
                tail: list[tuple[str, str]] = []
                for u in reversed(cur):                       # 문장 단위 겹침
                    if len(text_of([u] + tail)) > overlap:
                        break
                    tail.insert(0, u)
                cur = tail if len(text_of(tail + [unit])) <= size else []
            cur.append(unit)
        if cur:
            out.append((head, text_of(cur)))
    return out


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


def fail_interrupted() -> int:
    """서버 시작 때 호출. 백그라운드 처리 중에 서버가 꺼져 processing 으로 남은 문서를 오류로 바꾼다."""
    rows = db.all("SELECT id FROM knowledge_docs WHERE status = 'processing'")
    for r in rows:
        db.run("DELETE FROM knowledge_chunks WHERE doc_id = ?", (r["id"],))
        db.update("knowledge_docs", r["id"], {"status": "error", "chunk_count": 0,
                                              "error": "처리 중 서버가 다시 시작되어 중단됨 — 삭제 후 다시 등록하세요"})
    return len(rows)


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
def score_chunks(company_id: int, query: str) -> list[dict]:
    """업체 지식 안의 모든 청크 점수 (높은 순). 업체 간 데이터 격리.
    하이브리드 점수 = vector_weight × 코사인 + (1 − vector_weight) × 키워드 점수.
    프로토타입은 파이썬 계산 — 본 개발은 pgvector(코사인) + pg_trgm(키워드) SQL 로 교체."""
    rows = db.all("""SELECT c.id, c.doc_id, c.seq, c.text, c.meta, c.embedding, d.title FROM knowledge_chunks c
                     JOIN knowledge_docs d ON d.id = c.doc_id WHERE c.company_id = ?""", (company_id,))
    if not rows:
        return []
    qv = ai.embed([query], company_id=company_id)[0]
    w = config.get()["rag"].get("vector_weight", 0.5)
    scored = []
    for r in rows:
        emb = db.jload(r["embedding"], [])
        vec = _cos(qv, emb) if len(emb) == len(qv) else 0.0      # 차원이 다르면(임베딩 모델 변경 후 재색인 안 함) 비교하지 않음
        lex = lexical(query, r["text"])
        scored.append({"chunk_id": r["id"], "doc_id": r["doc_id"], "seq": r["seq"], "doc_title": r["title"],
                       "score": round(w * vec + (1 - w) * lex, 3), "vector": round(vec, 3), "keyword": round(lex, 3),
                       "text": r["text"], "meta": db.jload(r["meta"], {})})
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored


def join_chunks(texts: list[str]) -> str:
    """같은 문서의 연속 청크를 하나의 근거 글로 잇는다.
    청크 첫 줄(문서 제목 > 소제목)이 앞 청크와 같으면 빼고, 겹침으로 반복된 앞부분도 뺀다."""
    out, prev_head, prev_body = [], None, ""
    for t in texts:
        head, _, body = t.partition("\n")
        if head != prev_head:
            out.append(head)
        for k in range(min(len(body), len(prev_body)), 3, -1):   # 겹침으로 반복된 앞부분 제거 (문장·줄 경계에서만)
            if prev_body.endswith(body[:k]) and (k == len(body) or body[k] in " \n"):
                body = body[k:].lstrip()
                break
        if body:
            out.append(body)
        prev_head, prev_body = head, t.partition("\n")[2]
    return "\n".join(out)


def expand(hits: list[dict], window: int) -> list[dict]:
    """검색된 청크마다 같은 문서의 앞뒤 window 개 청크를 붙여 context 로 만든다.
    같은 문서에서 범위가 겹치는 결과는 하나로 합치고 높은 점수를 남긴다."""
    if window <= 0:
        return [{**h, "context": h["text"]} for h in hits]
    groups: list[dict] = []
    for h in hits:                                            # 점수 높은 순
        lo, hi = h["seq"] - window, h["seq"] + window
        g = next((g for g in groups if g["doc_id"] == h["doc_id"] and lo <= g["hi"] + 1 and hi >= g["lo"] - 1), None)
        if g:
            g["lo"], g["hi"] = min(g["lo"], lo), max(g["hi"], hi)
            g["seqs"].append(h["seq"])
        else:
            groups.append({**h, "lo": lo, "hi": hi, "seqs": [h["seq"]]})
    for g in groups:
        rows = db.all("SELECT text FROM knowledge_chunks WHERE doc_id = ? AND seq BETWEEN ? AND ? ORDER BY seq",
                      (g["doc_id"], g["lo"], g["hi"]))
        g["context"] = join_chunks([r["text"] for r in rows]) if rows else g["text"]
        g.pop("lo"), g.pop("hi")
    return groups


def search(company_id: int, query: str, top_k: int | None = None, window: int | None = None) -> list[dict]:
    """상위 top_k 중 min_score 이상만 고르고, 앞뒤 청크를 붙인 context 와 함께 돌려준다."""
    rc = config.get()["rag"]
    top_k = top_k or rc["top_k"]
    window = rc.get("neighbor_window", 0) if window is None else window
    hits = [h for h in score_chunks(company_id, query)[:top_k] if h["score"] >= rc["min_score"]]
    return expand(hits, window)
