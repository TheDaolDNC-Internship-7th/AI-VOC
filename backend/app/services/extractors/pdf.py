from __future__ import annotations

import hashlib
import re
import tempfile
import unicodedata
from pathlib import Path

from ... import config
from .. import ai
from ... import db
from .base import ExtractedItem
from .ocr import extract_image_text


def _looks_broken(text: str, expect_korean: bool) -> bool:
    compact = re.sub(r"\s+", "", text)
    if not compact:
        return False
    if "\ufffd" in text:
        return True
    # 완성형 음절만 한글로 센다. 깨진 CMap 은 옛한글 자모(U+1100~11FF, 예: ᅕ)를 자주 만들어 내서
    # 자모까지 세면 깨진 페이지가 "한글이 있다"고 판단돼 OCR 을 건너뛴다.
    hangul = sum("\uac00" <= ch <= "\ud7a3" for ch in compact)
    non_ascii = sum(ord(ch) > 127 for ch in compact)
    odd = sum(unicodedata.category(ch)[0] in {"S", "C"} for ch in compact)
    if expect_korean and len(compact) >= 24 and hangul < 2 and non_ascii / len(compact) > 0.08:
        return True
    if len(compact) >= 24:
        # 깨진 ToUnicode/CMap 은 엉뚱한 문자권(바탁·텔루구·옛한글 자모 등) 글자를 쏟아낸다.
        # 제목으로 언어를 알 수 없어도 잡히도록 expect_korean 과 무관하게 검사한다.
        unrelated_letters = sum(
            ch.isalpha()
            and not ("\uac00" <= ch <= "\ud7a3"
                     or "\u3130" <= ch <= "\u318f" or "A" <= ch <= "Z" or "a" <= ch <= "z"
                     or "\u3400" <= ch <= "\u9fff" or "\uf900" <= ch <= "\ufaff"
                     or "\u3040" <= ch <= "\u30ff")
            for ch in compact
        )
        letter_count = sum(ch.isalpha() for ch in compact)
        if unrelated_letters >= 8 and unrelated_letters / max(letter_count, 1) > 0.18:
            return True
    return len(compact) >= 80 and hangul < 2 and non_ascii / len(compact) > 0.08 and odd / len(compact) > 0.06


