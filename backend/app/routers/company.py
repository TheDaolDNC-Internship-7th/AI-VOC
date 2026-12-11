"""화면2: 업체 — 기본 정보, 상담 설정(인사 메시지·말투·도구), 지식(매뉴얼) 등록, 예약·상담 현황."""
from __future__ import annotations

import time
import unicodedata
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import config, db
from ..deps import role
from ..services import agent, ai, as_intake, audit, rag, streaming
from ..services.extractors import vlm

router = APIRouter(prefix="/api/company", tags=["company"])
manager = role("company")


def my_company(u: dict) -> dict:
    c = db.one("SELECT * FROM companies WHERE id = ?", (u["company_id"],))
    if not c:
        raise HTTPException(404, "소속 업체가 없습니다.")
    return c


def company_view(c: dict) -> dict:
    return {**c, "tools": db.jload(c["tools"], []), "closed_days": db.jload(c["closed_days"], [])}


@router.get("/me")
def get_me(u: dict = Depends(manager)):
    c = company_view(my_company(u))
    c["stats"] = {
        "docs": db.one("SELECT COUNT(*) n FROM knowledge_docs WHERE company_id=?", (c["id"],))["n"],
        "chunks": db.one("SELECT COUNT(*) n FROM knowledge_chunks WHERE company_id=?", (c["id"],))["n"],
        # 대화 수는 고객 상담만 센다 (업체 사용자·관리자가 해 본 내부 상담 제외)
        "conversations": db.one("""SELECT COUNT(*) n FROM conversations v JOIN users u ON u.id = v.customer_id
                                   WHERE v.company_id=? AND u.role='customer'""", (c["id"],))["n"],
        "bookings": db.one("SELECT COUNT(*) n FROM bookings WHERE company_id=? AND status='booked'", (c["id"],))["n"],
        "as_requests": db.one("SELECT COUNT(*) n FROM as_requests WHERE company_id=?", (c["id"],))["n"],
    }
    api = db.one("""SELECT id, name, enabled FROM company_apis WHERE company_id = ? AND purpose = 'as_intake'
                    ORDER BY enabled DESC, id DESC LIMIT 1""", (c["id"],))
    c["as_api"] = api  # 업체 설정 화면: '외부 API 사용'을 켰는데 AS 접수 API 가 없으면 안내
    c["tool_catalog"] = [
        {"key": "search_manual", "label": "매뉴얼 검색 (RAG)", "desc": "등록한 지식에서 답을 찾아 응답"},
        {"key": "analyze_image", "label": "이미지 인식", "desc": "고객이 보낸 사진을 비전 모델로 분석"},
        {"key": "external_api", "label": "외부 API 사용", "desc": "API 등록의 AS 접수 API로 채팅에서 AS 접수를 대행"},
    ]
    return c


class CompanyIn(BaseModel):
    name: str | None = None
    category: str | None = None
    description: str | None = None
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    open_time: str | None = None
    close_time: str | None = None
    closed_days: list[int] | None = None
    greeting: str | None = None
    fallback_message: str | None = None
    persona: str | None = None
    as_guide: str | None = None
    tools: list[str] | None = None


@router.put("/me")
def put_me(body: CompanyIn, u: dict = Depends(manager)):
    c = my_company(u)
    data = body.model_dump(exclude_none=True)
    if "tools" in data:
        data["tools"] = db.jdump([t for t in data["tools"] if t in agent.TOOL_GROUPS])
    if len(data.get("as_guide") or "") > 3000:
        raise HTTPException(400, "AS 안내는 3,000자까지 입력할 수 있습니다.")
    if "closed_days" in data:
        data["closed_days"] = db.jdump(sorted(set(d for d in data["closed_days"] if 0 <= d <= 6)))
    db.update("companies", c["id"], data)
    audit.log("company.update", user=u, target=f"company:{c['id']}", detail=", ".join(data))
    return company_view(db.one("SELECT * FROM companies WHERE id = ?", (c["id"],)))


# ---------------------------------------------------------------- 지식(매뉴얼)

@router.get("/knowledge")
def list_docs(u: dict = Depends(manager)):
    c = my_company(u)
    rows = db.all("SELECT * FROM knowledge_docs WHERE company_id = ? ORDER BY id DESC", (c["id"],))
    for r in rows:
        r["file_url"] = f"/api/files/{r['stored_path']}" if r["stored_path"] else None
    return rows


