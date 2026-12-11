"""업체와 업체 지식(매뉴얼 문서·청크·임베딩·업로드 파일)을 zip 하나로 내보낸다.

PC 사양이 낮아 PDF 등록(OCR·비전 모델·임베딩)이 오래 걸리거나 RunPod을 쓰지 않는 팀원에게,
등록한 결과를 그대로 넘기기 위한 도구.
- 업체: 설정(소개·영업시간·인사 메시지·말투·도구 등)과 업체 담당자 계정(이름·이메일·전화)
- 지식: 등록 완료(ready) 문서, 청크·임베딩, 원본·그림·쪽 이미지, 비전 모델 결과 파일(검토 목록)
대화·예약·고객 계정·로그는 넣지 않는다.

실행 (backend/ 에서):
  uv run python -m app.kb_export --all                       # 모든 업체
  uv run python -m app.kb_export --company "무심사"           # 업체 하나
  uv run python -m app.kb_export --company 5 --out ../musimsa.zip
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
from .services.extractors import vlm

FORMAT = "ai-voc-kb"
FORMAT_VERSION = 2          # 2: 여러 업체 + 업체 설정·담당자. 가져오기는 1도 읽는다
COMPANY_FIELDS = ("name", "category", "description", "address", "phone", "email", "open_time", "close_time",
                  "closed_days", "greeting", "fallback_message", "persona", "tools", "status")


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


def _add_file(zf: zipfile.ZipFile, files: dict[str, str], folder: str, upload_root: Path, rel: str | None) -> None:
    if not rel or rel in files:
        return
    source = upload_root / rel
    if not source.is_file():
        print(f"  경고: 파일 없음, 건너뜀 — {rel}", file=sys.stderr)
        return
    arcname = f"files/{folder}/{len(files)}{source.suffix.lower()}"
    zf.write(source, arcname)
    files[rel] = arcname


def _company_entry(zf: zipfile.ZipFile, company: dict, no: int, upload_root: Path) -> tuple[dict, list[str]]:
    """업체 하나의 manifest 항목과 건너뛴 문서(등록 중·오류)."""
    row = db.one("SELECT * FROM companies WHERE id = ?", (company["id"],))
    docs = db.all("SELECT * FROM knowledge_docs WHERE company_id = ? ORDER BY id", (company["id"],))
    skipped = [f"{company['name']} — {d['title']} ({d['status']})" for d in docs if d["status"] != "ready"]
    managers = db.all("SELECT name, email, phone, status FROM users WHERE company_id = ? AND role = 'company' "
                      "ORDER BY id", (company["id"],))
    entry = {"company": {k: row[k] for k in COMPANY_FIELDS}, "managers": managers, "docs": []}
    for n, doc in enumerate((d for d in docs if d["status"] == "ready"), start=1):
        files: dict[str, str] = {}   # 원래 상대 경로(upload_dir 기준) → zip 안 경로
        folder = f"{no}-{n}"
        _add_file(zf, files, folder, upload_root, doc["stored_path"])
        chunks = db.all("""SELECT seq, text, meta, chunk_type, embedding_vector::text AS vector
                           FROM knowledge_chunks WHERE doc_id = ? ORDER BY seq""", (doc["id"],))
        for chunk in chunks:
            _add_file(zf, files, folder, upload_root, db.jload(chunk["meta"], {}).get("image"))
        for rel in vlm.stored_files(doc):           # 비전 모델 결과(쪽 마크다운·검토 목록)와 쪽 이미지
            _add_file(zf, files, folder, upload_root, rel)
        entry["docs"].append({
            "title": doc["title"], "kind": doc["kind"], "filename": doc["filename"],
            "stored_path": doc["stored_path"], "image_caption": doc["image_caption"], "tags": doc["tags"],
            "created_at": doc["created_at"], "review_count": doc.get("review_count") or 0, "files": files,
            "chunks": [{"seq": c["seq"], "text": c["text"], "meta": db.jload(c["meta"], {}),
                        "chunk_type": c["chunk_type"], "vector": c["vector"]} for c in chunks],
        })
    return entry, skipped


def export(companies: list[dict], out: Path) -> tuple[Path, list[str], list[str]]:
    """zip 경로, 업체별 요약 줄, 건너뛴 문서를 돌려준다."""
    upload_root = config.upload_dir()
    out.parent.mkdir(parents=True, exist_ok=True)
    emb = config.get()["embedding"]
    rag_cfg = config.get()["rag"]
    manifest = {
        "format": FORMAT, "version": FORMAT_VERSION, "exported_at": db.now(),
        # 가져오는 쪽 설정과 다르면 벡터를 쓸 수 없으므로 함께 기록한다.
        "embedding": {"mode": emb["mode"], "model": emb.get("model"), "dim": emb["dim"]},
        "rag": {"chunk_chars": rag_cfg["chunk_chars"], "chunk_overlap": rag_cfg["chunk_overlap"]},
        "companies": [],
    }
    summary, skipped = [], []
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for no, company in enumerate(companies, start=1):
            entry, skip = _company_entry(zf, company, no, upload_root)
            manifest["companies"].append(entry)
            skipped += skip
            summary.append(f"{company['name']}: 문서 {len(entry['docs'])}개, "
                           f"청크 {sum(len(d['chunks']) for d in entry['docs'])}개")
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
    return out, summary, skipped


def export_company(company_key: str, out: Path | None = None) -> tuple[Path, list[str], list[str]]:
    company = find_company(company_key)
    if not db.one("SELECT id FROM knowledge_docs WHERE company_id = ? AND status = 'ready' LIMIT 1", (company["id"],)):
        raise ValueError(f"내보낼 문서가 없습니다: {company['name']} (등록 완료 상태인 문서 0개)")
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return export([company], out or config.resolve("data/exports") / f"kb_company{company['id']}_{stamp}.zip")


def export_all(out: Path | None = None) -> tuple[Path, list[str], list[str]]:
    companies = db.all("SELECT id, name FROM companies ORDER BY id")
    if not companies:
        raise ValueError("내보낼 업체가 없습니다.")
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return export(companies, out or config.resolve("data/exports") / f"kb_all_{stamp}.zip")


def main() -> int:
    parser = argparse.ArgumentParser(description="업체·업체 지식(문서·청크·임베딩·파일)을 zip 으로 내보내기")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--company", help="업체 id 또는 이름")
    target.add_argument("--all", action="store_true", help="모든 업체")
    parser.add_argument("--out", type=Path, help="저장할 zip 경로 (기본: backend/data/exports/)")
    args = parser.parse_args()
    db.init()
    try:
        out, summary, skipped = export_all(args.out) if args.all else export_company(args.company, args.out)
    except ValueError as exc:
        print(f"실패: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()
    for line in summary:
        print(f"  {line}")
    for title in skipped:
        print(f"  건너뜀(등록 완료 아님): {title}")
    print(f"완료: 업체 {len(summary)}곳 → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
