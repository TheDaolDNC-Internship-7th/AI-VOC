"""답변 준비 단계 — 화면이 "매뉴얼 찾는 중 → 답변 작성 중"을 보여 주도록 요청별 현재 단계를 잠시 들고 있다.

화면이 요청마다 임의 id(request_id)를 만들어 메시지와 함께 보내고, 답을 기다리는 동안 GET /api/public/progress/{id} 로 읽는다.
프로세스 메모리에만 두며(서버를 여러 개 띄우면 공유되지 않음), 단계 이름 말고는 아무 내용도 담지 않는다.
"""
from __future__ import annotations

import re
import threading
import time

_TTL_S = 600
_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")
_lock = threading.Lock()
_stages: dict[str, tuple[str, float]] = {}  # id → (단계, 기록 시각)

# 단계 이름 (화면에 그대로 보인다)
UNDERSTAND = "질문을 이해하는 중"
SEARCH = "매뉴얼을 찾는 중"
IMAGE = "사진을 확인하는 중"
WRITE = "답변을 작성하는 중"


def valid(rid: str | None) -> bool:
    return bool(rid) and bool(_ID_RE.match(rid))


def set(rid: str | None, stage: str) -> None:  # noqa: A001 — 모듈 함수 이름 (progress.set)
    if not valid(rid):
        return
    now = time.monotonic()
    with _lock:
        _stages[rid] = (stage, now)
        for k in [k for k, (_, t) in _stages.items() if now - t > _TTL_S]:
            del _stages[k]


def get(rid: str) -> str | None:
    with _lock:
        v = _stages.get(rid)
    return v[0] if v else None


def done(rid: str | None) -> None:
    with _lock:
        _stages.pop(rid or "", None)
