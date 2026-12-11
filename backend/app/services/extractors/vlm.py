"""비전 모델(Qwen) PDF 추출: 페이지 이미지를 마크다운으로 옮기고, 제목 경로를 붙여 청크로 나눈다.

실험(app/experiments/vlm_md.py, report/2026-12-11-vlm-ingest-experiment.md) 결과를 운영 경로로 옮긴 것.

- 글자 PDF 쪽 : 페이지 이미지 + PDF 글자 데이터를 함께 준다 → 글자는 원문 그대로, 표·제목·순서는 이미지 기준
- 스캔 쪽     : 페이지 이미지만 준다 → 같은 쪽 OCR에 없는 단어를 '검토 필요'로 표시 (사람이 확인)
- 보호 장치   : 잘림·같은 줄 반복·한자/가나 섞임이면 온도를 올려 한 번 더, 그래도 실패하면 기존 추출(글자 데이터·OCR)로 대체
- 문서 구조   : 쪽마다 따로 옮겨 어긋난 제목 단계를 앞부분(목차) 기준으로 한 번에 맞춘다
- 청킹        : 제목 경로(장 > 절 > 항)를 청크 머리에 붙이고, 긴 표는 머리글 행을 반복하며 자른다

- 그림        : 쪽 이미지를 저장해 [그림: …] 이 든 청크에 연결한다 (상담 답변 근거에 그림으로 보임).
                벡터로 그린 그림·스캔본도 똑같이 보이도록, 그림을 하나씩 잘라 내지 않고 쪽 단위로 쓴다

옮긴 결과(쪽별 마크다운·검토 단어)는 kb/{업체}/extracted/{문서}_vlm.json 에 저장한다.
다시 색인하거나 검토 수정을 반영할 때는 이 파일을 읽어 청크만 다시 만든다 (비전 모델을 다시 부르지 않음).
"""
from __future__ import annotations

import difflib
import json
import logging
import re
import tempfile
import threading
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter
from typing import Any

from ... import config, db
from .. import ai
from .base import ExtractedItem
from .ocr import extract_image_text
from .pdf import _has_full_page_image, _looks_broken, extract_pdf

log = logging.getLogger(__name__)

PROMPT = """이 이미지는 제품 사용 설명서의 한 페이지다. 페이지 내용을 마크다운으로 원문 그대로 옮겨라.

규칙:
- 요약·의역·생략 금지. 보이는 글자를 한 글자도 바꾸지 말고 그대로 옮긴다. 숫자·단위·모델명·기호는 특히 정확히.
- 제목은 글자 크기와 위계에 맞춰 #, ##, ### 로 표시한다.
- 표는 마크다운 표로 옮긴다. 병합된 셀은 해당하는 모든 행에 같은 값을 채운다.
- 목록은 - 또는 1. 로, 들여쓴 보조 설명은 하위 목록으로.
- 2단 레이아웃이면 왼쪽 단을 끝까지 읽은 뒤 오른쪽 단을 읽는다.
- 그림·도식은 [그림: 무엇을 보여주는지 한 문장] 으로 쓴다. 그림 속 라벨은 의미 있을 때만 문장에 넣는다.
- 글자 대신 쓰인 버튼·경고 아이콘은 [아이콘: 이름] 으로 쓴다.
- 페이지 번호는 쓰지 않는다.
- 읽을 수 없는 글자는 [판독불가] 로 쓴다. 추측해서 채우지 않는다.
- 마크다운 본문만 출력한다. 앞뒤 설명이나 ``` 코드블록으로 감싸지 않는다."""

TEXT_HINT = """

[참고: 같은 페이지의 PDF 글자 데이터]
아래는 이 PDF 페이지에 들어 있는 글자 데이터다. 글자는 100% 정확하지만 줄 순서·표 구조·제목 위계는 섞여 있다.
- 본문 글자는 반드시 아래 글자 데이터의 표현을 그대로 쓴다. 단어를 바꾸거나 다듬지 않는다.
- 제목·표·목록·읽는 순서는 이미지를 보고 잡는다.
- 그림 속 글자처럼 글자 데이터에 없는 내용은 이미지에서 읽는다.
- 한국어 설명서이므로 한자·일본어 글자를 쓰지 않는다.

{text}"""

