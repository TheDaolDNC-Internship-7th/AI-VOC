"""app.kb_export 로 만든 zip 을 받아 업체와 업체 지식으로 등록한다 (OCR·비전 모델·임베딩을 다시 하지 않음).

- 업체는 이름으로 찾는다 (PC마다 업체 id 가 다를 수 있음). 없으면 내보낸 설정 그대로 새로 만들고,
  업체 담당자 계정도 (같은 이메일 계정, 같은 업체의 같은 이름 담당자가 없으면) 만든다.
- 이미 있는 업체의 설정은 그대로 둔다. --replace 를 주면 설정도 내보낸 값으로 덮어쓴다.
- 문서: 같은 제목이 있으면 건너뛴다. --replace 를 주면 기존 문서를 지우고 바꿔 넣는다.
- 대화·예약·고객 계정·로그는 건드리지 않는다. 문서·청크 id, 파일 경로는 새로 만든다.
- 임베딩 설정(mode·model·dim)이 내보낸 쪽과 다르면 벡터를 쓸 수 없으므로 가져오지 않는다.

실행 (backend/ 에서):
  uv run python -m app.kb_import ../kb_all_20261211-1500.zip
  uv run python -m app.kb_import 파일.zip --replace
  uv run python -m app.kb_import 파일.zip --company "무심사"    # 업체 하나짜리 zip 을 다른 이름의 업체로
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from . import config, db
from .kb_export import COMPANY_FIELDS, FORMAT, _nfc, find_company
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


def _fix_vlm_result(target: Path, mapping: dict[str, str]) -> None:
    """비전 모델 결과 파일 안의 쪽 이미지 경로를 새 경로로 바꾼다."""
    result = json.loads(target.read_text(encoding="utf-8"))
    for page in result.get("pages", []):
        if page.get("image"):
            page["image"] = mapping.get(page["image"], page["image"])
    target.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


def _import_doc(zf: zipfile.ZipFile, item: dict, company_id: int) -> int:
    upload_root = config.upload_dir()
    doc_id = db.insert("knowledge_docs", {
        "company_id": company_id, "title": item["title"], "kind": item["kind"], "filename": item.get("filename"),
        "stored_path": None, "image_caption": item.get("image_caption"), "tags": item.get("tags"),
        "status": "processing", "chunk_count": 0, "review_count": int(item.get("review_count") or 0),
        "created_at": item.get("created_at") or db.now()})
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
        for new_rel in mapping.values():
            if new_rel.endswith("_vlm.json"):
                _fix_vlm_result(upload_root / new_rel, mapping)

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


def _entries(manifest: dict) -> list[dict]:
    """형식 1(업체 하나, 이름만)과 2(여러 업체 + 설정·담당자)를 같은 모양으로."""
    if manifest.get("format") != FORMAT or manifest.get("version") not in (1, 2):
        raise ValueError("app.kb_export 로 만든 파일이 아니거나 버전이 다릅니다.")
    if manifest["version"] == 1:
        return [{"company": {"name": manifest["company"]["name"]}, "managers": [], "docs": manifest["docs"]}]
    return manifest["companies"]


def _company(entry: dict, company_key: str | None, replace: bool, lines: list[str]) -> dict:
    """가져올 업체를 찾거나 만든다. --replace 면 설정을 덮어쓴다."""
    settings = {k: v for k, v in entry["company"].items() if k in COMPANY_FIELDS}
    name = settings["name"]
    full = len(settings) > 1                      # 형식 1은 이름만 있어 새로 만들 수 없다
    if company_key:
        company = find_company(company_key)
    else:
        matches = [c for c in db.all("SELECT id, name FROM companies ORDER BY id") if _nfc(c["name"]) == _nfc(name)]
        if len(matches) > 1:
            raise ValueError(f"같은 이름의 업체가 여러 개입니다: {name}")
        if not matches and not full:
            company = find_company(name)          # 없다는 오류 메시지(있는 업체 목록 포함)
        elif not matches:
            cid = db.insert("companies", {**settings, "created_at": db.now()})
            company = {"id": cid, "name": name}
            lines.append(f"업체 새로 만듦: {cid}:{name}")
        else:
            company = matches[0]
            if replace and full:
                db.update("companies", company["id"], {k: v for k, v in settings.items() if k != "name"})
                lines.append(f"업체 설정 덮어씀: {company['id']}:{name}")
    for m in entry.get("managers", []):
        if m.get("email") and db.one("SELECT id FROM users WHERE email = ?", (m["email"],)):
            continue
        if db.one("SELECT id FROM users WHERE company_id = ? AND role = 'company' AND name = ?",
                  (company["id"], m["name"])):
            continue
        db.insert("users", {"role": "company", "name": m["name"], "email": m.get("email"), "phone": m.get("phone"),
                            "company_id": company["id"], "status": m.get("status") or "active", "created_at": db.now()})
        lines.append(f"담당자 계정 만듦: {m['name']} ({company['name']})")
    return company


def import_zip(path: Path, company_key: str | None = None, replace: bool = False) -> list[str]:
    """가져온 결과를 한 줄씩 돌려준다. 형식·임베딩이 맞지 않으면 ValueError."""
    with zipfile.ZipFile(path) as zf:
        manifest = json.loads(zf.read("manifest.json"))
        entries = _entries(manifest)
        _check_embedding(manifest)
        if company_key and len(entries) != 1:
            raise ValueError("--company 는 업체 하나짜리 zip 에만 쓸 수 있습니다.")
        rag_cfg = config.get()["rag"]
        lines = []
        if manifest.get("rag") != {"chunk_chars": rag_cfg["chunk_chars"], "chunk_overlap": rag_cfg["chunk_overlap"]}:
            lines.append(f"참고: 청크 설정이 다릅니다 (내보낸 쪽 {manifest.get('rag')}). 검색은 되지만 "
                         "이 PC 설정으로 맞추려면 나중에 app.reindex 를 실행하세요.")
        for entry in entries:
            try:
                company = _company(entry, company_key, replace, lines)
            except ValueError as exc:
                lines.append(f"실패: 업체 {entry['company'].get('name')} — {exc}")
                continue
            for item in entry["docs"]:
                existing = [d for d in db.all("SELECT * FROM knowledge_docs WHERE company_id = ?", (company["id"],))
                            if _nfc(d["title"]) == _nfc(item["title"])]
                if existing and not replace:
                    lines.append(f"건너뜀(같은 제목 있음): {company['name']} — {item['title']}")
                    continue
                for doc in existing:
                    rag.delete_document(doc)
                try:
                    count = _import_doc(zf, item, company["id"])
                    lines.append(f"{'바꿈' if existing else '추가'}: {company['name']} — {item['title']} ({count}개 청크)")
                except Exception as exc:  # noqa: BLE001 — one broken document must not block the rest.
                    lines.append(f"실패: {company['name']} — {item['title']} — {exc}")
        return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="app.kb_export 로 만든 zip 을 업체·업체 지식으로 가져오기")
    parser.add_argument("zip", type=Path, help="가져올 zip 파일")
    parser.add_argument("--company", help="업체 하나짜리 zip 을 넣을 업체 id 또는 이름 (기본: 내보낸 업체와 같은 이름)")
    parser.add_argument("--replace", action="store_true",
                        help="같은 제목 문서를 지우고 바꿔 넣고, 이미 있는 업체의 설정도 내보낸 값으로 덮어쓰기")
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