def _ingest_job(doc_id: int, u: dict, auto_caption: bool, t0: float) -> None:
    """백그라운드: (이미지면 설명 생성) → 청크·임베딩 → status ready / error.

    큰 매뉴얼은 CPU 임베딩에 몇 분 걸리므로 업로드 응답과 분리한다. 화면은 status 가 processing 인 동안 목록을 다시 읽는다.
    """
    d = db.one("SELECT * FROM knowledge_docs WHERE id = ?", (doc_id,))
    if not d:
        return
    try:
        if d["kind"] == "image":
            caption = (d["image_caption"] or "").strip()
            if auto_caption or not caption:
                try:
                    gen = ai.describe_image(config.upload_dir() / d["stored_path"], company_id=d["company_id"])
                    caption = f"{caption}\n{gen}".strip() if caption else gen
                    db.update("knowledge_docs", doc_id, {"image_caption": caption})
                except ai.AIError as e:
                    audit.log("knowledge.caption", user=u, target=f"doc:{doc_id}", result="fail", detail=str(e))
        n = rag.ingest(doc_id)
    except Exception as e:  # noqa: BLE001
        if not db.one("SELECT id FROM knowledge_docs WHERE id = ?", (doc_id,)):
            audit.log("knowledge.upload", user=u, target=f"doc:{doc_id}", result="fail",
                      detail="처리 중에 삭제되어 중단")
            return
        db.update("knowledge_docs", doc_id, {"status": "error", "error": str(e)[:300], "progress": None})
        audit.log("knowledge.upload", user=u, target=f"doc:{doc_id}", result="fail", detail=str(e),
                  latency_ms=int((time.perf_counter() - t0) * 1000))
        return
    audit.log("knowledge.upload", user=u, target=f"doc:{doc_id}", detail=f"{d['kind']}, 청크 {n}개",
              latency_ms=int((time.perf_counter() - t0) * 1000))


@router.post("/knowledge")
async def upload_doc(background: BackgroundTasks, file: UploadFile | None = File(default=None), title: str = Form(""),
                     text: str = Form(""), image_caption: str = Form(""), tags: str = Form(""),
                     auto_caption: bool = Form(False), u: dict = Depends(manager)):
    """파일(.txt .md .pdf 이미지) 또는 직접 입력한 텍스트를 지식으로 등록.

    파일 저장과 문서 행 생성까지만 하고 바로 응답한다(status = processing). 청크·임베딩은 _ingest_job 이 이어서 처리.
    """
    c = my_company(u)
    cfg = config.get()["upload"]
    t0 = time.perf_counter()
    if file and file.filename:
        ext = Path(file.filename).suffix.lower()
        if ext not in cfg["manual_exts"]:
            raise HTTPException(400, f"지원하지 않는 형식입니다: {ext}")
        data = await file.read()
        if len(data) > cfg["max_mb"] * 2**20:
            raise HTTPException(400, f"최대 {cfg['max_mb']}MB 까지 올릴 수 있습니다.")
        rel = f"kb/{c['id']}/{uuid.uuid4().hex[:10]}{ext}"
        kind = ("image" if ext in (".png", ".jpg", ".jpeg", ".webp")
                else "pdf" if ext in (".pdf", ".hwp", ".hwpx") else "text")
        # macOS 는 한글 파일명을 자모 분리형(NFD)으로 보낸다. 완성형(NFC)으로 맞춰야 검색·한국어 판별이 된다.
        name = unicodedata.normalize("NFC", file.filename)
    elif text.strip():
        data, ext, kind, name = text.encode("utf-8"), ".md", "text", None
        rel = f"kb/{c['id']}/{uuid.uuid4().hex[:10]}.md"
    else:
        raise HTTPException(400, "파일 또는 텍스트를 입력하세요.")
    path = config.upload_dir() / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    caption = image_caption.strip()
    doc_id = db.insert("knowledge_docs", {
        "company_id": c["id"], "title": unicodedata.normalize("NFC", title.strip()) or (name or "직접 입력 지식"), "kind": kind,
        "filename": name, "stored_path": rel, "image_caption": caption if kind == "image" else None,
        "tags": tags.strip(), "status": "processing", "chunk_count": 0, "created_at": db.now()})
    background.add_task(_ingest_job, doc_id, u, auto_caption, t0)
    return db.one("SELECT * FROM knowledge_docs WHERE id = ?", (doc_id,))


class CaptionIn(BaseModel):
    image_caption: str
    tags: str = ""