OUTLINE_PROMPT = """아래는 한 제품 설명서를 쪽마다 따로 마크다운으로 옮기면서 나온 제목 목록이다.
쪽마다 따로 옮겼기 때문에 같은 위계의 제목이 쪽마다 다른 단계(#, ##, ###)로 적혔을 수 있다.
설명서 앞부분(목차가 있으면 목차)을 참고해, 문서 전체에서 일관된 단계(1=장, 2=절, 3=항, 4=그 아래)를 정하라.
제목이 아닌 것(표 머리글, 모델명만 있는 줄, 경고/주의 같은 표시어)은 0으로 표시하라.

[설명서 앞부분]
{front}

[제목 목록] 번호|쪽|현재단계|제목
{items}

JSON 하나만 출력: {{"levels": {{"번호": 단계, ...}}}}"""

_FOREIGN = re.compile(r"[一-鿿぀-ヿ]")
_HANGUL_WORD = re.compile(r"[가-힣]{2,}")
_HEADING = re.compile(r"^(#{1,6})\s+(.*)")


def settings() -> dict:
    return config.get().get("pdf_vlm", {})


def enabled() -> bool:
    """auto = RunPod 프로필에서만 켠다 (로컬 CPU에서는 쪽당 수십 초~분이라 기존 경로를 쓴다)."""
    value = settings().get("enabled", "auto")
    if ai.mode() == "fake" or value is False:
        return False
    if value == "auto":
        return config.get()["model_profile"] == "runpod"
    return bool(value)


def extract_pdf_auto(path: Path, doc: dict) -> list[ExtractedItem]:
    return extract_pdf_vlm(path, doc) if enabled() else extract_pdf(path, doc)


# ---------------------------------------------------------------- 저장

def result_path(doc: dict) -> Path:
    return config.upload_dir() / "kb" / str(doc["company_id"]) / "extracted" / f"{doc['id']}_vlm.json"


def load_result(doc: dict) -> dict | None:
    path = result_path(doc)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def save_result(doc: dict, result: dict) -> None:
    path = result_path(doc)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


def _open_items(result: dict):
    """아직 결정하지 않은 검토 단어 (쪽, 단어). 표 머리글에만 있는 단어는 예전 결과에 들어 있어도 뺀다."""
    for p in result["pages"]:
        body = None
        for s in p.get("suspects", []):
            if s["status"] != "pending":
                continue
            body = _review_body(p.get("md", "")) if body is None else body
            if s["word"] in body:
                yield p, s, body


def pending_reviews(result: dict) -> int:
    return sum(1 for _ in _open_items(result))


# ---------------------------------------------------------------- ① 쪽 → 마크다운

def problem(md: str, finish: str | None) -> str | None:
    """보호 장치: 잘림(length)·같은 줄 15번 이상 반복(repeat)·한자/가나 섞임(foreign)."""
    if finish == "length":
        return "length"
    lines = [ln.strip() for ln in md.splitlines() if ln.strip()]
    if lines and Counter(lines).most_common(1)[0][1] >= 15:
        return "repeat"
    if _FOREIGN.search(md):
        return "foreign"
    return None


def _ask(prompt: str, png: Path, company_id: int, temperature: float = 0) -> tuple[str, str | None]:
    msg = ai.chat([{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": ai.image_data_url(png)}},
    ]}], company_id=company_id, tool_tag="knowledge_vlm", model=ai.cfg()["vision_model"], kind="vision",
        options={"temperature": temperature, "max_tokens": int(settings().get("max_tokens", 8192))})
    text = re.sub(r"^```(?:markdown)?\s*|\s*```$", "", (msg.get("content") or "").strip())
    return text, msg.get("finish_reason")


_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")


