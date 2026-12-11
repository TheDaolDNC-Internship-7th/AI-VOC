from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .base import ExtractedItem
from .vlm import extract_pdf_auto


def _soffice() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    for root in (os.getenv("PROGRAMFILES", "C:/Program Files"), os.getenv("PROGRAMFILES(X86)", "C:/Program Files (x86)")):
        candidate = Path(root) / "LibreOffice" / "program" / "soffice.exe"
        if candidate.is_file():
            return str(candidate)
    return None


def extract_hwp(path: Path, doc: dict) -> list[ExtractedItem]:
    """LibreOffice로 HWP/HWPX를 임시 PDF로 변환하고 PDF 추출기(비전 모델 또는 기존 방식)를 재사용한다."""
    soffice = _soffice()
    if not soffice:
        raise RuntimeError("HWP/HWPX 변환에는 LibreOffice가 필요합니다. 설치 후 다시 등록하세요.")
    with tempfile.TemporaryDirectory(prefix="voc-hwp-") as temp:
        out_dir = Path(temp)
        profile = (out_dir / "lo-profile").as_uri()
        result = subprocess.run(
            [soffice, "--headless", f"-env:UserInstallation={profile}", "--convert-to", "pdf",
             "--outdir", str(out_dir), str(path)],
            capture_output=True, text=True, timeout=180, check=False,
        )
        converted = out_dir / f"{path.stem}.pdf"
        if result.returncode != 0 or not converted.is_file():
            detail = (result.stderr or result.stdout or "변환 결과가 없습니다.").strip()
            raise RuntimeError(f"HWP를 PDF로 변환하지 못했습니다: {detail[:240]}")
        return extract_pdf_auto(converted, doc)
