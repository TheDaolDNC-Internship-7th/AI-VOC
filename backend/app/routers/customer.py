"""화면3: 업체 상담 채팅과 채팅 내역.
고객뿐 아니라 업체 사용자·시스템 관리자도 상담할 수 있다(내부 상담). 대화는 로그인한 사람 id로 저장되고,
업체 상담 현황에서 "내부"로 표시되며 대화 수 통계에서는 빠진다."""
from __future__ import annotations

import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import config, db
from ..deps import role
from ..services import agent, ai, audit, streaming

router = APIRouter(prefix="/api/customer", tags=["customer"])
customer = role("customer", "company", "admin")  # 상담하는 사람 (이름은 예전 그대로)


def message_view(m: dict) -> dict:
    return {**m, "trace": db.jload(m["trace"], []), "sources": db.jload(m["sources"], []), "cards": db.jload(m.get("cards"), []),
            "image_url": f"/api/files/{m['image_path']}" if m.get("image_path") else None}


@router.get("/companies")
def companies(q: str = "", category: str = "", _u: dict = Depends(customer)):
    where, params = ["status = 'active'"], []
    if q:
        where.append("(name LIKE ? OR description LIKE ?)")
        params += [f"%{q}%"] * 2
    if category:
        where.append("category = ?")
        params.append(category)
    rows = db.all(f"""SELECT id, name, category, description, address, phone, open_time, close_time, tools
                      FROM companies WHERE {' AND '.join(where)} ORDER BY id""", params)
    for r in rows:
        r["tools"] = db.jload(r["tools"], [])
    return rows


@router.get("/conversations")
def conversations(u: dict = Depends(customer)):
    return db.all("""SELECT v.id, v.title, v.company_id, c.name AS company_name, v.created_at, v.updated_at,
                            (SELECT content FROM messages m WHERE m.conversation_id = v.id ORDER BY m.id DESC LIMIT 1) AS last_message
                     FROM conversations v JOIN companies c ON c.id = v.company_id
                     WHERE v.customer_id = ? ORDER BY v.updated_at DESC""", (u["id"],))


class NewConvIn(BaseModel):
    company_id: int


@router.post("/conversations")
def new_conversation(body: NewConvIn, u: dict = Depends(customer)):
    c = db.one("SELECT * FROM companies WHERE id = ? AND status = 'active'", (body.company_id,))
    if not c:
        raise HTTPException(404, "상담할 수 없는 업체입니다.")
    now = db.now()
    cid = db.insert("conversations", {"company_id": c["id"], "customer_id": u["id"], "title": "새 상담",
                                      "created_at": now, "updated_at": now})
    greeting = c.get("greeting") or f"안녕하세요, {c['name']}입니다. 무엇을 도와드릴까요?"
    db.insert("messages", {"conversation_id": cid, "role": "assistant", "content": greeting,
                           "trace": db.jdump([{"tool": "greeting", "label": "디폴트 인사 메시지", "ok": True, "ms": 0}]),
                           "created_at": now})
    audit.log("chat.start", user=u, target=f"company:{c['id']} {c['name']}")
    return {"id": cid}


def _my_conv(cid: int, u: dict) -> dict:
    v = db.one("SELECT * FROM conversations WHERE id = ? AND customer_id = ?", (cid, u["id"]))
    if not v:
        raise HTTPException(404, "상담 내역 없음")
    return v


@router.get("/conversations/{cid}")
def conversation(cid: int, u: dict = Depends(customer)):
    v = _my_conv(cid, u)
    c = db.one("SELECT id, name, category, phone, tools FROM companies WHERE id = ?", (v["company_id"],))
    c["tools"] = db.jload(c["tools"], [])
    msgs = [message_view(m) for m in db.all("SELECT * FROM messages WHERE conversation_id = ? ORDER BY id", (cid,))]
    return {**v, "company": c, "messages": msgs}


class RenameIn(BaseModel):
    title: str


@router.patch("/conversations/{cid}")
def rename_conversation(cid: int, body: RenameIn, u: dict = Depends(customer)):
    """채팅 내역의 상담 제목 변경. 바꾼 제목은 첫 질문 자동 제목('새 상담'일 때만 붙음)으로 덮이지 않는다."""
    _my_conv(cid, u)
    title = body.title.strip()
    if not 1 <= len(title) <= 50:
        raise HTTPException(400, "제목은 1~50자로 입력하세요.")
    db.update("conversations", cid, {"title": title})
    audit.log("chat.rename", user=u, target=f"conversation:{cid}", detail=title)
    return {"id": cid, "title": title}