def _blocks_text(page, textpage=None, exclude_rects=()) -> str:
    import pymupdf

    layout = page.get_text("dict", textpage=textpage, sort=True) if textpage else page.get_text("dict", sort=True)
    blocks = [block for block in layout.get("blocks", []) if block.get("type", 0) == 0]
    sizes = sorted(span.get("size", 0) for block in blocks for line in block.get("lines", [])
                   for span in line.get("spans", []) if span.get("text", "").strip())
    median_size = sizes[len(sizes) // 2] if sizes else 0
    output: list[str] = []
    for block in blocks:
        x0, y0, x1, y1 = block.get("bbox", (0, 0, 0, 0))
        center = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
        if any(rect.contains(center) for rect in exclude_rects):
            continue
        lines: list[str] = []
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            value = "".join(span.get("text", "") for span in spans).strip()
            if not value:
                continue
            largest = max((span.get("size", 0) for span in spans), default=0)
            if len(value) < 120 and median_size and largest >= median_size * 1.22:
                value = f"## {value}"
            lines.append(value)
        if lines:
            output.append("\n".join(lines))
    return "\n\n".join(output)


def _table_texts(page) -> tuple[list, list[tuple[str, int]]]:
    try:
        tables = page.find_tables().tables
    except Exception:  # noqa: BLE001 — ordinary pages often have no detectable tables.
        return [], []
    limit = config.get()["rag"]["chunk_chars"]
    pieces: list[tuple[str, int]] = []
    for table_index, table in enumerate(tables, start=1):
        matrix = table.extract() or []
        matrix = [[str(cell or "").strip().replace("\n", " ") for cell in row] for row in matrix]
        matrix = [row for row in matrix if any(row)]
        if len(matrix) < 2:
            continue
        headers = matrix[0]
        header_line = " | ".join(h or f"열{i + 1}" for i, h in enumerate(headers))
        current = header_line
        for row in matrix[1:]:
            values = []
            for i, value in enumerate(row):
                if value:
                    header = headers[i] if i < len(headers) and headers[i] else f"열{i + 1}"
                    values.append(f"{header}: {value}")
            if not values:
                continue
            line = " | ".join(values)
            if len(current) + len(line) + 1 > limit:
                pieces.append((current, table_index))
                current = f"{header_line}\n{line}"
            else:
                current += f"\n{line}"
        if current.strip() != header_line or len(matrix) == 1:
            pieces.append((current, table_index))
    return tables, pieces


def _has_full_page_image(page) -> bool:
    for image_info in page.get_images(full=True):
        xref = image_info[0]
        if not xref:
            continue
        if any(rect.get_area() > page.rect.get_area() * 0.65 for rect in page.get_image_rects(xref)):
            return True
    return False


def _page_text(page, expect_korean: bool, table_rects, figure_rects, page_no: int) -> tuple[str, bool]:
    import pymupdf

    text = _blocks_text(page, exclude_rects=table_rects)
    broken = _looks_broken(text, expect_korean)
    full_scan = _has_full_page_image(page)
    # 정상적인 PDF 텍스트는 그대로 사용하고, 텍스트가 없거나 인코딩이 깨진 경우에만 페이지 OCR.
    needs_ocr = broken or not text.strip() or (full_scan and len(text.strip()) < 30)
    if not needs_ocr:
        return text, False

    ocr_cfg = config.get().get("pdf_ocr", {})
    if not ocr_cfg.get("enabled", True):
        if broken:
            raise ValueError("PDF 텍스트 추출 결과가 깨져 있습니다. pdf_ocr.enabled 설정을 확인하세요.")
        return text, False

    dpi = max(120, min(int(ocr_cfg.get("dpi", 180)), 300))
    scale = dpi / 72
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    # PDF에 별도 삽입된 그림 영역의 버튼·숫자 라벨은 본문 OCR 검색어에서 제외한다.
    excluded_pixels = tuple((r.x0 * scale, r.y0 * scale, r.x1 * scale, r.y1 * scale)
                            for r in figure_rects if r.get_area() < page.rect.get_area() * 0.65)
    try:
        with tempfile.TemporaryDirectory(prefix="voc-pdf-ocr-") as temp_dir:
            image_path = Path(temp_dir) / f"page-{page_no}.png"
            pixmap.save(image_path)
            ocr_text = extract_image_text(image_path, excluded_pixels)
    except Exception as exc:  # noqa: BLE001 — include OCR setup/model errors in the document status.
        raise RuntimeError(f"{page_no}쪽 한국어 OCR 실패: {exc}") from exc

    if ocr_text.strip() and not _looks_broken(ocr_text, expect_korean):
        return ocr_text, True
    if not text.strip() and not ocr_text.strip():
        # Empty or decorative pages should not prevent the remaining PDF pages from indexing.
        return "", True
    if text.strip() and not broken:
        return text, False
    raise ValueError(f"{page_no}쪽에서 읽을 수 있는 텍스트를 추출하지 못했습니다. 스캔 품질을 확인하세요.")


def _image_items(pdf, page, page_no: int, doc: dict, seen: set[str]) -> list[ExtractedItem]:
    import pymupdf

    items: list[ExtractedItem] = []
    upload_root = config.upload_dir()
    for image_no, image_info in enumerate(page.get_images(full=True), start=1):
        xref = image_info[0]
        if not xref:
            continue
        try:
            source = pdf.extract_image(xref)
            if source.get("width", 0) < 100 or source.get("height", 0) < 80:
                continue
            digest = hashlib.sha1(source["image"]).hexdigest()
            if digest in seen:
                continue
            rects = page.get_image_rects(xref)
            if not rects:
                continue
            rect = rects[0]
            if rect.get_area() > page.rect.get_area() * 0.65:
                # Full-page scans are rejected by _page_text instead of becoming image knowledge chunks.
                continue
            seen.add(digest)
            relative = Path("kb") / str(doc["company_id"]) / "extracted" / f"{doc['id']}_p{page_no}_i{image_no}.png"
            target = upload_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=rect, alpha=False)
            if pixmap.width < 80 or pixmap.height < 60:
                continue
            pixmap.save(target)
            image_key = relative.as_posix()
            old_chunk = db.one("SELECT meta FROM knowledge_chunks WHERE doc_id = ? AND meta->>'image' = ? LIMIT 1",
                               (doc["id"], image_key))
            old_meta = db.jload(old_chunk["meta"], {}) if old_chunk else {}
            caption = old_meta.get("caption", "")
            if not caption and config.get().get("pdf_images", {}).get("caption", True):
                try:
                    caption = ai.describe_image(
                        target, "이 그림의 제품·부품·상황을 1~2문장으로 설명하세요. "
                                "버튼 이름, 숫자, 작은 라벨 등 그림 속 글자를 그대로 나열하지 마세요.",
                        company_id=doc["company_id"],
                    )
                except ai.AIError:
                    caption = ""
            content = f"{doc['title']} (p.{page_no}) 이미지 설명\n{caption or 'PDF 안의 이미지'}"
            items.append(ExtractedItem(content, {"type": "image", "image": image_key,
                                                  "caption": caption, "page": page_no},
                                       chunk_type="image", chunkable=False))
        except Exception:  # noqa: BLE001 — one unsupported figure must not block document text extraction.
            continue
    return items


def extract_pdf(path: Path, doc: dict) -> list[ExtractedItem]:
    import pymupdf

    items: list[ExtractedItem] = []
    seen_images: set[str] = set()
    expect_korean = bool(re.search(r"[가-힣]", unicodedata.normalize("NFC", doc["title"] or "")))
    with pymupdf.open(path) as pdf:
        for page_no, page in enumerate(pdf, start=1):
            tables, table_pieces = _table_texts(page)
            table_rects = [pymupdf.Rect(table.bbox) for table in tables]
            figure_rects = []
            for image_info in page.get_images(full=True):
                xref = image_info[0]
                if xref:
                    figure_rects.extend(rect for rect in page.get_image_rects(xref)
                                        if rect.get_area() >= page.rect.get_area() * 0.003)
            text, was_ocr = _page_text(page, expect_korean, table_rects, figure_rects, page_no)
            if text.strip():
                items.append(ExtractedItem(text, {"type": "text", "page": page_no,
                                                  "source": "ocr" if was_ocr else "pdf_text"}))
            if not was_ocr:
                for table_text, table_index in table_pieces:
                    items.append(ExtractedItem(table_text, {"type": "table", "page": page_no,
                                                            "table": table_index}, chunk_type="table"))
            items.extend(_image_items(pdf, page, page_no, doc, seen_images))
    return items
