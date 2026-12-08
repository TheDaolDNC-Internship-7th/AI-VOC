from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import db
from ..services import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/demo-users")
def demo_users():
    """로그인 화면용 데모 계정 목록."""
    return db.all("""SELECT u.id, u.role, u.name, u.email, u.status, c.name AS company_name
                     FROM users u LEFT JOIN companies c ON c.id = u.company_id
                     ORDER BY CASE u.role WHEN 'admin' THEN 0 WHEN 'company' THEN 1 ELSE 2 END, u.id""")


class LoginIn(BaseModel):
    user_id: int


@router.post("/login")
def login(body: LoginIn):
    u = db.one("""SELECT u.*, c.name AS company_name FROM users u LEFT JOIN companies c ON c.id = u.company_id
                  WHERE u.id = ?""", (body.user_id,))
    if not u:
        raise HTTPException(404, "사용자 없음")
    if u["status"] != "active":
        audit.log("auth.login", user=u, result="fail", level="WARN", detail="정지된 계정 로그인 시도")
        raise HTTPException(403, "이용이 정지된 계정입니다.")
    db.update("users", u["id"], {"last_login_at": db.now()})
    audit.log("auth.login", user=u)
    return u
