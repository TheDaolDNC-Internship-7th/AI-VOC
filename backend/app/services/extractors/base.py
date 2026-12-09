from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ExtractedItem:
    """형식별 추출 결과. 이미지 요소는 chunkable=False로 한 이미지당 한 청크를 보장한다."""
    text: str
    meta: dict[str, Any]
    chunk_type: str = "text"
    chunkable: bool = True
