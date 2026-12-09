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
