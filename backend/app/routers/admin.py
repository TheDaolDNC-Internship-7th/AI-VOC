"""화면1: 시스템 관리자 — 사용 모델 현황(대시보드), 오류·감사 로그, CRM(업체·사용자)."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from .. import db
from ..deps import page_args, role
from ..services import ai, audit

router = APIRouter(prefix="/api/admin", tags=["admin"])
admin = role("admin")


@router.get("/dashboard")
def dashboard(days: int = 14, _u: dict = Depends(admin)):
    days = min(max(days, 7), 90)
    start = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    today = datetime.now().strftime("%Y-%m-%d")
    month = datetime.now().strftime("%Y-%m")

    daily_rows = db.all("""SELECT substr(ts,1,10) AS d, COUNT(*) AS calls, SUM(tokens_in+tokens_out) AS tokens,
                                  SUM(1-ok) AS errors, AVG(latency_ms) AS avg_ms
                           FROM model_usage WHERE substr(ts,1,10) >= ? GROUP BY d""", (start,))
    by_day = {r["d"]: r for r in daily_rows}
    daily = []
    for i in range(days):
        d = (datetime.now() - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
        r = by_day.get(d, {})
        daily.append({"date": d, "calls": r.get("calls") or 0, "tokens": r.get("tokens") or 0,
                      "errors": r.get("errors") or 0, "avg_ms": round(r.get("avg_ms") or 0)})

    by_model = db.all("""SELECT model, kind, COUNT(*) AS calls, SUM(tokens_in+tokens_out) AS tokens,
                                SUM(1-ok) AS errors, ROUND(AVG(latency_ms)) AS avg_ms
                         FROM model_usage WHERE substr(ts,1,10) >= ? GROUP BY model, kind ORDER BY calls DESC""", (start,))
    by_tool = db.all("""SELECT tool, COUNT(*) AS calls FROM model_usage
                        WHERE substr(ts,1,10) >= ? AND tool IS NOT NULL GROUP BY tool ORDER BY calls DESC""", (start,))
    by_company = db.all("""SELECT c.name, COUNT(m.id) AS calls FROM companies c
                           LEFT JOIN model_usage m ON m.company_id = c.id AND substr(m.ts,1,10) >= ?
                           GROUP BY c.id ORDER BY calls DESC""", (start,))
    kpi = {
        "companies": db.one("SELECT COUNT(*) n FROM companies WHERE status='active'")["n"],
        "companies_pending": db.one("SELECT COUNT(*) n FROM companies WHERE status='pending'")["n"],
        "customers": db.one("SELECT COUNT(*) n FROM users WHERE role='customer'")["n"],
        "today_chats": db.one("SELECT COUNT(*) n FROM messages WHERE role='user' AND substr(created_at,1,10)=?", (today,))["n"],
        "month_calls": db.one("SELECT COUNT(*) n FROM model_usage WHERE substr(ts,1,7)=?", (month,))["n"],
        "month_tokens": db.one("SELECT COALESCE(SUM(tokens_in+tokens_out),0) n FROM model_usage WHERE substr(ts,1,7)=?", (month,))["n"],
        "month_error_rate": (lambda r: round(100 * (r["e"] or 0) / r["n"], 2) if r["n"] else 0)(
            db.one("SELECT COUNT(*) n, SUM(1-ok) e FROM model_usage WHERE substr(ts,1,7)=?", (month,))),
    }
    recent_errors = db.all("""SELECT ts, level, actor_name, action, target, detail FROM audit_logs
                              WHERE level IN ('ERROR','WARN') ORDER BY id DESC LIMIT 5""")
    return {"kpi": kpi, "daily": daily, "by_model": by_model, "by_tool": by_tool, "by_company": by_company,
            "models": ai.models_info(), "ai_mode": ai.mode(), "recent_errors": recent_errors}


@router.get("/logs")
def logs(kind: str = "audit", level: str = "", q: str = "", role_: str = Query("", alias="role"), page: int = 1, size: int = 15,
         _u: dict = Depends(admin)):
    """kind=audit: 감사 로그 / kind=error: 오류·경고 로그 + 모델 호출 실패."""
    lim, off = page_args(page, size)
    if kind == "model":
        where, params = ["ok = 0"], []
        if q:
            where.append("(model LIKE ? OR error LIKE ?)")
            params += [f"%{q}%"] * 2
        w = " AND ".join(where)
        total = db.one(f"SELECT COUNT(*) n FROM model_usage WHERE {w}", params)["n"]
        rows = db.all(f"""SELECT m.ts, m.model, m.kind, m.tool, m.latency_ms, m.error, c.name AS company
                          FROM model_usage m LEFT JOIN companies c ON c.id = m.company_id
                          WHERE {w} ORDER BY m.id DESC LIMIT ? OFFSET ?""", [*params, lim, off])
        return {"total": total, "rows": rows}
    where, params = ["1=1"], []
    if kind == "error":
        where.append("level IN ('ERROR','WARN')")
    if level:
        where.append("level = ?")
        params.append(level)
    if role_:
        where.append("actor_role = ?")
        params.append(role_)
    if q:
        where.append("(action LIKE ? OR target LIKE ? OR detail LIKE ? OR actor_name LIKE ?)")
        params += [f"%{q}%"] * 4
    w = " AND ".join(where)
    total = db.one(f"SELECT COUNT(*) n FROM audit_logs WHERE {w}", params)["n"]
    rows = db.all(f"SELECT * FROM audit_logs WHERE {w} ORDER BY id DESC LIMIT ? OFFSET ?", [*params, lim, off])
    return {"total": total, "rows": rows}


@router.get("/companies")
def companies(status: str = "", q: str = "", _u: dict = Depends(admin)):
    where, params = ["1=1"], []
    if status:
        where.append("c.status = ?")
        params.append(status)
    if q:
        where.append("(c.name LIKE ? OR c.category LIKE ?)")
        params += [f"%{q}%"] * 2
    return db.all(f"""SELECT c.id, c.name, c.category, c.phone, c.address, c.status, c.created_at, c.tools,
            (SELECT COUNT(*) FROM knowledge_docs d WHERE d.company_id = c.id) AS docs,
            (SELECT COUNT(*) FROM conversations v JOIN users cu ON cu.id = v.customer_id
             WHERE v.company_id = c.id AND cu.role = 'customer') AS conversations,
            (SELECT COUNT(*) FROM bookings b WHERE b.company_id = c.id) AS bookings,
            (SELECT name FROM users u WHERE u.company_id = c.id LIMIT 1) AS manager
        FROM companies c WHERE {' AND '.join(where)} ORDER BY c.id""", params)


class StatusIn(BaseModel):
    status: str


@router.patch("/companies/{cid}/status")
def company_status(cid: int, body: StatusIn, u: dict = Depends(admin)):
    if body.status not in ("pending", "active", "suspended"):
        raise HTTPException(400, "잘못된 상태")
    c = db.one("SELECT name, status FROM companies WHERE id = ?", (cid,))
    if not c:
        raise HTTPException(404, "업체 없음")
    db.update("companies", cid, {"status": body.status})
    audit.log("company.status", user=u, target=f"company:{cid} {c['name']}", detail=f"{c['status']} → {body.status}")
    return {"ok": True}


@router.get("/users")
def users(role_: str = Query("", alias="role"), q: str = "", _u: dict = Depends(admin)):
    where, params = ["1=1"], []
    if role_:
        where.append("u.role = ?")
        params.append(role_)
    if q:
        where.append("(u.name LIKE ? OR u.email LIKE ?)")
        params += [f"%{q}%"] * 2
    return db.all(f"""SELECT u.id, u.role, u.name, u.email, u.phone, u.status, u.created_at, u.last_login_at,
            c.name AS company_name,
            (SELECT COUNT(*) FROM conversations v WHERE v.customer_id = u.id) AS conversations
        FROM users u LEFT JOIN companies c ON c.id = u.company_id WHERE {' AND '.join(where)} ORDER BY u.id""", params)


@router.patch("/users/{uid}/status")
def user_status(uid: int, body: StatusIn, u: dict = Depends(admin)):
    if body.status not in ("active", "suspended"):
        raise HTTPException(400, "잘못된 상태")
    if uid == u["id"]:
        raise HTTPException(400, "본인 계정은 정지할 수 없습니다.")
    t = db.one("SELECT name FROM users WHERE id = ?", (uid,))
    if not t:
        raise HTTPException(404, "사용자 없음")
    db.update("users", uid, {"status": body.status})
    audit.log("user.status", user=u, target=f"user:{uid} {t['name']}", detail=body.status)
    return {"ok": True}
