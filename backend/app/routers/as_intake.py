"""AS 접수 대행·안내 API (services/as_intake).

- 업체: API 등록(서버 저장·키 암호화·시험 호출·회신 설정), AS 접수 현황 (조회 전용)
- 고객: 접수 팝업 미리 채우기·접수 대행, 사이드바 "AS 접수" 목록·상세
- 업체 시스템 → 우리: 결과 회신 (HMAC 서명, 중복 회신 무시)
- 개발 환경: 데모 업체 API (접수 → 일정 시간 뒤 '처리 중'·'완료' 회신)

개인정보: 접수 팝업 입력값(이름·연락처·주소·사진)은 요청을 처리하는 동안 메모리에만 두고 업체로 전달한 뒤 버린다.
메시지·감사 로그·서버 로그·as_requests 어디에도 남기지 않는다 (연락처는 가린 값만).
"""
from __future__ import annotations

import json
import random
import re
import threading
import time
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import config, db
from ..deps import role
from ..services import as_intake as svc
from ..services import audit, secrets
from .company import my_company
from .customer import _my_conv, message_view

router = APIRouter(tags=["as-intake"])
manager = role("company")
customer = role("customer", "company", "admin")

WEBHOOK_PATH = "/api/integrations/as-result/{company_id}"
PHOTO_MAX_MB = 10


def _webhook_url(request: Request, company_id: int) -> str:
    return str(request.base_url).rstrip("/") + WEBHOOK_PATH.format(company_id=company_id)


# ============================================================ 업체: API 등록

def api_view(a: dict, request: Request) -> dict:
    try:
        masked = secrets.mask(secrets.decrypt(a["auth_secret"])) if a.get("auth_secret") else ""
    except secrets.SecretError:
        masked = "(다시 입력 필요)"
    return {"id": a["id"], "name": a["name"], "purpose": a["purpose"], "method": a["method"], "url": a["url"],
            "spec": a.get("spec") or "", "auth_type": a["auth_type"], "auth_header": a.get("auth_header") or "",
            "has_secret": bool(a.get("auth_secret")), "secret_masked": masked, "field_map": svc.field_map(a),
            "receipt_path": a.get("receipt_path") or "", "enabled": bool(a["enabled"]),
            "webhook_url": _webhook_url(request, a["company_id"]), "created_at": a.get("created_at"),
            "updated_at": a.get("updated_at")}


class FieldIn(BaseModel):
    key: str
    field: str
    required: bool = False


class ApiIn(BaseModel):
    name: str
    purpose: str = "other"
    method: str = "POST"
    url: str
    spec: str = ""
    auth_type: str = "none"
    auth_header: str = ""
    auth_secret: str | None = None      # None = 저장된 키 유지, "" = 지움
    field_map: list[FieldIn] = []
    receipt_path: str = ""
    enabled: bool = True


def _clean(body: ApiIn) -> dict:
    name = body.name.strip()
    if not 1 <= len(name) <= 50:
        raise HTTPException(400, "API 이름은 1~50자로 입력하세요.")
    if body.purpose not in ("as_intake", "other"):
        raise HTTPException(400, "용도가 잘못되었습니다.")
    method = body.method.upper()
    if method not in svc.METHODS:
        raise HTTPException(400, f"메서드는 {', '.join(svc.METHODS)} 중 하나입니다.")
    if body.auth_type not in svc.AUTH_TYPES:
        raise HTTPException(400, "인증 방식이 잘못되었습니다.")
    header = body.auth_header.strip()
    if body.auth_type == "header" and not re.fullmatch(r"[A-Za-z0-9-]{1,60}", header or "X-API-Key"):
        raise HTTPException(400, "헤더 이름은 영문·숫자·- 로 입력하세요 (예: X-API-Key).")
    try:
        svc.check_url(body.url, resolve=False)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    fmap, seen = [], set()
    for f in body.field_map:
        if f.key not in svc.FIELD_BY_KEY or f.key in seen:
            raise HTTPException(400, f"접수 항목이 잘못되었습니다: {f.key}")
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,60}", f.field.strip()):
            raise HTTPException(400, f"'{svc.FIELD_BY_KEY[f.key]['label']}'의 업체 필드 이름은 영문·숫자·_ . - 로 입력하세요.")
        seen.add(f.key)
        fmap.append({"key": f.key, "field": f.field.strip(), "required": f.required})
    if body.purpose == "as_intake" and not fmap:
        raise HTTPException(400, "AS 접수 API는 보낼 접수 항목을 하나 이상 정하세요.")
    receipt = body.receipt_path.strip() or ("receipt_no" if body.purpose == "as_intake" else "")
    if receipt and not re.fullmatch(r"[A-Za-z0-9_.\-]{1,100}", receipt):
        raise HTTPException(400, "접수번호 위치는 data.receipt_no 처럼 점으로 이어 입력하세요.")
    return {"name": name, "purpose": body.purpose, "method": method, "url": body.url.strip(), "spec": body.spec.strip()[:20000],
            "auth_type": body.auth_type, "auth_header": header if body.auth_type == "header" else None,
            "field_map": db.jdump(fmap), "receipt_path": receipt or None, "enabled": body.enabled}


