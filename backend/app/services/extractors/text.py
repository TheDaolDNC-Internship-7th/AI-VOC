from __future__ import annotations

from pathlib import Path

from .base import ExtractedItem


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def extract_text(path: Path, doc: dict) -> list[ExtractedItem]:
    return [ExtractedItem(read_text(path), {"type": "text"})]
