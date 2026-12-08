"""프로토타입 인증: 로그인 화면에서 데모 계정을 고르면 X-User-Id 헤더로 보낸다.
※ 보안 없음 — 본 개발에서 JWT/세션 + 비밀번호(또는 SSO)로 교체."""
from __future__ import annotations

from fastapi import Depends, Header, HTTPException

from . import db


def current_user(x_user_id: int | None = Header(default=None)) -> dict:
    if not x_user_id:
        raise HTTPException(401, "로그인이 필요합니다.")
    u = db.one("SELECT * FROM users WHERE id = ?", (x_user_id,))
    if not u:
        raise HTTPException(401, "사용자를 찾을 수 없습니다.")
    if u["status"] != "active":
        raise HTTPException(403, "이용이 정지된 계정입니다.")
    return u


def role(*roles: str):
    def dep(u: dict = Depends(current_user)) -> dict:
        if u["role"] not in roles:
            raise HTTPException(403, "권한이 없습니다.")
        return u
    return dep


def page_args(page: int, size: int) -> tuple[int, int]:
    page, size = max(1, page), min(max(1, size), 100)
    return size, (page - 1) * size