def _my_api(api_id: int, u: dict) -> dict:
    a = db.one("SELECT * FROM company_apis WHERE id = ? AND company_id = ?", (api_id, my_company(u)["id"]))
    if not a:
        raise HTTPException(404, "등록된 API가 없습니다.")
    return a


def _one_intake(a_id: int, company_id: int, data: dict) -> None:
    """AS 접수용으로 켠 API 는 업체당 하나: 다른 AS 접수 API 는 끈다."""
    if data["purpose"] == "as_intake" and data["enabled"]:
        db.run("UPDATE company_apis SET enabled = FALSE WHERE company_id = ? AND purpose = 'as_intake' AND id <> ?",
               (company_id, a_id))


@router.get("/api/company/apis/meta")
def apis_meta(_u: dict = Depends(manager)):
    """API 등록 화면이 쓰는 고정 값: 표준 접수 항목, 메서드, 인증 방식, 개발 환경 여부."""
    return {"fields": svc.STANDARD_FIELDS, "methods": svc.METHODS, "auth_types": svc.AUTH_TYPES,
            "dev": bool(svc.cfg()["dev"]), "statuses": svc.STATUSES}


@router.get("/api/company/apis")
def list_apis(request: Request, u: dict = Depends(manager)):
    c = my_company(u)
    return [api_view(a, request) for a in db.all("SELECT * FROM company_apis WHERE company_id = ? ORDER BY id DESC", (c["id"],))]


@router.post("/api/company/apis")
def create_api(body: ApiIn, request: Request, u: dict = Depends(manager)):
    c = my_company(u)
    data = _clean(body)
    now = db.now()
    try:
        enc = secrets.encrypt(body.auth_secret or None)
    except secrets.SecretError as e:
        raise HTTPException(500, str(e)) from e
    aid = db.insert("company_apis", {**data, "company_id": c["id"], "auth_secret": enc,
                                     "webhook_secret": secrets.encrypt(secrets.new_webhook_secret()),
                                     "created_at": now, "updated_at": now})
    _one_intake(aid, c["id"], data)
    audit.log("api.create", user=u, target=f"api:{aid} {data['name']}", detail=f"{data['purpose']} {data['method']}")
    return api_view(db.one("SELECT * FROM company_apis WHERE id = ?", (aid,)), request)


@router.put("/api/company/apis/{api_id}")
def update_api(api_id: int, body: ApiIn, request: Request, u: dict = Depends(manager)):
    a = _my_api(api_id, u)
    data = _clean(body)
    if body.auth_secret is not None:
        data["auth_secret"] = secrets.encrypt(body.auth_secret or None)
    if data["auth_type"] == "none":
        data["auth_secret"] = None
    db.update("company_apis", api_id, {**data, "updated_at": db.now()})
    _one_intake(api_id, a["company_id"], data)
    audit.log("api.update", user=u, target=f"api:{api_id} {data['name']}")
    return api_view(db.one("SELECT * FROM company_apis WHERE id = ?", (api_id,)), request)


@router.delete("/api/company/apis/{api_id}")
def delete_api(api_id: int, u: dict = Depends(manager)):
    a = _my_api(api_id, u)
    db.run("DELETE FROM company_apis WHERE id = ?", (api_id,))
    audit.log("api.delete", user=u, target=f"api:{api_id} {a['name']}")
    return {"ok": True}