class ImageChunkNoteIn(BaseModel):
    note: str = ""
    tags: str = ""


@router.put("/knowledge/{doc_id}/chunks/{chunk_id}/note")
def update_image_chunk_note(doc_id: int, chunk_id: int, body: ImageChunkNoteIn, u: dict = Depends(manager)):
    c = my_company(u)
    try:
        rag.update_image_note(doc_id, chunk_id, c["id"], body.note, body.tags)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    audit.log("knowledge.image_note", user=u, target=f"doc:{doc_id}/chunk:{chunk_id}")
    return {"ok": True}


@router.put("/knowledge/{doc_id}/caption")
def update_caption(doc_id: int, body: CaptionIn, u: dict = Depends(manager)):
    """이미지 매뉴얼의 설명 메타데이터 수정 → 재임베딩."""
    c = my_company(u)
    d = db.one("SELECT * FROM knowledge_docs WHERE id = ? AND company_id = ?", (doc_id, c["id"]))
    if not d or d["kind"] != "image":
        raise HTTPException(404, "이미지 지식이 아닙니다.")
    db.update("knowledge_docs", doc_id, {"image_caption": body.image_caption, "tags": body.tags})
    rag.ingest(doc_id)
    audit.log("knowledge.caption", user=u, target=f"doc:{doc_id}")
    return {"ok": True}


@router.get("/knowledge/{doc_id}/chunks")
def doc_chunks(doc_id: int, u: dict = Depends(manager)):
    c = my_company(u)
    rows = db.all("SELECT id, seq, text, meta, chunk_type FROM knowledge_chunks WHERE doc_id = ? AND company_id = ? ORDER BY seq",
                  (doc_id, c["id"]))
    return [{**r, "meta": db.jload(r["meta"], {})} for r in rows]


@router.post("/knowledge/{doc_id}/reindex")
def reindex_doc(doc_id: int, background: BackgroundTasks, u: dict = Depends(manager)):
    """등록 실패(예: 임베딩 서버 일시 오류)한 문서를 올린 파일 그대로 다시 처리한다.

    비전 모델 결과가 저장돼 있으면 그것을 다시 쓰므로 Qwen 을 다시 부르지 않고 청크·임베딩만 새로 만든다.
    """
    d = _my_doc(doc_id, u)
    if d["status"] == "processing":
        raise HTTPException(409, "이미 처리 중인 문서입니다.")
    if not d["stored_path"] or not (config.upload_dir() / d["stored_path"]).is_file():
        raise HTTPException(400, "원본 파일이 없어 다시 색인할 수 없습니다. 삭제 후 다시 올리세요.")
    db.update("knowledge_docs", doc_id, {"status": "processing", "error": None, "progress": None})
    audit.log("knowledge.reindex", user=u, target=f"doc:{doc_id}")
    background.add_task(_ingest_job, doc_id, u, False, time.perf_counter())
    return db.one("SELECT * FROM knowledge_docs WHERE id = ?", (doc_id,))


class ReviewDecision(BaseModel):
    page: int
    word: str
    fix: str = ""          # 비우면 '맞음(그대로 둠)'


class ReviewIn(BaseModel):
    decisions: list[ReviewDecision]


class DraftItem(BaseModel):
    page: int
    word: str
    fix: str = ""
    seen: bool = False     # 이 단어가 있는 쪽을 열어 봤는지 (이어서 할 때 안 본 쪽부터)


class DraftIn(BaseModel):
    items: list[DraftItem]


def _my_doc(doc_id: int, u: dict) -> dict:
    d = db.one("SELECT * FROM knowledge_docs WHERE id = ? AND company_id = ?", (doc_id, my_company(u)["id"]))
    if not d:
        raise HTTPException(404, "문서 없음")
    return d


@router.get("/knowledge/{doc_id}/review")
def review_items(doc_id: int, u: dict = Depends(manager)):
    """스캔 쪽에서 비전 모델 결과와 OCR이 다른 단어 (사람이 원본 쪽 이미지와 비교해 확인).
    중간 저장한 값(draft)·본 쪽(seen)도 함께 돌려준다."""
    d = _my_doc(doc_id, u)
    items = vlm.review_list(d)
    if len(items) != d["review_count"]:    # 표 머리글 단어를 빼는 규칙이 생기기 전 결과는 건수가 다를 수 있다
        db.update("knowledge_docs", doc_id, {"review_count": len(items)})
    return items