def _review_body(md: str) -> str:
    """검토 대조에 쓰는 본문. 그림·아이콘 설명(모델이 지어 쓴 문장)과 표 머리글 줄(모델이 붙인 '항목'·'내용' 같은
    범주 이름 — 원본에 없는 경우가 많음)은 뺀다."""
    lines = re.sub(r"\[(?:그림|아이콘)[^\]]*\]", " ", md).splitlines()
    keep = []
    for i, ln in enumerate(lines):
        if _TABLE_SEP.match(ln):
            continue
        if ln.lstrip().startswith("|") and i + 1 < len(lines) and _TABLE_SEP.match(lines[i + 1]):
            continue                                        # 머리글 줄 (바로 아래가 |---|)
        keep.append(ln)
    return "\n".join(keep)


def _plain(text: str) -> str:
    """사람이 읽을 문장으로: 마크다운 표·제목·굵게 기호를 지운다."""
    text = re.sub(r"<br\s*/?>", " ", text)
    text = re.sub(r"\s*\|\s*", " · ", text).strip(" ·")
    text = re.sub(r"^#+\s*|\*\*|__|^[-*]\s+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def context_of(body: str, word: str, width: int = 50) -> str:
    """단어가 든 줄에서 단어 앞뒤 width 자만 (긴 표 줄은 단어가 잘려 안 보이는 일이 있었다)."""
    line = next((ln for ln in body.splitlines() if word in ln), "")
    text = _plain(line)
    at = text.find(word)
    if at < 0:
        return text[:width * 2]
    start, end = max(0, at - width), min(len(text), at + len(word) + width)
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


def suspects(md: str, ocr_text: str) -> list[dict]:
    """옮긴 결과의 단어 중 같은 쪽 OCR에 없는 것. 실험에서 실제 오류를 모두 잡았다 (표시된 단어의 약 절반은 OCR 쪽 오류)."""
    body = _review_body(md)
    ocr_flat = re.sub(r"\s+", "", unicodedata.normalize("NFKC", ocr_text))
    ocr_words = sorted(set(_HANGUL_WORD.findall(ocr_text)))
    out, seen = [], set()
    for token in re.findall(r"\S+", body):
        for word in _HANGUL_WORD.findall(token) + _FOREIGN.findall(token):
            if word in seen or word in ocr_flat:
                continue
            seen.add(word)
            near = difflib.get_close_matches(word, ocr_words, n=1, cutoff=0.4)
            out.append({"word": word, "ocr": near[0] if near else "", "context": context_of(body, word),
                        "status": "pending"})
    return out


def _page_layer(page, expect_korean: bool) -> str:
    """믿을 수 있는 PDF 글자 데이터. 없거나 깨졌거나 통째 스캔이면 빈 문자열."""
    text = page.get_text(sort=True).strip()
    if not text or _looks_broken(text, expect_korean):
        return ""
    if _has_full_page_image(page) and len(text) < 30:
        return ""
    return text


def _render(path: Path, page_no: int, dpi: int, dest: Path) -> Path:
    import pymupdf
    with pymupdf.open(path) as pdf:     # 쪽마다 따로 연다 — pymupdf 문서 객체는 스레드 간에 공유하지 않는다
        pdf[page_no - 1].get_pixmap(dpi=dpi, alpha=False).save(dest)
    return dest


def transcribe_page(path: Path, page_no: int, layer: str, doc: dict) -> dict:
    dpi = int(settings().get("dpi", 150))
    t0 = perf_counter()
    retries: list[str] = []
    with tempfile.TemporaryDirectory(prefix="voc-vlm-") as tmp:
        png = _render(path, page_no, dpi, Path(tmp) / "p.png")
        prompt = PROMPT + (TEXT_HINT.format(text=layer) if layer else "")
        md, bad = "", "error"
        for temperature in (0, 0.3):            # 한 번 다시 (온도를 조금 올려 같은 반복을 피함)
            try:
                md, finish = _ask(prompt, png, doc["company_id"], temperature)
                bad = problem(md, finish)
            except ai.AIError as exc:
                log.warning("VLM doc=%s page=%d 실패: %s", doc["id"], page_no, exc)
                bad = "error"
            if not bad:
                break
            retries.append(bad)
        ocr_text = ""
        if not layer:                           # 스캔 쪽: OCR은 대조용(실패해도 등록은 계속) 또는 대체용
            try:
                ocr_text = extract_image_text(png)
            except Exception as exc:  # noqa: BLE001
                log.warning("OCR doc=%s page=%d 실패: %s", doc["id"], page_no, exc)
    if bad:
        # 비전 모델이 끝내 실패한 쪽은 기존 방식 결과로 대체한다 (한 쪽 때문에 문서 전체를 실패시키지 않음)
        source, md, found = "fallback", layer or ocr_text, []
    else:
        source = "vlm_text" if layer else "vlm_image"
        found = suspects(md, ocr_text) if ocr_text else []
    log.info("VLM doc=%s page=%d source=%s retries=%s suspects=%d %.1fs",
             doc["id"], page_no, source, retries, len(found), perf_counter() - t0)
    return {"page": page_no, "md": md, "source": source, "retries": retries, "suspects": found}


# ---------------------------------------------------------------- ② 문서 구조: 제목 단계 맞추기

def headings(pages: list[dict]) -> list[dict]:
    items = []
    for p in pages:
        for ln, line in enumerate(p["md"].splitlines()):
            m = _HEADING.match(line)
            if m:
                items.append({"id": len(items), "page": p["page"], "line": ln,
                              "level": len(m.group(1)), "text": m.group(2).strip()})
    return items


def apply_levels(pages: list[dict], items: list[dict], levels: dict[str, Any]) -> None:
    """제목 줄의 # 개수를 새 단계로 바꾼다. 0(제목 아님)은 # 를 떼어 본문으로 둔다."""
    by_page: dict[int, dict[int, int]] = {}
    for h in items:
        try:
            level = int(levels.get(str(h["id"]), h["level"]))
        except (TypeError, ValueError):
            level = h["level"]
        by_page.setdefault(h["page"], {})[h["line"]] = max(0, min(level, 6))
    for p in pages:
        changes = by_page.get(p["page"])
        if not changes:
            continue
        lines = p["md"].splitlines()
        for ln, level in changes.items():
            text = _HEADING.match(lines[ln]).group(2).strip()
            lines[ln] = f"{'#' * level} {text}" if level else text
        p["md"] = "\n".join(lines)


def normalize_outline(pages: list[dict], company_id: int) -> None:
    items = headings(pages)
    if len(items) < 2:
        return
    front = "\n\n".join(p["md"] for p in pages[:4])[:8000]
    prompt = OUTLINE_PROMPT.format(front=front, items="\n".join(
        f"{h['id']}|{h['page']}|{h['level']}|{h['text']}" for h in items))
    try:
        msg = ai.chat([{"role": "user", "content": prompt}], company_id=company_id, tool_tag="knowledge_outline",
                      options={"temperature": 0, "max_tokens": 8192})
        match = re.search(r"\{.*\}", msg.get("content") or "", flags=re.S)
        levels = json.loads(match.group(0))["levels"] if match else {}
    except (ai.AIError, ValueError, KeyError, TypeError) as exc:
        log.warning("제목 단계 맞추기 실패 — 쪽별 단계를 그대로 씀: %s", exc)
        return
    if isinstance(levels, dict):
        apply_levels(pages, items, levels)


# ---------------------------------------------------------------- ③ 청크 재료 만들기

def _clean(text: str) -> str:
    text = re.sub(r"\\(?=[!-/:-@\[-`{-~])", "", text)    # 마크다운 이스케이프(\* \~ \| 등)
    return re.sub(r"\*\*|__", "", text).replace("<br>", " ")   # 굵게·표 안 줄바꿈은 검색에 쓸모없다


def table_pieces(lines: list[str], size: int) -> list[str]:
    """긴 표는 행 단위로 나누고 조각마다 머리글 행(머리글 + 구분선)을 다시 붙인다."""
    text = "\n".join(lines)
    if len(text) <= size or len(lines) <= 3:
        return [text]
    head, rows = lines[:2], lines[2:]
    out, cur = [], []
    for row in rows:
        if cur and len("\n".join(head + cur + [row])) > size:
            out.append("\n".join(head + cur))
            cur = []
        cur.append(row)
    if cur:
        out.append("\n".join(head + cur))
    return out


def sections(pages: list[dict]) -> list[dict]:
    """제목으로 문서를 나눈다. {path: [장, 절, …], page: 시작 쪽, lines: [...], line_pages: 줄마다 쪽}"""
    path: list[str] = []
    out: list[dict] = []
    cur: dict = {"path": [], "page": pages[0]["page"] if pages else 1, "lines": [], "line_pages": []}
    for p in pages:
        for line in p["md"].splitlines():
            m = _HEADING.match(line)
            if m:
                out.append(cur)
                level = len(m.group(1))
                path = path[:level - 1] + [""] * max(0, level - 1 - len(path)) + [m.group(2).strip()]
                cur = {"path": [x for x in path if x], "page": p["page"], "lines": [], "line_pages": []}
            else:
                if not cur["lines"] and not line.strip():
                    continue
                cur["lines"].append(line)
                cur["line_pages"].append(p["page"])
    out.append(cur)
    return [s for s in out if "".join(s["lines"]).strip()]


def build_items(pages: list[dict], doc: dict) -> list[ExtractedItem]:
    """글 블록은 운영 청킹(rag.chunk_text)에 맡기고, 표 블록은 머리글을 반복하며 직접 자른다.
    [그림: …] 이 든 블록에는 그 그림이 있는 쪽 이미지를 meta.image 로 붙인다
    (rag._pieces 가 잘린 조각 중 그림 설명이 든 조각에만 남긴다)."""
    size = config.get()["rag"]["chunk_chars"]
    page_images = {p["page"]: p.get("image") for p in pages}
    items: list[ExtractedItem] = []
    for s in sections(pages):
        section = " > ".join(s["path"])
        meta = {"page": s["page"], "source": "vlm", **({"section": section} if section else {})}
        blocks: list[tuple[bool, list[str], list[int]]] = []
        for line, page in zip(s["lines"], s["line_pages"], strict=True):
            line = _clean(line)
            is_table = line.lstrip().startswith("|")
            if blocks and blocks[-1][0] == is_table:
                blocks[-1][1].append(line)
                blocks[-1][2].append(page)
            else:
                blocks.append((is_table, [line], [page]))
        for is_table, lines, line_pages in blocks:
            text = "\n".join(lines).strip()
            if not text:
                continue
            figure_page = next((pg for ln, pg in zip(lines, line_pages, strict=True) if "[그림:" in ln), None)
            image = page_images.get(figure_page) if figure_page else None
            block_meta = {**meta, **({"image": image} if image else {})}
            if not is_table:
                items.append(ExtractedItem(text, {**block_meta, "type": "text"}))
                continue
            prefix = f"{doc['title']} (p.{s['page']})" + (f" > {section}" if section else "")
            for piece in table_pieces([ln.strip() for ln in lines if ln.strip()], size):
                items.append(ExtractedItem(f"{prefix}\n{piece}", {**block_meta, "type": "table"},
                                           chunk_type="table", chunkable=False))
    return items


# ---------------------------------------------------------------- 전체

def _progress(doc: dict, text: str | None) -> None:
    db.update("knowledge_docs", doc["id"], {"progress": text})


def transcribe(path: Path, doc: dict) -> dict:
    import pymupdf

    expect_korean = bool(re.search(r"[가-힣]", unicodedata.normalize("NFC", doc["title"] or "")))
    with pymupdf.open(path) as pdf:
        layers = [_page_layer(page, expect_korean) for page in pdf]
    total, done, lock = len(layers), [0], threading.Lock()
    _progress(doc, f"0/{total}쪽")

    def one(page_no: int) -> dict:
        result = transcribe_page(path, page_no, layers[page_no - 1], doc)
        with lock:
            done[0] += 1
            _progress(doc, f"{done[0]}/{total}쪽")
        return result

    t0 = perf_counter()
    with ThreadPoolExecutor(max_workers=max(1, int(settings().get("workers", 4)))) as pool:
        pages = list(pool.map(one, range(1, total + 1)))
    _progress(doc, "문서 구조 정리 중")
    normalize_outline(pages, doc["company_id"])
    log.info("VLM doc=%s pages=%d %.0fs (쪽당 %.1fs)", doc["id"], total, perf_counter() - t0,
             (perf_counter() - t0) / max(total, 1))
    return {"version": 1, "pages": pages}


def _page_images(path: Path, doc: dict, result: dict) -> bool:
    """쪽 이미지를 저장한다 (110dpi). 그림이 든 청크의 근거 그림, 검토 창의 원본 비교에 쓴다.
    이미 있으면 건너뛴다 — 예전 결과 파일로 재색인할 때 빠진 쪽만 채운다. 바뀐 게 있으면 True."""
    changed = False
    for p in result["pages"]:
        if p.get("image") and (config.upload_dir() / p["image"]).is_file():
            continue
        relative = Path("kb") / str(doc["company_id"]) / "extracted" / f"{doc['id']}_page{p['page']}.png"
        target = config.upload_dir() / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        _render(path, p["page"], 110, target)
        p["image"] = relative.as_posix()
        changed = True
    return changed


def extract_pdf_vlm(path: Path, doc: dict) -> list[ExtractedItem]:
    result = load_result(doc)
    fresh = result is None
    if fresh:
        result = transcribe(path, doc)
    if _page_images(path, doc, result) or fresh:
        save_result(doc, result)
    _progress(doc, "청크·임베딩 중")
    items = build_items(result["pages"], doc)
    db.update("knowledge_docs", doc["id"], {"review_count": pending_reviews(result)})
    return items


def apply_review(doc: dict, decisions: list[dict]) -> int:
    """검토 결과 반영. decisions: [{page, word, fix}] — fix 가 비어 있으면 '맞음(그대로 둠)'.
    고친 단어는 그 쪽 마크다운에서 모두 바꾼다. 남은 검토 건수를 돌려준다."""
    result = load_result(doc)
    if result is None:
        raise ValueError("이 문서는 비전 모델로 등록한 결과가 없습니다.")
    pages = {p["page"]: p for p in result["pages"]}
    for d in decisions:
        page = pages.get(int(d.get("page", 0)))
        if not page:
            continue
        word, fix = str(d.get("word") or ""), str(d.get("fix") or "").strip()
        for s in page.get("suspects", []):
            if s["word"] != word or s["status"] != "pending":
                continue
            if fix and fix != word:
                page["md"] = page["md"].replace(word, fix)
                s.update(status="fixed", fix=fix)
            else:
                s["status"] = "kept"
            s.pop("draft", None)
            s.pop("seen", None)
    save_result(doc, result)
    return pending_reviews(result)


def save_draft(doc: dict, items: list[dict]) -> int:
    """검토 중간 저장: 고쳐 쓴 값(draft)과 본 쪽(seen)만 기록한다. 마크다운·청크는 바꾸지 않는다.
    items: [{page, word, fix, seen}]. 저장한 건수를 돌려준다."""
    result = load_result(doc)
    if result is None:
        raise ValueError("이 문서는 비전 모델로 등록한 결과가 없습니다.")
    want = {(int(i.get("page", 0)), str(i.get("word") or "")): i for i in items}
    n = 0
    for p in result["pages"]:
        for s in p.get("suspects", []):
            i = want.get((p["page"], s["word"]))
            if i is None or s["status"] != "pending":
                continue
            s["draft"] = str(i.get("fix") or "")
            s["seen"] = bool(i.get("seen"))
            n += 1
    save_result(doc, result)
    return n


def review_list(doc: dict) -> list[dict]:
    result = load_result(doc) or {"pages": []}
    return [{**s, "page": p["page"], "image": p.get("image"), "context": context_of(body, s["word"]),
             "draft": s.get("draft", ""), "seen": bool(s.get("seen"))}
            for p, s, body in _open_items(result)]


def stored_files(doc: dict) -> list[str]:
    """문서 삭제 때 함께 지울 파일 (업로드 폴더 기준 상대 경로)."""
    result = load_result(doc)
    files = [p["image"] for p in (result or {}).get("pages", []) if p.get("image")]
    path = result_path(doc)
    if path.is_file():
        files.append(path.relative_to(config.upload_dir()).as_posix())
    return files
