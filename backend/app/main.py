"""AI VOC 상담 플랫폼 프로토타입 백엔드.

실행: cd backend && uv run python -m app      (http://127.0.0.1:8000, API 문서 /docs)
실제 모델: VOC_AI_MODE=openai uv run python -m app  (config.yaml ai.base_url 의 Ollama 등)
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import config, db
from .routers import admin, as_intake, auth, company, customer, public
from .services import ai, audit, rag

log = logging.getLogger("voc")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="AI VOC 상담 플랫폼 (프로토타입)", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=config.get()["server"]["cors_origins"],
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth.router, admin.router, company.router, customer.router, public.router, as_intake.router):
    app.include_router(r)


@app.on_event("startup")
def startup() -> None:
    db.init()
    if n := rag.fail_interrupted():
        log.warning("처리 중에 중단된 지식 문서 %d건을 오류로 표시했습니다.", n)
    log.info("모델 프로필: %s, 채팅 모델: %s, AI 모드: %s, 임베딩: %s",
             config.get()["model_profile"], ai.cfg()["chat_model"], ai.mode(), config.get()["embedding"]["mode"])


@app.on_event("shutdown")
def shutdown() -> None:
    db.close()


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    if isinstance(exc, HTTPException):
        raise exc
    log.exception("처리되지 않은 오류")
    audit.log("server.error", result="fail", target=f"{request.method} {request.url.path}", detail=repr(exc))
    return JSONResponse({"detail": "서버 오류가 발생했습니다."}, status_code=500)


@app.get("/api/health")
def health():
    return {"ok": True, "model_profile": config.get()["model_profile"], "ai_mode": ai.mode(), "embedding": config.get()["embedding"]["mode"]}


@app.get("/api/files/{path:path}")
def files(path: str):
    """업로드한 매뉴얼·이미지 제공 (프로토타입: 인증 없음)."""
    base = config.upload_dir().resolve()
    p = (base / path).resolve()
    if base not in p.parents or not p.is_file():
        raise HTTPException(404, "파일 없음")
    return FileResponse(p)
