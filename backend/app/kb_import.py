"""app.kb_export 로 만든 zip 을 받아 업체 지식으로 등록한다 (OCR·그림 설명·임베딩을 다시 하지 않음).

- 대화·예약·계정·로그는 건드리지 않는다. 지식 문서와 청크, 업로드 파일만 추가한다.
- 업체는 이름으로 찾는다 (PC마다 업체 id 가 다를 수 있음). 문서·청크 id, 파일 경로는 새로 만든다.
- 이미 같은 제목의 문서가 있으면 건너뛴다. --replace 를 주면 기존 문서를 지우고 바꿔 넣는다.
- 임베딩 설정(mode·model·dim)이 내보낸 쪽과 다르면 벡터를 쓸 수 없으므로 가져오지 않는다.

실행 (backend/ 에서):
  uv run python -m app.kb_import ../kb_company1_20261209-1500.zip
  uv run python -m app.kb_import 파일.zip --company "온누리 가전서비스" --replace
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from . import config, db
from .kb_export import FORMAT, FORMAT_VERSION, _nfc, find_company
from .services import rag


def _check_embedding(manifest: dict) -> None:
    mine = config.get()["embedding"]
    theirs = manifest.get("embedding", {})
    same = (theirs.get("mode") == mine["mode"] and int(theirs.get("dim", 0)) == int(mine["dim"])
            and (mine["mode"] == "hash" or theirs.get("model") == mine.get("model")))
    if not same:
        raise ValueError(
            f"임베딩 설정이 다릅니다. 내보낸 쪽={theirs}, 이 PC={{'mode': {mine['mode']!r}, "
            f"'model': {mine.get('model')!r}, 'dim': {mine['dim']}}}. "
            "config.yaml 의 embedding 을 맞춘 뒤 다시 가져오세요.")


def _safe_member(zf: zipfile.ZipFile, name: str) -> str:
    """manifest 가 가리키는 zip 안 경로만 읽는다 (../ 나 절대 경로 거부)."""
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts or path.parts[:1] != ("files",):
        raise ValueError(f"잘못된 파일 경로: {name}")
    zf.getinfo(name)  # 없으면 KeyError
    return name


def _new_path(company_id: int, doc_id: int, old_rel: str, is_original: bool) -> str:
    suffix = PurePosixPath(old_rel).suffix.lower()
    if is_original:
        return f"kb/{company_id}/{uuid.uuid4().hex[:10]}{suffix}"
    # PDF 에서 잘라낸 그림: 원래 이름 "{doc_id}_p3_i1.png" 의 doc_id 만 새 id 로 바꾼다.
    name = PurePosixPath(old_rel).name
    rest = name.split("_", 1)[1] if "_" in name else f"{uuid.uuid4().hex[:8]}{suffix}"
    return f"kb/{company_id}/extracted/{doc_id}_{rest}"


def _import_doc(zf: zipfile.ZipFile, item: dict, company_id: int) -> int:
    upload_root = config.upload_dir()
    doc_id = db.insert("knowledge_docs", {
        "company_id": company_id, "title": item["title"], "kind": item["kind"], "filename": item.get("filename"),
        "stored_path": None, "image_caption": item.get("image_caption"), "tags": item.get("tags"),
        "status": "processing", "chunk_count": 0, "created_at": item.get("created_at") or db.now()})
    written: list[Path] = []
    try:
        mapping: dict[str, str] = {}
        for old_rel, arcname in item.get("files", {}).items():
            new_rel = _new_path(company_id, doc_id, old_rel, old_rel == item.get("stored_path"))
            target = upload_root / new_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(zf.read(_safe_member(zf, arcname)))
            written.append(target)
            mapping[old_rel] = new_rel

        rows = []
        for chunk in item["chunks"]:
            if not chunk.get("vector"):
                raise ValueError(f"임베딩 없는 청크가 있습니다 (seq {chunk.get('seq')})")
            meta = dict(chunk.get("meta") or {})
            if meta.get("image"):
                meta["image"] = mapping.get(meta["image"], meta["image"])
            rows.append((company_id, chunk["seq"], chunk["text"], db.jdump(meta),
                         chunk.get("chunk_type") or "text", chunk["vector"]))
        db.replace_chunks(doc_id, rows)
        db.update("knowledge_docs", doc_id, {
            "stored_path": mapping.get(item.get("stored_path") or ""), "status": "ready",
            "chunk_count": len(rows), "error": None})
        return len(rows)
    except Exception:
        db.run("DELETE FROM knowledge_docs WHERE id = ?", (doc_id,))
        for path in written:
            path.unlink(missing_ok=True)
        raise


def import_zip(path: Path, company_key: str | None = None, replace: bool = False) -> list[str]:
    """가져온 결과를 한 줄씩 돌려준다. 업체·형식·임베딩이 맞지 않으면 ValueError."""
    with zipfile.ZipFile(path) as zf:
        manifest = json.loads(zf.read("manifest.json"))
        if manifest.get("format") != FORMAT or manifest.get("version") != FORMAT_VERSION:
            raise ValueError("app.kb_export 로 만든 파일이 아니거나 버전이 다릅니다.")
        _check_embedding(manifest)
        company = find_company(company_key or manifest["company"]["name"])
        rag_cfg = config.get()["rag"]
        lines = []
        if manifest.get("rag") != {"chunk_chars": rag_cfg["chunk_chars"], "chunk_overlap": rag_cfg["chunk_overlap"]}:
            lines.append(f"참고: 청크 설정이 다릅니다 (내보낸 쪽 {manifest.get('rag')}). 검색은 되지만 "
                         "이 PC 설정으로 맞추려면 나중에 app.reindex 를 실행하세요.")
        for item in manifest["docs"]:
            existing = [d for d in db.all("SELECT id, title, stored_path FROM knowledge_docs WHERE company_id = ?",
                                          (company["id"],)) if _nfc(d["title"]) == _nfc(item["title"])]
            if existing and not replace:
                lines.append(f"건너뜀(같은 제목 있음): {item['title']}")
                continue
            for doc in existing:
                rag.delete_document(doc)
            try:
                count = _import_doc(zf, item, company["id"])
                lines.append(f"{'바꿈' if existing else '추가'}: {item['title']} — {count}개 청크")
            except Exception as exc:  # noqa: BLE001 — one broken document must not block the rest.
                lines.append(f"실패: {item['title']} — {exc}")
        return [f"업체: {company['id']}:{company['name']}", *lines]


def main() -> int:
    parser = argparse.ArgumentParser(description="app.kb_export 로 만든 zip 을 업체 지식으로 가져오기")
    parser.add_argument("zip", type=Path, help="가져올 zip 파일")
    parser.add_argument("--company", help="가져올 업체 id 또는 이름 (기본: 내보낸 업체와 같은 이름)")
    parser.add_argument("--replace", action="store_true", help="같은 제목 문서가 있으면 지우고 바꿔 넣기")
    args = parser.parse_args()
    db.init()
    try:
        lines = import_zip(args.zip, args.company, args.replace)
    except (ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f"실패: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()
    print("\n".join(lines))
    return 1 if any(line.startswith("실패") for line in lines) else 0


if __name__ == "__main__":
    raise SystemExit(main())