@router.put("/knowledge/{doc_id}/review/draft")
def review_draft(doc_id: int, body: DraftIn, u: dict = Depends(manager)):
    """검토 중간 저장 — 고쳐 쓴 값과 본 쪽만 기록하고 다시 색인하지 않는다. 다음에 열면 이어서 한다."""
    d = _my_doc(doc_id, u)
    if d["status"] == "processing":
        raise HTTPException(409, "처리 중인 문서입니다. 끝난 뒤 다시 시도하세요.")
    try:
        n = vlm.save_draft(d, [x.model_dump() for x in body.items])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"saved": n}


def _review_job(doc_id: int, u: dict, fixed: int, t0: float) -> None:
    try:
        n = rag.ingest(doc_id)
    except Exception as e:  # noqa: BLE001
        if db.one("SELECT id FROM knowledge_docs WHERE id = ?", (doc_id,)):
            db.update("knowledge_docs", doc_id, {"status": "error", "error": str(e)[:300], "progress": None})
        audit.log("knowledge.review", user=u, target=f"doc:{doc_id}", result="fail", detail=str(e))
        return
    audit.log("knowledge.review", user=u, target=f"doc:{doc_id}", detail=f"수정 {fixed}건, 청크 {n}개",
              latency_ms=int((time.perf_counter() - t0) * 1000))


@router.post("/knowledge/{doc_id}/review")
def review_apply(doc_id: int, body: ReviewIn, background: BackgroundTasks, u: dict = Depends(manager)):
    """검토 결과를 쪽 마크다운에 반영하고 청크·임베딩을 다시 만든다 (비전 모델은 다시 부르지 않음)."""
    d = _my_doc(doc_id, u)
    if d["status"] == "processing":
        raise HTTPException(409, "처리 중인 문서입니다. 끝난 뒤 다시 시도하세요.")
    try:
        left = vlm.apply_review(d, [x.model_dump() for x in body.decisions])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    fixed = sum(bool(x.fix.strip()) and x.fix.strip() != x.word for x in body.decisions)
    db.update("knowledge_docs", doc_id, {"review_count": left})
    if fixed:       # 글자가 바뀐 경우에만 다시 색인
        db.update("knowledge_docs", doc_id, {"status": "processing", "progress": "청크·임베딩 중"})
        background.add_task(_review_job, doc_id, u, fixed, time.perf_counter())
    else:
        audit.log("knowledge.review", user=u, target=f"doc:{doc_id}", detail=f"확인 {len(body.decisions)}건 (수정 없음)")
    return {"review_count": left, "reindexing": bool(fixed)}


@router.delete("/knowledge/{doc_id}")
def delete_doc(doc_id: int, u: dict = Depends(manager)):
    c = my_company(u)
    d = db.one("SELECT * FROM knowledge_docs WHERE id = ? AND company_id = ?", (doc_id, c["id"]))
    if not d:
        raise HTTPException(404, "문서 없음")
    rag.delete_document(d)
    audit.log("knowledge.delete", user=u, target=f"doc:{doc_id} {d['title']}")
    return {"ok": True}


class SearchIn(BaseModel):
    query: str


@router.post("/knowledge/search-test")
def search_test(body: SearchIn, u: dict = Depends(manager)):
    """임베딩·검색 품질을 업체가 직접 확인하는 RAG 테스트."""
    c = my_company(u)
    hits = rag.search(c["id"], body.query, top_k=5)
    return [{k: h[k] for k in ("doc_title", "score", "vector", "keyword", "text", "meta")} for h in hits]


# ---------------------------------------------------------------- 예약·상담 현황

@router.get("/bookings")
def bookings(u: dict = Depends(manager)):
    c = my_company(u)
    return db.all("""SELECT b.*, u.name AS customer_name, u.phone AS customer_phone FROM bookings b
                     JOIN users u ON u.id = b.customer_id WHERE b.company_id = ? ORDER BY b.slot_at DESC""", (c["id"],))


class BookingStatusIn(BaseModel):
    status: str


@router.patch("/bookings/{bid}")
def booking_status(bid: int, body: BookingStatusIn, u: dict = Depends(manager)):
    c = my_company(u)
    if body.status not in ("booked", "done", "canceled"):
        raise HTTPException(400, "잘못된 상태")
    if not db.one("SELECT id FROM bookings WHERE id = ? AND company_id = ?", (bid, c["id"])):
        raise HTTPException(404, "예약 없음")
    db.update("bookings", bid, {"status": body.status})
    audit.log("booking.status", user=u, target=f"booking:{bid}", detail=body.status)
    return {"ok": True}