@router.post("/api/company/apis/{api_id}/test")
async def test_api(api_id: int, u: dict = Depends(manager)):
    """가짜 값([테스트] 표시)으로 업체 API 를 불러 보고 응답과 접수번호 추출을 확인한다. 접수 기록은 만들지 않는다."""
    a = _my_api(api_id, u)
    t0 = time.perf_counter()
    try:
        body = svc.test_payload(a)
        receipt, data, status = await run_in_threadpool(svc.call_vendor, a, body, test=True)
    except (ValueError, svc.VendorError) as e:
        audit.log("api.test", user=u, target=f"api:{api_id}", result="fail", detail=str(e))
        return {"ok": False, "error": str(e), "ms": int((time.perf_counter() - t0) * 1000)}
    audit.log("api.test", user=u, target=f"api:{api_id}", detail=f"HTTP {status}, 접수번호 {receipt}")
    sent = {k: ("(사진 base64)" if isinstance(v, dict) and "base64" in v else v) for k, v in body.items()}
    return {"ok": True, "status": status, "receipt_no": receipt, "request": sent,
            "response": json.dumps(data, ensure_ascii=False, indent=1)[:3000], "ms": int((time.perf_counter() - t0) * 1000)}


def _webhook_info(a: dict, request: Request) -> dict:
    try:
        secret = secrets.decrypt(a.get("webhook_secret"))
    except secrets.SecretError:
        secret = ""
    sample = {"receipt_no": "(접수번호)", "status": "in_progress", "result": "담당 기사가 배정되었습니다.",
              "charge": "무상", "cost": 0}
    return {"url": _webhook_url(request, a["company_id"]), "secret": secret, "sample": sample,
            "headers": {"Content-Type": "application/json", "X-VOC-Timestamp": "(유닉스 시각, 초)",
                        "X-VOC-Signature": "sha256=HMAC_SHA256(서명 키, \"{X-VOC-Timestamp}.{본문}\") 의 hex"},
            "statuses": svc.STATUSES}


@router.get("/api/company/apis/{api_id}/webhook")
def webhook_info(api_id: int, request: Request, u: dict = Depends(manager)):
    """업체 시스템 담당자에게 전달할 회신 주소·서명 키·본문 예시."""
    return _webhook_info(_my_api(api_id, u), request)


@router.post("/api/company/apis/{api_id}/webhook/rotate")
def rotate_webhook(api_id: int, request: Request, u: dict = Depends(manager)):
    a = _my_api(api_id, u)
    db.update("company_apis", api_id, {"webhook_secret": secrets.encrypt(secrets.new_webhook_secret()), "updated_at": db.now()})
    audit.log("api.webhook_rotate", user=u, target=f"api:{api_id} {a['name']}")
    return _webhook_info(db.one("SELECT * FROM company_apis WHERE id = ?", (api_id,)), request)


@router.post("/api/company/apis/{api_id}/webhook/test")
def webhook_test(api_id: int, request: Request, u: dict = Depends(manager)):
    """회신 시험: 저장된 서명 키로 예시 회신을 서명하고 서명 검증을 거쳐 본다 (접수 기록은 바꾸지 않음).
    업체 개발자가 만든 서명과 비교할 수 있게 계산한 값을 함께 돌려준다."""
    a = _my_api(api_id, u)
    info = _webhook_info(a, request)
    if not info["secret"]:
        return {"ok": False, "error": "서명 키를 풀 수 없습니다. 키를 다시 발급하세요."}
    body = json.dumps({**info["sample"], "receipt_no": "TEST-0001"}, ensure_ascii=False).encode("utf-8")
    ts = str(int(time.time()))
    sig = svc.sign(info["secret"], ts, body)
    return {"ok": svc.verify(info["secret"], ts, sig, body), "timestamp": ts, "body": body.decode("utf-8"), "signature": sig}


