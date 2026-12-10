"""비로그인 공개 API — 대문 화면(업체 선택 목록, 라우팅 AI)이 로그인 전에 읽는다. 읽기 전용."""
from __future__ import annotations

from fastapi import APIRouter

from .. import db

router = APIRouter(prefix="/api/public", tags=["public"])


@router.get("/companies")
def companies():
    """운영 중인 업체 목록. 상담 화면 첫 인사(greeting)까지 보여 주려고 함께 내려준다."""
    rows = db.all("""SELECT id, name, category, description, phone, open_time, close_time, closed_days, greeting, tools
                     FROM companies WHERE status = 'active' ORDER BY category, id""")
    for r in rows:
        r["tools"] = db.jload(r["tools"], [])
        r["closed_days"] = db.jload(r["closed_days"], [])  # 0=월 … 6=일 (상담 가능 여부 표시용)
    return rows
