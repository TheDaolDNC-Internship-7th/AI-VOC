"""스캔·문자 매핑 오류 PDF 페이지용 한국어 RapidOCR 래퍼."""
from __future__ import annotations

from pathlib import Path

import httpx

from ... import config
from .ppocr import engine


def extract_image_text(image_path: Path, exclude_rects: tuple[tuple[float, float, float, float], ...] = ()) -> str:
    """이미지에서 인식한 줄을 위에서 아래, 왼쪽에서 오른쪽 순으로 반환한다."""
    cfg = config.get()
    if cfg["model_profile"] == "runpod":
        ai = cfg["ai"]
        response = httpx.post(
            ai["base_url"].rstrip("/") + "/ocr", content=image_path.read_bytes(),
            headers={"Content-Type": "image/png", "Authorization": f"Bearer {ai['api_key']}"},
            timeout=ai["timeout_s"],
        )
        response.raise_for_status()
        lines = response.json()["lines"]
    else:
        result = engine()(str(image_path))
        if result is None or not result.txts:
            return ""
        lines = [
            (text, result.scores[i] if result.scores is not None and i < len(result.scores) else 1.0,
             result.boxes[i] if result.boxes is not None and i < len(result.boxes) else None)
            for i, text in enumerate(result.txts)
        ]

    rows = []
    for index, (raw_text, confidence, box) in enumerate(lines):
        text = str(raw_text).strip()
        if not text:
            continue
        if confidence < 0.25:
            continue
        if box is not None:
            xs = [float(point[0]) for point in box]
            ys = [float(point[1]) for point in box]
            center_x = (min(xs) + max(xs)) / 2
            center_y = (min(ys) + max(ys)) / 2
            if any(x0 <= center_x <= x1 and y0 <= center_y <= y1
                   for x0, y0, x1, y1 in exclude_rects):
                continue
            rows.append((center_y, min(xs), text))
        else:
            rows.append((float(index), 0.0, text))
    rows.sort(key=lambda row: (row[0], row[1]))
    return "\n".join(row[2] for row in rows)