@router.get("/api/company/as-requests")
def company_as_requests(u: dict = Depends(manager)):
    c = my_company(u)
    rows = db.all("""SELECT r.*, u.name AS customer_name, u.role <> 'customer' AS internal FROM as_requests r
                     JOIN users u ON u.id = r.customer_id WHERE r.company_id = ? ORDER BY r.id DESC""", (c["id"],))
    return [{**svc.view(r, company_name=c["name"]), "customer_name": r["customer_name"], "internal": r["internal"]}
            for r in rows]


# ============================================================ 고객: 접수 팝업·사이드바

def _intake_target(cid: int, u: dict) -> tuple[dict, dict, dict]:
    v = _my_conv(cid, u)
    company = db.one("SELECT * FROM companies WHERE id = ?", (v["company_id"],))
    api = svc.intake_api(company) if company and company["status"] == "active" else None
    if not api:
        raise HTTPException(409, "이 업체는 지금 채팅 AS 접수를 받지 않습니다. 안내된 연락처로 문의해 주세요.")
    return v, company, api


@router.get("/api/customer/conversations/{cid}/as-intake")
async def intake_form(cid: int, u: dict = Depends(customer)):
    """접수 팝업: 보낼 항목, 미리 채운 값(제품·증상만), 개인정보 제3자 제공 동의 문구.
    이름·연락처·주소는 미리 채우지 않는다 (회원 정보 불러오기는 고객이 고른다: member 값)."""
    _v, company, api = _intake_target(cid, u)
    pre = await run_in_threadpool(svc.summarize, company, cid)
    member = {"name": u.get("name") or "", "phone": u.get("phone") or ""}
    fields = [{**svc.FIELD_BY_KEY[f["key"]], "required": f["required"],
               "value": pre.get(f["key"], "") if not svc.FIELD_BY_KEY[f["key"]]["personal"] else "",
               "member": member.get(f["key"], "")}
              for f in svc.field_map(api)]
    return {"company": {"id": company["id"], "name": company["name"]}, "api_name": api["name"], "fields": fields,
            "consent": svc.consent(company, api), "photo_max_mb": PHOTO_MAX_MB}


@router.post("/api/customer/conversations/{cid}/as-intake")
async def submit_intake(cid: int, values: str = Form("{}"), consent: bool = Form(False),
                        photo: UploadFile | None = File(default=None), u: dict = Depends(customer)):
    """접수 대행: 업체 API 로 전달 → 접수번호. 실패하면 안내 문구로 대신 안내한다 (ok: false)."""
    v, company, api = _intake_target(cid, u)
    if not consent:
        raise HTTPException(400, "개인정보 제3자 제공에 동의해야 접수할 수 있습니다.")
    try:
        vals = json.loads(values or "{}")
    except ValueError:
        raise HTTPException(400, "입력 형식이 잘못되었습니다.") from None
    if not isinstance(vals, dict):
        raise HTTPException(400, "입력 형식이 잘못되었습니다.")
    vals = {k: str(vals.get(k) or "")[:2000] for k in svc.FIELD_BY_KEY if k != "photo"}
    photo_obj = None
    if photo and photo.filename:
        ext = Path(photo.filename).suffix.lower()
        if ext not in config.get()["upload"]["chat_image_exts"]:
            raise HTTPException(400, "사진은 png, jpg, webp만 첨부할 수 있습니다.")
        data = await photo.read()
        if len(data) > PHOTO_MAX_MB * 2**20:
            raise HTTPException(400, f"사진은 {PHOTO_MAX_MB}MB까지 첨부할 수 있습니다.")
        photo_obj = svc.photo_payload(f"photo{ext}", photo.content_type or "image/jpeg", data)
        del data
    try:
        body = svc.build_payload(api, vals, photo_obj)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    kept = {"product": vals.get("product", "")[:200] or None, "symptom": vals.get("symptom", "")[:1000] or None,
            "contact_masked": svc.mask_phone(vals.get("phone", "")) or None}
    del vals, photo_obj   # 개인정보는 body 하나에만 남고, 전달이 끝나면 함수와 함께 사라진다
    return await run_in_threadpool(_deliver, v, company, api, u, body, kept)


