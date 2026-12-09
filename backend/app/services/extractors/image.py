from __future__ import annotations

from pathlib import Path

from .base import ExtractedItem


def extract_image(path: Path, doc: dict) -> list[ExtractedItem]:
    caption = (doc.get("image_caption") or "").strip()
    tags = (doc.get("tags") or "").strip()
    text = f"{doc['title']}\n{caption}" + (f"\n태그: {tags}" if tags else "")
    return [ExtractedItem(text, {"type": "image", "image": doc["stored_path"], "caption": caption, "tags": tags},
                          chunk_type="image", chunkable=False)]
