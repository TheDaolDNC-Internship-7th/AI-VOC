"""기존 지식 문서를 현재 추출·임베딩 설정으로 다시 색인한다.

실행: cd backend && uv run python -m app.reindex
"""
from __future__ import annotations

import logging

from . import db
from .services import rag


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    db.init()
    failures = 0
    try:
        docs = db.all("SELECT id, title FROM knowledge_docs ORDER BY id")
        for doc in docs:
            try:
                count = rag.ingest(doc["id"])
                print(f"완료: {doc['title']} — {count}개 청크")
            except Exception as exc:  # noqa: BLE001 — continue so one bad document does not block the rest.
                failures += 1
                db.update("knowledge_docs", doc["id"], {"status": "error", "error": str(exc)[:300]})
                print(f"실패: {doc['title']} — {exc}")
    finally:
        db.close()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
