from __future__ import annotations

import hashlib
import json
import logging
import re
import tempfile
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from ... import config, db
from .. import ai
from .base import ExtractedItem
from .ocr import extract_image_text


@dataclass
class PageTimings:
    vision_s: float = 0.0
    ocr_s: float = 0.0

    def describe_image(self, *args, **kwargs):
        start = perf_counter()
        try:
            return ai.describe_image(*args, **kwargs)
        finally:
            self.vision_s += perf_counter() - start

    def read_text(self, *args):
        start = perf_counter()
        try:
            return extract_image_text(*args)
        finally:
            self.ocr_s += perf_counter() - start


@contextmanager
def _page_timings(doc_id, page_no):
    times = PageTimings()
    start = perf_counter()
    try:
        yield times
    finally:
        logging.getLogger(__name__).info(
            "PDF doc=%s page=%d profile=%s ocr_s=%.2f vision_s=%.2f total_s=%.2f",
            doc_id, page_no, config.get()["model_profile"],
            times.ocr_s, times.vision_s, perf_counter() - start,
        )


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
    """표를 찾고, 비전 설명이 불가능할 때 쓸 열 구조 요약만 만든다."""
    try:
        tables = page.find_tables().tables
    except Exception:  # noqa: BLE001 — ordinary pages often have no detectable tables.
        return [], []
    pieces: list[tuple[str, int]] = []
    for table_index, table in enumerate(tables, start=1):
        matrix = table.extract() or []
        matrix = [[str(cell or "").strip().replace("\n", " ") for cell in row] for row in matrix]
        matrix = [row for row in matrix if any(row)]
        if not matrix:
            continue
        headers = [cell for cell in matrix[0] if cell]
        if headers:
            pieces.append(("표의 열 구분: " + " / ".join(headers[:12])
                           + ". 각 행은 해당 항목의 세부 정보를 담고 있습니다.", table_index))
        else:
            pieces.append(("문서에 포함된 표 영역입니다. 표 이미지에서 항목 구성을 확인하세요.", table_index))
    return tables, pieces


def _vision_regions(image_path: Path, doc: dict, times: PageTimings) -> list[dict]:
    """스캔 페이지에서 표·그림 영역의 위치와 의미만 비전 모델로 찾는다."""
    layout_cfg = config.get().get("pdf_layout", {})
    if not layout_cfg.get("enabled", True) or ai.mode() == "fake":
        return []
    prompt = """이 한국어 매뉴얼 페이지의 레이아웃을 분석하세요.
본문 문단은 결과에 넣지 말고, 표와 그림/도식 영역만 찾으세요.
표나 그림 안의 글자를 전사하지 마세요. 각 영역이 무엇을 설명하는지 의미를 1~2문장으로 요약하세요.
영역의 bounding box는 이미지 전체 기준 0~1000 정규화 좌표 [x0,y0,x1,y1]로 반환하고,
표·그림만 타이트하게 감싸세요. 본문 글자를 영역에 포함하지 마세요.
JSON 하나만 반환: {"regions":[{"type":"table|figure","bbox":[0,0,1000,1000],"title":"짧은 제목","description":"의미 설명"}]}
표나 그림이 없으면 regions는 빈 배열입니다."""
    try:
        raw = times.describe_image(image_path, prompt, company_id=doc["company_id"])
        match = re.search(r"\{.*\}", raw, flags=re.S)
        parsed = json.loads(match.group(0)) if match else {}
    except Exception:  # noqa: BLE001 — 레이아웃 판별 실패 시 본문 OCR은 계속한다.
        return []
    regions = parsed.get("regions") if isinstance(parsed, dict) else None
    if not isinstance(regions, list):
        return []
    valid = []
    limit = max(1, int(layout_cfg.get("max_regions_per_page", 12)))
    for region in regions[:limit]:
        if not isinstance(region, dict):
            continue
        kind = str(region.get("type") or "").lower()
        if kind in ("diagram", "image", "illustration"):
            kind = "figure"
        if kind not in ("table", "figure"):
            continue
        bbox = region.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4:
            continue
        try:
            x0, y0, x1, y1 = [max(0.0, min(1000.0, float(v))) for v in bbox]
        except (TypeError, ValueError):
            continue
        if x1 - x0 < 20 or y1 - y0 < 20:
            continue
        description = str(region.get("description") or "").strip()[:800]
        if description:
            valid.append({"type": kind, "bbox": (x0, y0, x1, y1),
                          "title": str(region.get("title") or "").strip()[:120],
                          "description": description})
    return valid


