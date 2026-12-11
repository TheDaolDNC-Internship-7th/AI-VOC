from functools import lru_cache


@lru_cache(maxsize=1)
def engine(cuda: bool = False):
    try:
        from rapidocr import EngineType, ModelType, OCRVersion, RapidOCR
    except ImportError as exc:
        raise RuntimeError("한국어 PDF OCR 라이브러리가 설치되지 않았습니다. backend에서 'uv sync'를 실행하세요.") from exc

    # PP-OCRv5 다국어 텍스트 검출기 + 한국어/영어 인식기, ONNX 실행.
    # 글자 방향 분류기(cls)는 끈다: 한국어 가로줄 일부를 뒤집힌 글자로 잘못 판단해 180도 돌려 읽고,
    # 그 결과가 점수 미달로 버려져 줄이 통째로 빠졌다 (평가용 스캔 매뉴얼 원문 유사도 0.82 → 끄면 0.99).
    return RapidOCR(params={
        "Global.use_cls": False,
        "EngineConfig.onnxruntime.use_cuda": cuda,
        "Det.engine_type": EngineType.ONNXRUNTIME,
        "Det.lang_type": "multi",
        "Det.model_type": ModelType.MOBILE,
        "Det.ocr_version": OCRVersion.PPOCRV5,
        "Rec.engine_type": EngineType.ONNXRUNTIME,
        "Rec.lang_type": "korean",
        "Rec.model_type": ModelType.MOBILE,
        "Rec.ocr_version": OCRVersion.PPOCRV5,
    })
