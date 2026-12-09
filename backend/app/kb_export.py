"""업체 하나의 지식(매뉴얼 문서·청크·임베딩·업로드 파일)을 zip 하나로 내보낸다.

PC 사양이 낮아 PDF 등록(OCR·그림 설명·임베딩)이 오래 걸리는 팀원에게,
빠른 PC에서 등록한 결과를 그대로 넘기기 위한 도구. 대화·예약·계정·로그는 넣지 않는다.

실행 (backend/ 에서):
  uv run python -m app.kb_export --company "온누리 가전서비스"
  uv run python -m app.kb_export --company 1 --out ../onnuri.zip
가져오기는 app.kb_import 참고.
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path

from . import config, db

FORMAT = "ai-voc-kb"
FORMAT_VERSION = 1


def _nfc(value: str) -> str:
    return unicodedata.normalize("NFC", value or "").strip()


def find_company(key: str) -> dict:
    """업체 id(숫자) 또는 이름으로 찾는다. 없거나 여러 개면 ValueError."""
    if key.isdigit():
        company = db.one("SELECT id, name FROM companies WHERE id = ?", (int(key),))
        if company:
            return company
    matches = [c for c in db.all("SELECT id, name FROM companies ORDER BY id") if _nfc(c["name"]) == _nfc(key)]
    if len(matches) == 1:
        return matches[0]
    names = ", ".join(f"{c['id']}:{c['name']}" for c in db.all("SELECT id, name FROM companies ORDER BY id"))
    if not matches:
        raise ValueError(f"업체를 찾을 수 없습니다: {key} (있는 업체: {names})")
    raise ValueError(f"같은 이름의 업체가 여러 개입니다: {key}. 업체 id 로 지정하세요 (있는 업체: {names})")


def _add_file(zf: zipfile.ZipFile, files: dict[str, str], doc_no: int, upload_root: Path, rel: str | None) -> None:
    if not rel or rel in files:
        return
    source = upload_root / rel
    if not source.is_file():
        print(f"  경고: 파일 없음, 건너뜀 — {rel}", file=sys.stderr)
        return
    arcname = f"files/{doc_no}/{len(files)}{source.suffix.lower()}"
    zf.write(source, arcname)
    files[rel] = arcname


def export_company(company_key: str, out: Path | None = None) -> tuple[Path, int, list[str]]:
    """zip 경로, 내보낸 문서 수, 건너뛴 문서 제목(등록 중·오류)을 돌려준다."""
    company = find_company(company_key)
    upload_root = config.upload_dir()
    docs = db.all("SELECT * FROM knowledge_docs WHERE company_id = ? ORDER BY id", (company["id"],))
    skipped = [f"{d['title']} ({d['status']})" for d in docs if d["status"] != "ready"]
    docs = [d for d in docs if d["status"] == "ready"]
    if not docs:
        raise ValueError(f"내보낼 문서가 없습니다: {company['name']} (등록 완료 상태인 문서 0개)")

    if out is None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M")
        out = config.resolve("data/exports") / f"kb_company{company['id']}_{stamp}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)

    emb = config.get()["embedding"]
    rag_cfg = config.get()["rag"]
    manifest = {
        "format": FORMAT, "version": FORMAT_VERSION, "exported_at": db.now(),
        "company": {"id": company["id"], "name": company["name"]},
        # 가져오는 쪽 설정과 다르면 벡터를 쓸 수 없으므로 함께 기록한다.
        "embedding": {"mode": emb["mode"], "model": emb.get("model"), "dim": emb["dim"]},
        "rag": {"chunk_chars": rag_cfg["chunk_chars"], "chunk_overlap": rag_cfg["chunk_overlap"]},
        "docs": [],
    }
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for n, doc in enumerate(docs, start=1):
            files: dict[str, str] = {}   # 원래 상대 경로(upload_dir 기준) → zip 안 경로
            _add_file(zf, files, n, upload_root, doc["stored_path"])
            chunks = db.all("""SELECT seq, text, meta, chunk_type, embedding_vector::text AS vector
                               FROM knowledge_chunks WHERE doc_id = ? ORDER BY seq""", (doc["id"],))
            for chunk in chunks:
                _add_file(zf, files, n, upload_root, db.jload(chunk["meta"], {}).get("image"))
            manifest["docs"].append({
                "title": doc["title"], "kind": doc["kind"], "filename": doc["filename"],
                "stored_path": doc["stored_path"], "image_caption": doc["image_caption"], "tags": doc["tags"],
                "created_at": doc["created_at"], "files": files,
                "chunks": [{"seq": c["seq"], "text": c["text"], "meta": db.jload(c["meta"], {}),
                            "chunk_type": c["chunk_type"], "vector": c["vector"]} for c in chunks],
            })
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
    return out, len(docs), skipped


def main() -> int:
    parser = argparse.ArgumentParser(description="업체 지식(문서·청크·임베딩·파일)을 zip 으로 내보내기")
    parser.add_argument("--company", required=True, help="업체 id 또는 이름")
    parser.add_argument("--out", type=Path, help="저장할 zip 경로 (기본: backend/data/exports/)")
    args = parser.parse_args()
    db.init()
    try:
        out, count, skipped = export_company(args.company, args.out)
    except ValueError as exc:
        print(f"실패: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()
    for title in skipped:
        print(f"  건너뜀(등록 완료 아님): {title}")
    print(f"완료: 문서 {count}개 → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