def _region_item(page, doc: dict, page_no: int, index: int, kind: str,
                 bbox: tuple[float, float, float, float], title: str, description: str) -> ExtractedItem | None:
    import pymupdf

    x0, y0, x1, y1 = bbox
    rect = pymupdf.Rect(x0, y0, x1, y1) & page.rect
    if rect.is_empty or rect.width < 10 or rect.height < 10:
        return None
    relative = Path("kb") / str(doc["company_id"]) / "extracted" / f"{doc['id']}_p{page_no}_r{index}.png"
    target = config.upload_dir() / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=rect, alpha=False).save(target)
    except Exception:  # noqa: BLE001
        return None
    label = "표" if kind == "table" else "그림"
    heading = title or f"PDF {label}"
    text = f"{doc['title']} (p.{page_no}) {heading}의 의미\n{description}"
    return ExtractedItem(text, {"type": kind, "image": relative.as_posix(), "caption": description,
                                "page": page_no, "region_title": title, "bbox": list(bbox)},
                         chunk_type=kind, chunkable=False)


def _describe_table(page, table, doc: dict, page_no: int, table_index: int, times: PageTimings) -> ExtractedItem | None:
    """표 셀을 청크로 복사하지 않고 표의 용도와 구성을 요약한다."""
    if not config.get().get("pdf_layout", {}).get("enabled", True) or ai.mode() == "fake":
        return None
    import pymupdf

    rect = pymupdf.Rect(table.bbox) & page.rect
    if rect.is_empty:
        return None
    prompt = """이 매뉴얼 표를 의미 중심으로 설명하세요.
표 안의 셀 내용을 줄줄이 전사하거나 행별 값을 나열하지 마세요.
표가 어떤 주제/목적의 표인지, 열들이 어떤 정보를 구분하는지 한국어로 1~2문장만 설명하세요."""
    try:
        with tempfile.TemporaryDirectory(prefix="voc-table-caption-") as temp_dir:
            image_path = Path(temp_dir) / "table.png"
            page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=rect, alpha=False).save(image_path)
            caption = times.describe_image(image_path, prompt, company_id=doc["company_id"]).strip()
    except Exception:  # noqa: BLE001 — 실패하면 열 구조만 담은 짧은 요약으로 대체한다.
        return None
    if not caption or caption.startswith("[가짜 비전 모델]"):
        return None
    bounds = (rect.x0, rect.y0, rect.x1, rect.y1)
    item = _region_item(page, doc, page_no, table_index, "table", bounds, "표", caption)
    if item:
        item.meta["table"] = table_index
    return item


def _has_full_page_image(page) -> bool:
    for image_info in page.get_images(full=True):
        xref = image_info[0]
        if not xref:
            continue
        if any(rect.get_area() > page.rect.get_area() * 0.65 for rect in page.get_image_rects(xref)):
            return True
    return False


