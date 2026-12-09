"""업체 지식(매뉴얼) 적재·검색.

적재: 원본 → (쪽/문단 단위) 텍스트 → 청크 → 임베딩 → knowledge_chunks
- 텍스트(.txt/.md): 제목(#) 단위로 묶은 뒤 길이로 자른다. 청크마다 '문서 제목 > 소제목' 을 앞에 붙여 맥락 보존
- PDF: 쪽마다 텍스트 추출 (meta.page). 스캔 PDF·표·그림 처리는 본 개발 과제 (미니프로젝트 OCR 파이프라인 재사용 후보)
- 이미지: 이미지 자체는 검색이 안 되므로 '설명 메타데이터(caption)' 를 청크로 저장, meta.image 로 원본 연결
         → 답변 근거에 이미지를 함께 보여줄 수 있다
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from .. import config, db
from . import ai


def _split_sections(text: str) -> list[tuple[str, str]]:
    """마크다운 제목 기준으로 (소제목, 본문) 목록."""
    sections: list[tuple[str, str]] = []
    head, buf = "", []
    for line in text.splitlines():
        m = re.match(r"^\s*#{1,6}\s+(.*)", line)
        if m:
            if "".join(buf).strip():
                sections.append((head, "\n".join(buf).strip()))
            head, buf = m.group(1).strip(), []
        else:
            buf.append(line)
    if "".join(buf).strip():
        sections.append((head, "\n".join(buf).strip()))
    return sections or [("", text.strip())]


def chunk_text(text: str) -> list[tuple[str, str]]:
    """(소제목, 청크) 목록. 문단 경계를 우선해 chunk_chars 이하로 자르고 overlap 만큼 겹친다."""
    rc = config.get()["rag"]
    size, overlap = rc["chunk_chars"], rc["chunk_overlap"]
    out: list[tuple[str, str]] = []
    for head, body in _split_sections(text):
        paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
        cur = ""
        for p in paras:
            if len(cur) + len(p) + 1 <= size:
                cur = f"{cur}\n{p}".strip()
                continue
            if cur:
                out.append((head, cur))
            while len(p) > size:
                out.append((head, p[:size]))
                p = p[size - overlap:]
            cur = (cur[-overlap:] + "\n" + p).strip() if cur and overlap else p
        if cur:
            out.append((head, cur))
    return out


def _pdf_pages(path: Path) -> list[str]:
    from pypdf import PdfReader
    return [(p.extract_text() or "") for p in PdfReader(str(path)).pages]


def fail_interrupted() -> int:
    """서버 시작 때 호출. 백그라운드 처리 중에 서버가 꺼져 processing 으로 남은 문서를 오류로 바꾼다."""
    rows = db.all("SELECT id FROM knowledge_docs WHERE status = 'processing'")
    for r in rows:
        db.run("DELETE FROM knowledge_chunks WHERE doc_id = ?", (r["id"],))
        db.update("knowledge_docs", r["id"], {"status": "error", "chunk_count": 0,
                                              "error": "처리 중 서버가 다시 시작되어 중단됨 — 삭제 후 다시 등록하세요"})
    return len(rows)


def ingest(doc_id: int) -> int:
    """문서 하나를 청크·임베딩해 저장. 청크 수를 돌려준다."""
    doc = db.one("SELECT * FROM knowledge_docs WHERE id = ?", (doc_id,))
    if not doc:
        raise ValueError("문서 없음")
    db.run("DELETE FROM knowledge_chunks WHERE doc_id = ?", (doc_id,))
    title = doc["title"]
    pieces: list[tuple[str, dict]] = []   # (임베딩할 텍스트, meta)
    if doc["kind"] == "image":
        caption = (doc.get("image_caption") or "").strip()
        tags = (doc.get("tags") or "").strip()
        text = f"[이미지] {title}\n{caption}" + (f"\n태그: {tags}" if tags else "")
        pieces.append((text, {"type": "image", "image": doc["stored_path"], "caption": caption}))
    elif doc["kind"] == "pdf":
        for i, page in enumerate(_pdf_pages(config.upload_dir() / doc["stored_path"]), start=1):
            for head, ch in chunk_text(page):
                pieces.append((f"{title} (p.{i})\n{ch}", {"type": "text", "page": i, "section": head}))
    else:
        raw = (config.upload_dir() / doc["stored_path"]).read_text(encoding="utf-8", errors="replace")
        for head, ch in chunk_text(raw):
            prefix = f"{title} > {head}" if head else title
            pieces.append((f"{prefix}\n{ch}", {"type": "text", "section": head}))
    if not pieces:
        raise ValueError("추출된 텍스트가 없습니다 (스캔 PDF 는 프로토타입에서 미지원)")
    vecs = ai.embed([p[0] for p in pieces], company_id=doc["company_id"])
    for i, ((text, meta), vec) in enumerate(zip(pieces, vecs)):
        db.insert("knowledge_chunks", {
            "doc_id": doc_id, "company_id": doc["company_id"], "seq": i, "text": text,
            "meta": db.jdump(meta), "embedding": db.jdump([round(x, 5) for x in vec]),
        })
    db.update("knowledge_docs", doc_id, {"chunk_count": len(pieces), "status": "ready", "error": None})
    return len(pieces)


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / ((math.sqrt(sum(x * x for x in a)) or 1) * (math.sqrt(sum(y * y for y in b)) or 1))


def _bigrams(t: str) -> set[str]:
    t = re.sub(r"\s+", "", t.lower())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _codes(t: str) -> set[str]:
    """오류 코드·모델명 같은 영숫자 토큰 (OE, E1, 192.168.0.1 …)."""
    return {m.lower() for m in re.findall(r"[A-Za-z][A-Za-z0-9.]*|\d+[A-Za-z]+[A-Za-z0-9]*", t)}


def lexical(query: str, text: str) -> float:
    """키워드 점수: 질문 글자 2-gram 이 청크에 얼마나 있는지 + 영숫자 코드 일치 가산."""
    qb = _bigrams(query)
    lex = len(qb & _bigrams(text)) / len(qb) if qb else 0.0
    qc = _codes(query)
    if qc:
        lex = 0.6 * lex + 0.4 * (len(qc & _codes(text)) / len(qc))
    return lex


def search(company_id: int, query: str, top_k: int | None = None) -> list[dict]:
    """업체 지식 안에서만 검색 (업체 간 데이터 격리).
    하이브리드 점수 = vector_weight × 코사인 + (1 − vector_weight) × 키워드 점수.
    프로토타입은 파이썬 계산 — 본 개발은 pgvector(코사인) + pg_trgm(키워드) SQL 로 교체."""
    rc = config.get()["rag"]
    top_k = top_k or rc["top_k"]
    rows = db.all("""SELECT c.id, c.text, c.meta, c.embedding, d.title FROM knowledge_chunks c
                     JOIN knowledge_docs d ON d.id = c.doc_id WHERE c.company_id = ?""", (company_id,))
    if not rows:
        return []
    qv = ai.embed([query], company_id=company_id)[0]
    scored = []
    w = rc.get("vector_weight", 0.5)
    for r in rows:
        vec = _cos(qv, db.jload(r["embedding"], []))
        lex = lexical(query, r["text"])
        meta = db.jload(r["meta"], {})
        scored.append({"chunk_id": r["id"], "doc_title": r["title"], "score": round(w * vec + (1 - w) * lex, 3),
                       "vector": round(vec, 3), "keyword": round(lex, 3), "text": r["text"], "meta": meta})
    scored.sort(key=lambda x: x["score"], reverse=True)
    return [s for s in scored[:top_k] if s["score"] >= rc["min_score"]]