def _deliver(v: dict, company: dict, api: dict, u: dict, body: dict, kept: dict) -> dict:
    t0 = time.perf_counter()
    try:
        receipt, _data, _status = svc.call_vendor(api, body)
    except svc.VendorError as e:
        audit.log("as.intake", user=u, target=f"company:{company['id']} conversation:{v['id']}", result="fail",
                  detail=str(e), latency_ms=int((time.perf_counter() - t0) * 1000))
        return {"ok": False, "error": str(e),
                "guide": (company.get("as_guide") or company.get("fallback_message") or "").strip()}
    finally:
        body.clear()   # 업체로 보낸 개인정보는 남기지 않는다
    ms = int((time.perf_counter() - t0) * 1000)
    now = db.now()
    exists = db.one("SELECT id FROM as_requests WHERE company_id = ? AND receipt_no = ?", (company["id"], receipt))
    if exists:
        audit.log("as.intake", user=u, target=f"company:{company['id']}", result="fail", detail=f"중복 접수번호 {receipt}")
        return {"ok": False, "error": f"업체가 이미 쓰인 접수번호({receipt})를 돌려주었습니다. 업체에 확인해 주세요.",
                "guide": (company.get("as_guide") or "").strip()}
    rid = db.insert("as_requests", {
        "company_id": company["id"], "customer_id": u["id"], "conversation_id": v["id"], "api_id": api["id"],
        "receipt_no": receipt, "status": "received", **kept,
        "history": db.jdump([{"status": "received", "at": now}]), "customer_seen": True, "created_at": now, "updated_at": now})
    content = (f"AS 접수가 완료되었습니다.\n\n- 접수번호: **{receipt}**\n- 접수처: {company['name']}\n\n"
               "처리 결과는 업체가 알려 오면 메뉴의 **AS 접수**에서 확인할 수 있어요.")
    mid = db.insert("messages", {"conversation_id": v["id"], "role": "assistant", "content": content,
                                 "trace": db.jdump([{"tool": "as_intake", "label": "AS 접수 대행", "args": {}, "ok": True,
                                                     "ms": ms, "summary": f"{api['name']} → 접수번호 {receipt}"}]),
                                 "latency_ms": ms, "created_at": now})
    db.update("conversations", v["id"], {"updated_at": now})
    audit.log("as.intake", user=u, target=f"company:{company['id']} {company['name']}", detail=f"접수번호 {receipt}",
              latency_ms=ms)
    row = db.one("SELECT * FROM as_requests WHERE id = ?", (rid,))
    return {"ok": True, "request": svc.view(row, company_name=company["name"]),
            "message": message_view(db.one("SELECT * FROM messages WHERE id = ?", (mid,)))}


@router.get("/api/customer/as-requests")
def my_as_requests(u: dict = Depends(customer)):
    rows = db.all("""SELECT r.*, c.name AS company_name FROM as_requests r JOIN companies c ON c.id = r.company_id
                     WHERE r.customer_id = ? ORDER BY r.updated_at DESC, r.id DESC""", (u["id"],))
    return [svc.view(r) for r in rows]


@router.get("/api/customer/as-requests/{rid}")
def my_as_request(rid: int, u: dict = Depends(customer)):
    """상세. 열어 보면 새 회신 표시(점)를 지운다."""
    r = db.one("""SELECT r.*, c.name AS company_name FROM as_requests r JOIN companies c ON c.id = r.company_id
                  WHERE r.id = ? AND r.customer_id = ?""", (rid, u["id"]))
    if not r:
        raise HTTPException(404, "AS 접수 내역이 없습니다.")
    if not r["customer_seen"]:
        db.update("as_requests", rid, {"customer_seen": True})
    if r["conversation_id"] and not db.one("SELECT id FROM conversations WHERE id = ?", (r["conversation_id"],)):
        r["conversation_id"] = None   # 상담을 지운 경우 [관련 상담 보기]를 숨긴다
    return svc.view(r)


# ============================================================ 업체 시스템 → 결과 회신