def _page_text(page, expect_korean: bool, table_rects, figure_rects, page_no: int,
               doc: dict, times: PageTimings) -> tuple[str, bool, list[ExtractedItem]]:
    import pymupdf

    text = _blocks_text(page, exclude_rects=table_rects)
    broken = _looks_broken(text, expect_korean)
    full_scan = _has_full_page_image(page)
    # 정상적인 PDF 텍스트는 그대로 사용하고, 텍스트가 없거나 인코딩이 깨진 경우에만 페이지 OCR.
    needs_ocr = broken or not text.strip() or (full_scan and len(text.strip()) < 30)
    if not needs_ocr:
        return text, False, []

    ocr_cfg = config.get().get("pdf_ocr", {})
    if not ocr_cfg.get("enabled", True):
        if broken:
            raise ValueError("PDF 텍스트 추출 결과가 깨져 있습니다. pdf_ocr.enabled 설정을 확인하세요.")
        return text, False, []

    dpi = max(120, min(int(ocr_cfg.get("dpi", 180)), 300))
    scale = dpi / 72
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    region_items: list[ExtractedItem] = []
    try:
        with tempfile.TemporaryDirectory(prefix="voc-pdf-ocr-") as temp_dir:
            image_path = Path(temp_dir) / f"page-{page_no}.png"
            pixmap.save(image_path)
            regions = _vision_regions(image_path, doc, times)
            # 기존 PDF 삽입 그림과 새로 찾은 표·도식의 내부 텍스트는 본문 OCR에서 제외한다.
            excluded_pixels = [(r.x0 * scale, r.y0 * scale, r.x1 * scale, r.y1 * scale)
                               for r in figure_rects if r.get_area() < page.rect.get_area() * 0.65]
            for region in regions:
                x0, y0, x1, y1 = region["bbox"]
                excluded_pixels.append((x0 * pixmap.width / 1000, y0 * pixmap.height / 1000,
                                        x1 * pixmap.width / 1000, y1 * pixmap.height / 1000))
                bounds = (page.rect.x0 + x0 * page.rect.width / 1000,
                          page.rect.y0 + y0 * page.rect.height / 1000,
                          page.rect.x0 + x1 * page.rect.width / 1000,
                          page.rect.y0 + y1 * page.rect.height / 1000)
                item = _region_item(page, doc, page_no, len(region_items) + 1, region["type"],
                                    bounds, region["title"], region["description"])
                if item:
                    region_items.append(item)
            ocr_text = times.read_text(image_path, excluded_pixels)
    except Exception as exc:  # noqa: BLE001 — include OCR setup/model errors in the document status.
        raise RuntimeError(f"{page_no}쪽 한국어 OCR 실패: {exc}") from exc

    if ocr_text.strip() and not _looks_broken(ocr_text, expect_korean):
        return ocr_text, True, region_items
    if not text.strip() and not ocr_text.strip():
        # Empty or decorative pages should not prevent the remaining PDF pages from indexing.
        return "", True, region_items
    if text.strip() and not broken:
        return text, False, region_items
    raise ValueError(f"{page_no}쪽에서 읽을 수 있는 텍스트를 추출하지 못했습니다. 스캔 품질을 확인하세요.")


def _image_items(pdf, page, page_no: int, doc: dict, seen: set[str], times: PageTimings) -> list[ExtractedItem]:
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
                    caption = times.describe_image(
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
            with _page_timings(doc["id"], page_no) as times:
                tables, table_pieces = _table_texts(page)
                table_rects = [pymupdf.Rect(table.bbox) for table in tables]
                figure_rects = []
                for image_info in page.get_images(full=True):
                    xref = image_info[0]
                    if xref:
                        figure_rects.extend(rect for rect in page.get_image_rects(xref)
                                            if rect.get_area() >= page.rect.get_area() * 0.003)
                text, was_ocr, visual_items = _page_text(page, expect_korean, table_rects, figure_rects,
                                                         page_no, doc, times)
                if text.strip():
                    items.append(ExtractedItem(text, {"type": "text", "page": page_no,
                                                      "source": "ocr" if was_ocr else "pdf_text"}))
                items.extend(visual_items)
                if not was_ocr:
                    described_tables = set()
                    for table_index, table in enumerate(tables, start=1):
                        described = _describe_table(page, table, doc, page_no, table_index, times)
                        if described:
                            items.append(described)
                            described_tables.add(table_index)
                    for table_text, table_index in table_pieces:
                        if table_index not in described_tables:
                            items.append(ExtractedItem(table_text, {"type": "table", "page": page_no,
                                                                    "table": table_index}, chunk_type="table"))
                items.extend(_image_items(pdf, page, page_no, doc, seen_images, times))
    return items
