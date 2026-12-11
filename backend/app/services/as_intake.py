"""AS 접수 대행·안내 (플랜 v4, report/2026-12-11-as-intake.md).

    고객 문의 → 자가진단(매뉴얼 검색)
       └ 해결 안 됨 / 수리·AS 요청 (detect)
            ├ 경로 A: tools 에 external_api + AS 접수용 API 등록 + 로그인 고객
            │     → [AS 접수하기] 카드 → 팝업·제3자 제공 동의 → 업체 API 호출(call_vendor) → 접수번호
            │     → 개인정보는 전달 후 바로 폐기 (as_requests 에는 가린 연락처·증상 요약만)
            │     → 업체가 결과를 회신(webhook, verify) → 사이드바 "AS 접수"
            └ 경로 B: 업체 AS 안내 문구(as_guide)를 채팅으로 안내 (비회원·API 장애 포함)

AS 처리 자체는 업체가 한다. 이 모듈은 판단·전달·검증만 한다.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import re
import socket
import time
from typing import Any
from urllib.parse import urlsplit

import httpx

from .. import config, db
from . import ai, secrets

# 업체 API에 보낼 수 있는 표준 항목. personal = 개인정보 (팝업에서 미리 채우지 않고, 전달 후 폐기)
STANDARD_FIELDS: list[dict] = [
    {"key": "name", "label": "이름", "personal": True, "type": "text"},
    {"key": "phone", "label": "연락처", "personal": True, "type": "tel"},
    {"key": "address", "label": "주소", "personal": True, "type": "text"},
    {"key": "product", "label": "제품·모델", "personal": False, "type": "text"},
    {"key": "purchase_date", "label": "구매일", "personal": False, "type": "date"},
    {"key": "symptom", "label": "증상", "personal": False, "type": "textarea"},
    {"key": "photo", "label": "사진", "personal": True, "type": "file"},
]
FIELD_BY_KEY = {f["key"]: f for f in STANDARD_FIELDS}
STATUSES = {"received": "접수", "in_progress": "처리 중", "done": "완료", "canceled": "취소"}
_STATUS_ALIASES = {"접수": "received", "처리중": "in_progress", "처리 중": "in_progress", "진행중": "in_progress",
                   "완료": "done", "취소": "canceled", "cancelled": "canceled", "processing": "in_progress",
                   "completed": "done", "accepted": "received"}
METHODS = ("POST", "PUT", "PATCH", "GET")
AUTH_TYPES = ("none", "bearer", "header")


class VendorError(RuntimeError):
    """업체 API 호출 실패. 메시지는 화면에 그대로 보여도 되는 문장 (개인정보 없음)."""


def cfg() -> dict:
    return {"dev": False, "timeout_s": 10, "max_response_kb": 1024, "retries": 1, "webhook_tolerance_s": 300,
            "demo_delays_s": [8, 20], **(config.get().get("as_intake") or {})}


# ============================================================ AS 의도 판단

_AS = r"(?<![A-Za-z])a\s*/?\s*s(?![A-Za-z])|에이에스"
AS_RE = re.compile(rf"수리|{_AS}|고장|교환|접수|보증|무상|유상|서비스\s*센터|출장|기사님?|방문\s*점검|점검\s*(?:요청|신청|받)", re.I)
DIRECT_RE = re.compile(
    rf"접수|수리\s*(?:요청|신청|받|맡|해\s*주|가능)|(?:{_AS})\s*(?:요청|신청|받|접수|해\s*주|가능|문의)|"
    r"출장|기사님?\s*(?:불러|보내|방문|와)|방문\s*(?:수리|점검)", re.I)
# AS 기준(보증·무상·유상·비용·접수 방법·연락처)을 묻는 말: 매뉴얼에 없어도 되묻지 않고 업체 안내 문구로 답한다
POLICY_RE = re.compile(r"보증|무상|유상|비용|요금|얼마|기간|접수\s*(?:방법|하려면|어디)|어디로|어떻게\s*(?:접수|신청|맡)|"
                       r"연락처|전화\s*번호|메일|이메일", re.I)
RETRY_RE = re.compile(r"(?:그래도|여전히|계속|아직도?|해\s*봤는데|했는데도?|해도).{0,15}"
                      r"(?:안\s?(?:돼|되|나|켜|작동)|똑같|그대로|증상|문제)")


def _guide_first(t: str) -> bool:
    return bool(DIRECT_RE.search(t) or (AS_RE.search(t) and POLICY_RE.search(t)))


def detect(text: str, history: list[dict] | None = None) -> tuple[bool, bool]:
    """(AS 의도, AS 안내 먼저). 안내 먼저 = 수리·접수를 바로 원하거나, AS 기준(보증·무상·비용 등)을 묻거나,
    자가진단 뒤에도 해결되지 않음 → 되묻지 않고 업체 AS 안내로 답한다. 그 밖의 고장 문의는 자가진단을 먼저 한다.

    history: 이전 대화 [{role, content}] 오래된 순. AS 대화 중 이어지는 답(구매일 등)도 AS 의도로 본다.
    """
    t = text or ""
    recent = (history or [])[-6:]
    retry = any(m.get("role") == "assistant" for m in recent) and bool(RETRY_RE.search(t))
    if AS_RE.search(t) or retry:
        return True, _guide_first(t) or retry
    last_users = [m.get("content") or "" for m in recent if m.get("role") == "user"][-2:]
    if any(AS_RE.search(u) for u in last_users):
        return True, any(_guide_first(u) for u in last_users) or bool(POLICY_RE.search(t))
    return False, False


def intake_api(company: dict) -> dict | None:
    """경로 A 에 쓸 접수 API (외부 API 사용 스위치가 켜져 있고, AS 접수 용도로 켜 둔 API). 없으면 None → 경로 B."""
    if "external_api" not in db.jload(company.get("tools"), []):
        return None
    return db.one("""SELECT * FROM company_apis WHERE company_id = ? AND purpose = 'as_intake' AND enabled
                     ORDER BY id DESC LIMIT 1""", (company["id"],))


def guide_block(company: dict, *, direct: bool, api: dict | None, guest: bool) -> str:
    """AS 의도가 있을 때 시스템 프롬프트에 붙이는 업체 안내 문구와 지침."""
    guide = (company.get("as_guide") or "").strip()
    if not guide and not api:
        return ""
    lines = []
    if guide:
        lines += ["[AS 안내 — 업체가 등록한 문구]", guide, ""]
    lines += ["[AS 안내 지침]",
              "- 고객이 수리·접수를 요청했거나 AS 기준을 물었거나 자가 조치로 해결되지 않았으므로, AS 안내를 먼저 한다." if direct else
              "- 고장·오류 문의는 먼저 매뉴얼 근거로 해 볼 수 있는 조치를 안내하고, 해결되지 않으면 AS 안내를 전한다.",
              "- AS 기간, 무상·유상 기준, 접수 방법, 전화번호, 메일은 위 문구와 업체 정보에 있는 내용만 말한다. 없는 번호·주소·금액·기간을 지어내지 않는다.",
              "- 무상·유상은 '안내 기준상 ~에 해당할 수 있습니다'처럼 말하고, 최종 판정은 업체가 한다고 덧붙인다. 판단에 구매 시점이 필요하면 고객에게 묻는다."]
    if api:
        lines.append("- 이 업체는 채팅에서 AS 접수를 대신 할 수 있다. 접수 버튼은 화면이 답변 아래에 따로 보여 준다. "
                     "답변 본문에 버튼 이름이나 [ ] 표시를 쓰지 말고, 안내 끝에 "
                     + ("\"로그인하시면 아래 버튼으로 바로 접수하실 수 있어요.\"처럼 한 문장만 존댓말로 덧붙인다." if guest
                        else "\"아래 버튼으로 바로 접수하실 수 있어요.\"처럼 한 문장만 존댓말로 덧붙인다."))
    return "\n".join(lines)


def card(api: dict, *, conv_id: int | None) -> dict:
    """답변 아래에 붙는 [AS 접수하기] 카드. conv_id None = 비회원(로그인 안내), 0 = 업체 종합 테스트(미리보기)."""
    return {"type": "as_intake", "api_name": api["name"],
            "login_required": conv_id is None, "preview": conv_id == 0}


# ============================================================ 연락처 검증

# 경계는 ASCII 로만 본다: "010-1234-5678로"처럼 한글이 바로 붙어도 찾는다 (\w 는 한글도 포함)
PHONE_RE = re.compile(r"(?<![0-9A-Za-z-])(?:\d{2,4}[-.\s]\d{3,4}[-.\s]\d{3,4}|1\d{3}[-.\s]\d{4}|0\d{8,10})(?![0-9A-Za-z-])")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
REMOVED = "(안내된 연락처를 확인해 주세요)"


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def scrub_contacts(answer: str, allowed_texts: list[str]) -> tuple[str, int]:
    """답변의 전화번호·메일 중 업체가 등록한 글(allowed_texts)에 없는 것을 지운다. (고친 답변, 지운 개수).
    작은 모델이 번호를 지어내는 것을 막는 장치다."""
    src = "\n".join(t for t in allowed_texts if t)
    phones = {_digits(m) for m in PHONE_RE.findall(src)}
    emails = {m.lower() for m in EMAIL_RE.findall(src)}
    removed = 0

    def phone(m: re.Match) -> str:
        nonlocal removed
        if _digits(m.group(0)) in phones:
            return m.group(0)
        removed += 1
        return REMOVED

    def email(m: re.Match) -> str:
        nonlocal removed
        if m.group(0).lower() in emails:
            return m.group(0)
        removed += 1
        return REMOVED

    out = EMAIL_RE.sub(email, PHONE_RE.sub(phone, answer or ""))
    return out, removed


def company_texts(company: dict) -> list[str]:
    return [company.get(k) or "" for k in ("as_guide", "phone", "email", "fallback_message", "greeting",
                                             "description", "persona", "address")]


def mask_phone(phone: str) -> str:
    d = _digits(phone or "")
    if len(d) < 7:
        return ""
    return f"{d[:3]}-****-{d[-4:]}"


# ============================================================ 업체 API 등록·호출

def field_map(api: dict) -> list[dict]:
    """[{key, field, required}] — 표준 항목 → 업체 필드 이름. 알 수 없는 key 는 버린다."""
    out = []
    for f in db.jload(api.get("field_map"), []) or []:
        if isinstance(f, dict) and f.get("key") in FIELD_BY_KEY and str(f.get("field") or "").strip():
            out.append({"key": f["key"], "field": str(f["field"]).strip(), "required": bool(f.get("required"))})
    return out


def check_url(url: str, *, resolve: bool = True) -> None:
    """서버가 대신 부르는 주소 검사 (SSRF 방지). https 만, 내부망 주소 금지.
    개발 환경(as_intake.dev)은 http 와 내 PC(127.0.0.1·localhost) 주소를 허용한다 (데모 업체 API)."""
    dev = bool(cfg()["dev"])
    p = urlsplit((url or "").strip())
    if p.scheme != "https" and not (dev and p.scheme == "http"):
        raise ValueError("https:// 로 시작하는 주소만 등록할 수 있습니다." + (" (개발 환경은 http 도 허용)" if dev else ""))
    host = p.hostname
    if not host:
        raise ValueError("주소에 호스트가 없습니다.")
    if p.username or p.password:
        raise ValueError("주소에 계정 정보를 넣을 수 없습니다. 인증은 '인증 방식'에 입력하세요.")
    try:
        ips = [ipaddress.ip_address(host)]
    except ValueError:
        if not resolve:
            return
        try:
            ips = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in socket.getaddrinfo(host, p.port or 443)]
        except socket.gaierror as e:
            raise ValueError(f"주소를 찾을 수 없습니다: {host}") from e
    for ip in ips:
        if dev and ip.is_loopback:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise ValueError("내부망 주소는 호출할 수 없습니다.")


def _set_path(obj: dict, path: str, value: Any) -> None:
    keys = path.split(".")
    for k in keys[:-1]:
        obj = obj.setdefault(k, {})
    obj[keys[-1]] = value


def get_path(obj: Any, path: str) -> Any:
    """'data.receipt_no', 'items.0.id' 처럼 점으로 이은 경로의 값."""
    for k in (path or "").split("."):
        if not k:
            continue
        if isinstance(obj, dict):
            obj = obj.get(k)
        elif isinstance(obj, list) and k.isdigit() and int(k) < len(obj):
            obj = obj[int(k)]
        else:
            return None
    return obj


def build_payload(api: dict, values: dict[str, Any], photo: dict | None = None) -> dict:
    """팝업 입력값 → 업체 API 요청 본문. 필수 항목이 비면 ValueError."""
    body: dict = {}
    for f in field_map(api):
        v = photo if f["key"] == "photo" else values.get(f["key"])
        if isinstance(v, str):
            v = v.strip()
        if not v:
            if f["required"]:
                raise ValueError(f"{FIELD_BY_KEY[f['key']]['label']} 항목을 입력하세요.")
            continue
        _set_path(body, f["field"], v)
    return body


def photo_payload(filename: str, content_type: str, data: bytes) -> dict:
    return {"filename": filename, "content_type": content_type, "base64": base64.b64encode(data).decode("ascii")}


def _headers(api: dict, *, test: bool) -> dict:
    h = {"Accept": "application/json", "User-Agent": "AI-VOC/0.1 (AS intake)"}
    if test:
        h["X-VOC-Test"] = "1"
    secret = secrets.decrypt(api.get("auth_secret"))
    if api.get("auth_type") == "bearer" and secret:
        h["Authorization"] = f"Bearer {secret}"
    elif api.get("auth_type") == "header" and secret:
        h[(api.get("auth_header") or "X-API-Key").strip()] = secret
    return h


def call_vendor(api: dict, body: dict, *, test: bool = False) -> tuple[str, Any, int]:
    """업체 API 호출 → (접수번호, 응답 JSON, HTTP 상태). 리다이렉트는 따라가지 않는다.
    연결 실패·5xx 는 retries 번 다시 시도하고, 4xx 는 바로 실패한다."""
    c = cfg()
    check_url(api["url"])
    method = (api.get("method") or "POST").upper()
    if method not in METHODS:
        raise VendorError(f"지원하지 않는 메서드입니다: {method}")
    try:
        headers = _headers(api, test=test)
    except secrets.SecretError as e:
        raise VendorError(str(e)) from e
    limit = int(c["max_response_kb"]) * 1024
    last = "업체 API를 호출하지 못했습니다."
    for attempt in range(int(c["retries"]) + 1):
        try:
            with httpx.Client(timeout=float(c["timeout_s"]), follow_redirects=False) as client:
                kw = {"params": {k: v for k, v in body.items() if not isinstance(v, (dict, list))}} if method == "GET" else {"json": body}
                with client.stream(method, api["url"], headers=headers, **kw) as r:
                    raw = b""
                    for chunk in r.iter_bytes():
                        raw += chunk
                        if len(raw) > limit:
                            raise VendorError(f"업체 API 응답이 너무 큽니다 ({c['max_response_kb']}KB 초과).")
                    status = r.status_code
        except httpx.TimeoutException:
            last = f"업체 API 응답이 {c['timeout_s']}초 안에 오지 않았습니다."
            continue
        except httpx.TransportError as e:
            last = f"업체 API에 연결하지 못했습니다 ({type(e).__name__})."
            continue
        if status >= 500:
            last = f"업체 API 오류 (HTTP {status})"
            continue
        if 300 <= status < 400:
            raise VendorError(f"업체 API가 다른 주소로 이동하라고 응답했습니다 (HTTP {status}). 최종 주소를 등록하세요.")
        if status >= 400:
            raise VendorError(f"업체 API가 접수를 거절했습니다 (HTTP {status}).")
        try:
            data = json.loads(raw.decode("utf-8") or "null")
        except (UnicodeDecodeError, ValueError) as e:
            raise VendorError("업체 API 응답이 JSON 이 아닙니다.") from e
        receipt = get_path(data, api.get("receipt_path") or "receipt_no")
        if receipt in (None, "") or isinstance(receipt, (dict, list)):
            raise VendorError(f"응답에서 접수번호를 찾지 못했습니다 (위치: {api.get('receipt_path') or 'receipt_no'}).")
        return str(receipt)[:100], data, status
    raise VendorError(last)


TEST_VALUES = {"name": "[테스트] 홍길동", "phone": "010-0000-0000", "address": "[테스트] 서울특별시 중구 세종대로 110",
               "product": "[테스트] 모델 TEST-100", "purchase_date": "2026-01-01", "symptom": "[테스트] AI VOC 연동 시험 호출입니다."}


def test_payload(api: dict) -> dict:
    photo = photo_payload("test.png", "image/png", base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="))
    return build_payload(api, TEST_VALUES, photo)


# ============================================================ 증상 요약 (팝업 미리 채우기)

def summarize(company: dict, conv_id: int) -> dict:
    """대화에서 제품·모델과 증상 요약을 뽑는다. 개인정보(연락처·메일)는 지운다. 실패하면 고객 말을 이어 붙인다."""
    rows = db.all("""SELECT role, content FROM messages WHERE conversation_id = ? AND content IS NOT NULL AND content <> ''
                     ORDER BY id DESC LIMIT 12""", (conv_id,))
    rows = list(reversed(rows))
    users = [r["content"] for r in rows if r["role"] == "user"]
    fallback = {"product": "", "symptom": " / ".join(users[-3:])[:400]}
    out = fallback
    if ai.mode() != "fake" and rows:
        transcript = "\n".join(f"{'고객' if r['role'] == 'user' else '상담원'}: {r['content'][:600]}" for r in rows)
        try:
            msg = ai.chat([
                {"role": "system", "content": "상담 대화에서 AS 접수에 쓸 정보를 JSON 하나로만 답한다: "
                 '{"product": "제품명·모델명 (대화에 없으면 빈 문자열)", "symptom": "증상과 고객이 이미 해 본 조치를 2~3문장으로"}. '
                 "대화에 없는 내용은 쓰지 않는다. 이름·연락처·주소·메일은 쓰지 않는다."},
                {"role": "user", "content": transcript}], company_id=company["id"], tool_tag="as-summary")
            m = re.search(r"\{.*\}", msg.get("content") or "", re.S)
            got = json.loads(m.group(0)) if m else {}
            out = {"product": str(got.get("product") or "")[:100], "symptom": str(got.get("symptom") or "")[:600]
                   or fallback["symptom"]}
        except (ai.AIError, ValueError):
            out = fallback
    return {k: EMAIL_RE.sub("", PHONE_RE.sub("", v)).strip() for k, v in out.items()}


def consent(company: dict, api: dict) -> dict:
    labels = [FIELD_BY_KEY[f["key"]]["label"] for f in field_map(api)]
    return {"recipient": company["name"], "items": labels, "purpose": "AS 접수 및 처리 결과 안내",
            "retention": f"{company['name']}의 개인정보 처리방침에 따름. AI VOC는 전달 직후 입력 내용을 폐기합니다."}


# ============================================================ 결과 회신 (webhook)

def sign(secret: str, timestamp: str, body: bytes) -> str:
    """회신 서명: HMAC-SHA256(서명 키, "{timestamp}.{본문}") → 'sha256=<hex>'."""
    return "sha256=" + hmac.new(secret.encode("utf-8"), timestamp.encode("ascii") + b"." + body, hashlib.sha256).hexdigest()


def verify(secret: str, timestamp: str, signature: str, body: bytes, *, now: float | None = None) -> bool:
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return False
    if abs((now or time.time()) - ts) > int(cfg()["webhook_tolerance_s"]):
        return False
    return hmac.compare_digest(sign(secret, str(ts), body), signature or "")


def normalize_status(s: Any) -> str | None:
    s = str(s or "").strip()
    if s in STATUSES:
        return s
    return _STATUS_ALIASES.get(s) or _STATUS_ALIASES.get(s.lower())


def merge_result(row: dict, payload: dict) -> dict | None:
    """회신 내용을 접수 기록에 반영할 값. 같은 상태·내용이 다시 오면 None (중복 회신은 한 번만 반영)."""
    status = normalize_status(payload.get("status"))
    if not status:
        raise ValueError("status 는 received·in_progress·done·canceled 중 하나여야 합니다.")
    result = str(payload.get("result") or "").strip()[:1000] or None
    charge = str(payload.get("charge") or "").strip()[:20] or None   # 무상·유상
    cost = payload.get("cost")
    cost = int(cost) if isinstance(cost, (int, float)) or (isinstance(cost, str) and cost.isdigit()) else None
    history = db.jload(row.get("history"), []) or []
    if row.get("status") == status and (row.get("result") or None) == result and (row.get("charge") or None) == charge \
            and row.get("cost") == cost:
        return None
    history.append({"status": status, "at": db.now(), **({"result": result} if result else {})})
    return {"status": status, "result": result, "charge": charge, "cost": cost, "history": db.jdump(history[-30:]),
            "customer_seen": False, "updated_at": db.now()}


def view(row: dict, *, company_name: str | None = None) -> dict:
    return {"id": row["id"], "company_id": row["company_id"], "company_name": company_name or row.get("company_name"),
            "conversation_id": row.get("conversation_id"), "receipt_no": row["receipt_no"], "status": row["status"],
            "status_label": STATUSES.get(row["status"], row["status"]), "product": row.get("product"),
            "symptom": row.get("symptom"), "contact_masked": row.get("contact_masked"), "result": row.get("result"),
            "charge": row.get("charge"), "cost": row.get("cost"), "history": db.jload(row.get("history"), []),
            "customer_seen": bool(row.get("customer_seen", True)), "created_at": row.get("created_at"),
            "updated_at": row.get("updated_at")}