@router.delete("/conversations/{cid}")
def delete_conversation(cid: int, u: dict = Depends(customer)):
    _my_conv(cid, u)
    db.run("DELETE FROM conversations WHERE id = ?", (cid,))
    audit.log("chat.delete", user=u, target=f"conversation:{cid}")
    return {"ok": True}


@router.post("/conversations/{cid}/messages")
async def send(cid: int, text: str = Form(""), image: UploadFile | None = File(default=None),
               request_id: str = Form(""), stream: bool = Query(False, description="1 이면 답변을 NDJSON 줄로 흘려 보냄 (services/streaming)"),
               u: dict = Depends(customer)):
    v = _my_conv(cid, u)
    company = db.one("SELECT * FROM companies WHERE id = ?", (v["company_id"],))
    if company["status"] != "active":
        raise HTTPException(403, "현재 상담이 중지된 업체입니다.")
    text = text.strip()
    img_rel, img_path = None, None
    if image and image.filename:
        ext = Path(image.filename).suffix.lower()
        if ext not in config.get()["upload"]["chat_image_exts"]:
            raise HTTPException(400, "이미지(png, jpg, webp)만 첨부할 수 있습니다.")
        img_rel = f"chat/{cid}/{uuid.uuid4().hex[:10]}{ext}"
        img_path = config.upload_dir() / img_rel
        img_path.parent.mkdir(parents=True, exist_ok=True)
        img_path.write_bytes(await image.read())
    if not text and not img_path:
        raise HTTPException(400, "메시지를 입력하세요.")
    now = db.now()
    user_mid = db.insert("messages", {"conversation_id": cid, "role": "user", "content": text, "image_path": img_rel,
                                      "created_at": now})
    if v["title"] == "새 상담" and text:
        db.update("conversations", cid, {"title": text[:30]})
    args = (v, company, u, cid, user_mid, text, img_path, request_id)
    if stream:
        return streaming.response(f"chat {cid}", lambda emit: _answer(*args, on_event=emit))
    return await run_in_threadpool(_answer, *args)  # 다른 요청(준비 단계 조회 등)이 막히지 않게 스레드에서 실행


def _answer(v: dict, company: dict, u: dict, cid: int, user_mid: int, text: str, img_path: Path | None,
            request_id: str, on_event=None) -> dict:
    """상담 AI 답변을 만들어 저장하고 메시지를 돌려준다 (JSON 응답·스트리밍 공통).
    스트리밍이면 화면이 연결을 끊어도 끝까지 만들어 저장한다."""
    t0 = time.perf_counter()
    try:
        r = agent.respond(company, u, cid, text, img_path, progress_id=request_id, on_event=on_event)
    except ai.AIError as e:
        # 답변 없이 질문만 남으면 다음 질문의 문맥에 섞이므로, 보내기 전 상태로 되돌린다 (화면은 입력창에 다시 채움)
        db.run("DELETE FROM messages WHERE id = ?", (user_mid,))
        db.update("conversations", cid, {"title": v["title"]})
        if img_path:
            img_path.unlink(missing_ok=True)
        raise HTTPException(503, "상담 모델 호출에 실패했습니다. 모델 서버와 설정을 확인해 주세요.") from e
    except Exception as e:  # noqa: BLE001
        audit.log("chat.message", user=u, target=f"company:{company['id']}", result="fail", detail=str(e))
        r = {"content": "일시적인 오류로 답변하지 못했습니다. 잠시 후 다시 시도해 주세요.", "trace": [], "sources": [],
             "latency_ms": int((time.perf_counter() - t0) * 1000)}
    else:
        audit.log("chat.message", user=u, target=f"company:{company['id']} {company['name']}",
                  detail="도구: " + (", ".join(t["tool"] for t in r["trace"]) or "없음"), latency_ms=r["latency_ms"])
    mid = db.insert("messages", {"conversation_id": cid, "role": "assistant", "content": r["content"],
                                 "trace": db.jdump(r["trace"]), "sources": db.jdump(r["sources"]),
                                 "cards": db.jdump(r["cards"]) if r.get("cards") else None,
                                 "latency_ms": r["latency_ms"], "created_at": db.now()})
    db.update("conversations", cid, {"updated_at": db.now()})
    return message_view(db.one("SELECT * FROM messages WHERE id = ?", (mid,)))