@router.get("/conversations")
def conversations(u: dict = Depends(manager)):
    c = my_company(u)
    return db.all("""SELECT v.id, v.title, v.created_at, v.updated_at, u.name AS customer_name,
                            u.role <> 'customer' AS internal,
                            (SELECT COUNT(*) FROM messages m WHERE m.conversation_id = v.id) AS messages
                     FROM conversations v JOIN users u ON u.id = v.customer_id
                     WHERE v.company_id = ? ORDER BY v.updated_at DESC""", (c["id"],))


@router.get("/conversations/{cid}/messages")
def conversation_messages(cid: int, u: dict = Depends(manager)):
    c = my_company(u)
    if not db.one("SELECT id FROM conversations WHERE id = ? AND company_id = ?", (cid, c["id"])):
        raise HTTPException(404, "상담 없음")
    from .customer import message_view
    return [message_view(m) for m in db.all("SELECT * FROM messages WHERE conversation_id = ? ORDER BY id", (cid,))]


# ------------------------------------------------------------ 종합 테스트 (저장하지 않는 상담)

@router.post("/test-chat")
async def test_chat(text: str = Form(""), history: str = Form("[]"), image: UploadFile | None = File(default=None),
                    request_id: str = Form(""),
                    stream: bool = Query(False, description="1 이면 답변을 NDJSON 줄로 흘려 보냄 (services/streaming)"),
                    u: dict = Depends(manager)):
    """현재 저장된 업체 설정으로 실제 상담 에이전트를 돌려 본다. 대화·메시지는 DB에 저장하지 않는다.
    history: 이번 메시지 이전 대화 JSON [{role, content, trace}] (화면이 들고 있다가 매번 보낸다).
    업체 상태(승인 대기 등)와 상관없이 테스트할 수 있다."""
    company = my_company(u)
    text = text.strip()
    try:
        past = db.jload(history, [])
        past = [m for m in past if isinstance(m, dict)][-20:] if isinstance(past, list) else []
    except ValueError:
        past = []
    img_path = None
    if image and image.filename:
        ext = Path(image.filename).suffix.lower()
        if ext not in config.get()["upload"]["chat_image_exts"]:
            raise HTTPException(400, "이미지(png, jpg, webp)만 첨부할 수 있습니다.")
        img_path = config.upload_dir() / "tmp" / f"test-{uuid.uuid4().hex[:10]}{ext}"
        img_path.parent.mkdir(parents=True, exist_ok=True)
        img_path.write_bytes(await image.read())
    if not text and not img_path:
        raise HTTPException(400, "메시지를 입력하세요.")
    args = (company, u, text, img_path, past, request_id)
    if stream:
        return streaming.response(f"test {company['id']}", lambda emit: _test_answer(*args, on_event=emit))
    return await run_in_threadpool(_test_answer, *args)  # 다른 요청(준비 단계 조회 등)이 막히지 않게 스레드에서 실행


def _test_answer(company: dict, u: dict, text: str, img_path: Path | None, past: list[dict], request_id: str,
                 on_event=None) -> dict:
    """종합 테스트 답변 (JSON 응답·스트리밍 공통). 저장하지 않고, 테스트 이미지는 남기지 않는다."""
    t0 = time.perf_counter()
    try:
        r = agent.respond(company, u, 0, text, img_path, history=past, progress_id=request_id, on_event=on_event)
    except ai.AIError as e:
        raise HTTPException(503, "상담 모델 호출에 실패했습니다. 모델 서버와 설정을 확인해 주세요.") from e
    except Exception as e:  # noqa: BLE001
        audit.log("chat.test", user=u, target=f"company:{company['id']}", result="fail", detail=str(e))
        r = {"content": "일시적인 오류로 답변하지 못했습니다.", "trace": [], "sources": [],
             "latency_ms": int((time.perf_counter() - t0) * 1000)}
    else:
        audit.log("chat.test", user=u, target=f"company:{company['id']} {company['name']}",
                  detail="도구: " + (", ".join(t["tool"] for t in r["trace"]) or "없음"), latency_ms=r["latency_ms"])
    finally:
        if img_path:
            img_path.unlink(missing_ok=True)   # 테스트 이미지는 남기지 않는다
    return r
