"""감사·오류 로그와 모델 사용량 기록.

가이드 원칙: '누가, 언제, 무엇을 요청했고, 결과가 어땠고, 얼마나 걸렸는지, AI 응답 성공/실패' 를 남긴다.
"""
from __future__ import annotations

from typing import Any

from .. import db


def log(action: str, *, user: dict | None = None, target: str = "", result: str = "ok",
        level: str = "INFO", detail: str = "", latency_ms: int | None = None) -> None:
    if result == "fail" and level == "INFO":
        level = "ERROR"
    db.insert("audit_logs", {
        "ts": db.now(), "level": level,
        "actor_id": user["id"] if user else None,
        "actor_role": user["role"] if user else "system",
        "actor_name": user["name"] if user else "system",
        "action": action, "target": target, "result": result,
        "detail": detail[:2000], "latency_ms": latency_ms,
    })


def usage(model: str, kind: str, *, company_id: int | None, tool: str | None = None,
          tokens_in: int = 0, tokens_out: int = 0, latency_ms: int = 0,
          ok: bool = True, error: str | None = None) -> None:
    db.insert("model_usage", {
        "ts": db.now(), "model": model, "kind": kind, "company_id": company_id, "tool": tool,
        "tokens_in": tokens_in, "tokens_out": tokens_out, "latency_ms": latency_ms,
        "ok": 1 if ok else 0, "error": error,
    })


def approx_tokens(text: Any) -> int:
    """대략적 토큰 수 (한글 기준 2자 ≈ 1토큰). 서버가 usage 를 주면 그 값을 쓴다."""
    return max(1, len(str(text)) // 2)