@router.post(WEBHOOK_PATH)
async def as_result(company_id: int, request: Request):
    """업체 시스템이 AS 처리 결과를 알려 준다. 헤더 X-VOC-Timestamp, X-VOC-Signature 로 서명을 확인한다.
    본문: {"receipt_no", "status": received|in_progress|done|canceled, "result"?, "charge"?(무상·유상), "cost"?}"""
    raw = await request.body()
    if len(raw) > 64 * 1024:
        raise HTTPException(413, "본문이 너무 큽니다.")
    ts, sig = request.headers.get("X-VOC-Timestamp", ""), request.headers.get("X-VOC-Signature", "")
    ok = False
    for a in db.all("SELECT id, webhook_secret FROM company_apis WHERE company_id = ? AND webhook_secret IS NOT NULL",
                    (company_id,)):
        try:
            if svc.verify(secrets.decrypt(a["webhook_secret"]), ts, sig, raw):
                ok = True
                break
        except secrets.SecretError:
            continue
    if not ok:
        audit.log("as.result", target=f"company:{company_id}", result="fail", level="WARN", detail="서명 불일치 또는 시각 초과")
        raise HTTPException(401, "서명이 맞지 않거나 시각이 허용 범위를 벗어났습니다.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(400, "본문은 JSON 이어야 합니다.") from None
    if not isinstance(payload, dict) or not str(payload.get("receipt_no") or "").strip():
        raise HTTPException(400, "receipt_no 가 필요합니다.")
    row = db.one("SELECT * FROM as_requests WHERE company_id = ? AND receipt_no = ?",
                 (company_id, str(payload["receipt_no"]).strip()))
    if not row:
        raise HTTPException(404, "해당 접수번호가 없습니다.")
    try:
        upd = svc.merge_result(row, payload)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if upd is None:
        return {"ok": True, "applied": False}   # 같은 회신이 다시 옴: 한 번만 반영
    db.update("as_requests", row["id"], upd)
    audit.log("as.result", target=f"company:{company_id} as:{row['id']}",
              detail=f"접수번호 {row['receipt_no']} → {svc.STATUSES[upd['status']]}")
    return {"ok": True, "applied": True}


# ============================================================ 개발 환경: 데모 업체 API

@router.post("/api/dev/fake-vendor/as/{company_id}")
async def fake_vendor(company_id: int, request: Request):
    """데모용 업체 접수 API (as_intake.dev 일 때만). 받은 내용은 저장하지 않는다.
    접수번호를 돌려주고, 시험 호출(X-VOC-Test)이 아니면 잠시 뒤 '처리 중' → '완료'를 서명해 회신한다."""
    if not svc.cfg()["dev"]:
        raise HTTPException(404, "Not Found")
    try:
        await request.json()
    except ValueError:
        raise HTTPException(400, "JSON 본문이 필요합니다.") from None
    receipt = f"DEMO-{datetime.now():%y%m%d}-{random.randint(0, 0xFFFF):04X}"
    if request.headers.get("X-VOC-Test") != "1":
        url = str(request.base_url).rstrip("/") + WEBHOOK_PATH.format(company_id=company_id)
        threading.Thread(target=_demo_callbacks, args=(company_id, receipt, url), daemon=True).start()
    return {"result": "ok", "data": {"receipt_no": receipt, "message": "AS 접수가 완료되었습니다 (데모 업체)."}}


def _demo_callbacks(company_id: int, receipt: str, url: str) -> None:
    api = db.one("""SELECT webhook_secret FROM company_apis WHERE company_id = ? AND purpose = 'as_intake' AND enabled
                    ORDER BY id DESC LIMIT 1""", (company_id,))
    if not api:
        return
    secret = secrets.decrypt(api["webhook_secret"])
    d1, d2 = (list(svc.cfg()["demo_delays_s"]) + [8, 20])[:2]
    steps = [(d1, {"status": "in_progress", "result": "접수 내용을 확인했습니다. 담당 기사가 배정되어 곧 연락드립니다."}),
             (max(0, d2 - d1), {"status": "done", "result": "점검 결과 부품 교체로 수리를 마쳤습니다.", "charge": "무상", "cost": 0})]
    for delay, body in steps:
        time.sleep(delay)
        raw = json.dumps({"receipt_no": receipt, **body}, ensure_ascii=False).encode("utf-8")
        ts = str(int(time.time()))
        try:
            httpx.post(url, content=raw, timeout=10, headers={"Content-Type": "application/json", "X-VOC-Timestamp": ts,
                                                               "X-VOC-Signature": svc.sign(secret, ts, raw)})
        except httpx.HTTPError:
            return
