"""형식별 원본 추출기. 반환값은 RAG 공통 요소(텍스트/표/이미지)다."""
from pathlib import Path

from ... import config
from .base import ExtractedItem
from .hwp import extract_hwp
from .image import extract_image
from .text import extract_text
from .vlm import extract_pdf_auto


def extract_document(doc: dict) -> list[ExtractedItem]:
    source = config.upload_dir() / doc["stored_path"]
    suffix = source.suffix.lower()
    if suffix in {".pdf", ".hwp", ".hwpx"}:
        if suffix == ".pdf":
            return extract_pdf_auto(source, doc)
        return extract_hwp(source, doc)
    if suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        return extract_image(source, doc)
    return extract_text(source, doc)


__all__ = ["ExtractedItem", "extract_document"]
