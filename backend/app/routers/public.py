"""비로그인 공개 API — 대문 화면(업체 선택 목록, 라우팅 AI)과 비회원 업체 상담이 로그인 전에 쓴다."""
from __future__ import annotations

import json
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from .. import config, db
from ..services import agent, audit

router = APIRouter(prefix="/api/public", tags=["public"])

# 감사 로그에 남길 비회원 (users 테이블에 없음)
GUEST = {"id": None, "role": "guest", "name": "비회원"}
_recent: dict[str, deque] = defaultdict(deque)  # IP → 최근 1분 메시지 시각 (프로세스 메모리, 재시작하면 초기화)


@router.get("/companies")
def companies():
    """운영 중인 업체 목록. 상담 화면 첫 인사(greeting)까지 보여 주려고 함께 내려준다."""
    rows = db.all("""SELECT id, name, category, description, phone, open_time, close_time, closed_days, greeting, tools
                     FROM companies WHERE status = 'active' ORDER BY category, id""")
    for r in rows:
        r["tools"] = db.jload(r["tools"], [])
        r["closed_days"] = db.jload(r["closed_days"], [])  # 0=월 … 6=일 (상담 가능 여부 표시용)
    return rows


def _limits() -> dict:
    return {"per_minute": 20, "max_chars": 1000, "max_history": 12, **(config.get().get("guest_chat") or {})}


def _rate_limit(ip: str, per_minute: int) -> None:
    now, q = time.monotonic(), _recent[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= per_minute:
        raise HTTPException(429, "메시지를 너무 자주 보냈습니다. 잠시 후 다시 시도해 주세요.")
    q.append(now)


def _clean_history(raw: str, max_items: int, max_chars: int) -> list[dict]:
    """화면이 보낸 이전 대화를 검사한다. 역할·글자 수를 제한하고, trace 는 추가 정보 요청(clarify)만 남긴다."""
    try:
        items = json.loads(raw or "[]")
    except ValueError:
        raise HTTPException(400, "대화 이력 형식이 잘못되었습니다.") from None
    if not isinstance(items, list):
        raise HTTPException(400, "대화 이력 형식이 잘못되었습니다.")
    out = []
    for h in items[-max_items:]:
        if not isinstance(h, dict) or h.get("role") not in ("user", "assistant") or not isinstance(h.get("content"), str):
            continue
        item = {"role": h["role"], "content": h["content"][: max_chars * 4]}  # 답변은 고객 메시지보다 길 수 있음
        if h["role"] == "assistant" and isinstance(h.get("trace"), list):
            item["trace"] = [t for t in h["trace"] if isinstance(t, dict) and t.get("tool") == "clarify"][-1:]
        out.append(item)
    return out


@router.post("/companies/{company_id}/chat")
async def guest_chat(company_id: int, request: Request, text: str = Form(""), history: str = Form("[]"),
                     image: UploadFile | None = File(default=None)):
    """비회원 업체 상담. 대화를 저장하지 않는다 — 화면이 이전 대화(history)를 함께 보내고, 답변만 돌려받는다."""
    lim = _limits()
    company = db.one("SELECT * FROM companies WHERE id = ?", (company_id,))
    if not company:
        raise HTTPException(404, "상담할 수 없는 업체입니다.")
    if company["status"] != "active":
        raise HTTPException(403, "현재 상담이 중지된 업체입니다.")
    text = text.strip()
    if len(text) > lim["max_chars"]:
        raise HTTPException(400, f"메시지는 {lim['max_chars']}자까지 보낼 수 있습니다.")
    past = _clean_history(history, lim["max_history"], lim["max_chars"])
    has_image = bool(image and image.filename)
    if not text and not has_image:
        raise HTTPException(400, "메시지를 입력하세요.")
    _rate_limit(request.client.host if request.client else "-", lim["per_minute"])

    img_path: Path | None = None
    if has_image:
        ext = Path(image.filename).suffix.lower()
        if ext not in config.get()["upload"]["chat_image_exts"]:
            raise HTTPException(400, "이미지(png, jpg, webp)만 첨부할 수 있습니다.")
        img_path = config.upload_dir() / "guest-tmp" / f"{uuid.uuid4().hex}{ext}"  # 답변 후 바로 지운다
        img_path.parent.mkdir(parents=True, exist_ok=True)
        img_path.write_bytes(await image.read())

    t0 = time.perf_counter()
    try:
        r = agent.respond(company, GUEST, None, text, img_path, history=past)
    except Exception as e:  # noqa: BLE001
        audit.log("chat.message", user=GUEST, target=f"company:{company['id']}", result="fail", detail=f"비회원 · {e}")
        r = {"content": "일시적인 오류로 답변하지 못했습니다. 잠시 후 다시 시도해 주세요.", "trace": [], "sources": [],
             "latency_ms": int((time.perf_counter() - t0) * 1000)}
    else:
        audit.log("chat.message", user=GUEST, target=f"company:{company['id']} {company['name']}",
                  detail="비회원 · 도구: " + (", ".join(t["tool"] for t in r["trace"]) or "없음"), latency_ms=r["latency_ms"])
    finally:
        if img_path:
            img_path.unlink(missing_ok=True)
    return {"id": 0, "role": "assistant", "content": r["content"], "trace": r["trace"], "sources": r["sources"],
            "latency_ms": r["latency_ms"], "image_url": None, "created_at": db.now()}
