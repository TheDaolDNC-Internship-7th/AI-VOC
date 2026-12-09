"""스캔·문자 매핑 오류 PDF 페이지용 한국어 RapidOCR 래퍼."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _engine():
    try:
        from rapidocr import EngineType, ModelType, OCRVersion, RapidOCR
    except ImportError as exc:
        raise RuntimeError("한국어 PDF OCR 라이브러리가 설치되지 않았습니다. backend에서 'uv sync'를 실행하세요.") from exc

    # PP-OCRv5 다국어 텍스트 검출기 + 한국어/영어 인식기, CPU ONNX 실행.
    # 글자 방향 분류기(cls)는 끈다: 한국어 가로줄 일부를 뒤집힌 글자로 잘못 판단해 180도 돌려 읽고,
    # 그 결과가 점수 미달로 버려져 줄이 통째로 빠졌다 (평가용 스캔 매뉴얼 원문 유사도 0.82 → 끄면 0.99).
    return RapidOCR(params={
        "Global.use_cls": False,
        "Det.engine_type": EngineType.ONNXRUNTIME,
        "Det.lang_type": "multi",
        "Det.model_type": ModelType.MOBILE,
        "Det.ocr_version": OCRVersion.PPOCRV5,
        "Rec.engine_type": EngineType.ONNXRUNTIME,
        "Rec.lang_type": "korean",
        "Rec.model_type": ModelType.MOBILE,
        "Rec.ocr_version": OCRVersion.PPOCRV5,
    })


def extract_image_text(image_path: Path, exclude_rects: tuple[tuple[float, float, float, float], ...] = ()) -> str:
    """이미지에서 인식한 줄을 위에서 아래, 왼쪽에서 오른쪽 순으로 반환한다."""
    result = _engine()(str(image_path))
    if result is None or not getattr(result, "txts", None):
        return ""

    rows = []
    boxes = getattr(result, "boxes", None)
    scores = getattr(result, "scores", None)
    if boxes is None:
        boxes = []
    if scores is None:
        scores = []
    for index, raw_text in enumerate(result.txts):
        text = str(raw_text).strip()
        if not text:
            continue
        confidence = float(scores[index]) if index < len(scores) else 1.0
        if confidence < 0.25:
            continue
        box = boxes[index] if index < len(boxes) else None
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
