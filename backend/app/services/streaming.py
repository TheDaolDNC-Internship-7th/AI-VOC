"""상담 답변 스트리밍 (NDJSON) — 미니 프로젝트(PDF Brief) 의 ?stream=1 방식과 같다.

한 줄에 JSON 하나 (application/x-ndjson):
    {"stage": "매뉴얼을 찾는 중"}        준비 단계 (services/progress 의 단계 이름 그대로)
    {"delta": "글자 조각"}               답변 글자 (이어 붙여 보여 준다)
    {"reset": true}                      지금까지 보낸 글자를 지운다 (그 답을 쓰지 않게 된 경우)
    {"done": true, "message": {...}}     마지막 줄: 최종 메시지 (근거·trace 포함)
    {"done": true, "error": {"status": 503, "message": "..."}}   마지막 줄: 오류

work(emit) 는 별도 스레드에서 돌고, emit 으로 보낸 이벤트를 큐로 받아 한 줄씩 내보낸다.
화면이 연결을 끊어도 work 는 끝까지 돈다 → 고객 상담은 답변이 저장돼 다시 열면 보인다.
"""
from __future__ import annotations

import json
import logging
import queue
import threading
from typing import Callable

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

log = logging.getLogger("voc.streaming")

MEDIA_TYPE = "application/x-ndjson"
# 중간 프록시(nginx 등)가 응답을 모아 두지 않게, 브라우저가 캐시하지 않게
HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def events(what: str, work: Callable[[Callable[[dict], None]], dict]):
    """NDJSON 줄 생성기. work 가 돌려준 메시지를 마지막 줄 {"done", "message"} 로 보낸다."""
    q: queue.Queue = queue.Queue()

    def worker() -> None:
        try:
            q.put({"done": True, "message": work(q.put)})
        except HTTPException as e:
            q.put({"done": True, "error": {"status": e.status_code, "message": str(e.detail)}})
        except Exception as e:  # noqa: BLE001 — 처리 못 한 오류도 스트림 형식으로
            log.exception("streamed %s failed", what)
            q.put({"done": True, "error": {"status": 500, "message": "서버 내부 오류가 발생했습니다.",
                                           "detail": str(e)[:300]}})

    threading.Thread(target=worker, daemon=True, name=f"stream-{what}").start()
    while True:
        ev = q.get()
        yield json.dumps(ev, ensure_ascii=False) + "\n"
        if ev.get("done"):
            break


def response(what: str, work: Callable[[Callable[[dict], None]], dict]) -> StreamingResponse:
    return StreamingResponse(events(what, work), media_type=MEDIA_TYPE, headers=HEADERS)
