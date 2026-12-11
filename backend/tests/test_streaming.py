"""답변 스트리밍: 모델 스트림 읽기(services/ai), NDJSON 줄 생성(services/streaming), 에이전트 이벤트."""
import json
from contextlib import contextmanager

import pytest
from fastapi import HTTPException

from app.services import agent, ai, audit, streaming

CFG = {"base_url": "http://model.test/v1", "timeout_s": 5, "chat_model": "m", "temperature": 0.3}


def _sse(*chunks) -> list[str]:
    return [f"data: {json.dumps(c, ensure_ascii=False)}" for c in chunks] + ["", "data: [DONE]"]


@pytest.fixture
def model(monkeypatch):
    """httpx.stream 을 가짜 SSE 응답으로 바꾸고, 사용량 기록을 모은다 (DB 없이)."""
    state = {"lines": [], "fail": None, "usage": [], "posts": 0}

    class Resp:
        def raise_for_status(self):
            if state["fail"]:
                raise state["fail"]

        def iter_lines(self):
            yield from state["lines"]

    @contextmanager
    def fake_stream(method, url, **kw):
        yield Resp()

    class Posted:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"role": "assistant", "content": "한 번에 받은 답"}}], "usage": {}}

    def fake_post(url, **kw):
        state["posts"] += 1
        return Posted()

    monkeypatch.setattr(ai, "cfg", lambda: CFG)
    monkeypatch.setattr(ai.httpx, "stream", fake_stream)
    monkeypatch.setattr(ai.httpx, "post", fake_post)
    monkeypatch.setattr(audit, "usage", lambda *a, **kw: state["usage"].append(kw))
    return state


@pytest.mark.parametrize("raw, shown", [
    ("안녕하세요", "안녕하세요"),
    ("<think>고민</think>\n안녕", "안녕"),
    ("<think>아직 생각 중", ""),
    ("답변 <thi", "답변 "),          # 태그가 될 수도 있는 끝 조각은 보류
    ("a < b", "a < b"),
])
def test_visible_text(raw, shown):
    assert ai.visible_text(raw) == shown


def test_stream_text_pieces_and_usage(model):
    model["lines"] = _sse(
        {"choices": [{"delta": {"role": "assistant", "content": "<think>x</think>"}}]},
        {"choices": [{"delta": {"content": "안녕"}}]},
        {"choices": [{"delta": {"content": "하세요"}}]},
        {"choices": [{"delta": {}, "finish_reason": "stop"}]},
        {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 3}},
    )
    pieces: list[str] = []
    msg = ai.chat([{"role": "user", "content": "hi"}], on_text=pieces.append)
    assert pieces == ["안녕", "하세요"]
    assert msg == {"role": "assistant", "content": "안녕하세요"}
    assert model["usage"][-1]["tokens_in"] == 11 and model["usage"][-1]["tokens_out"] == 3
    assert model["posts"] == 0


def test_stream_assembles_tool_calls(model):
    model["lines"] = _sse(
        {"choices": [{"delta": {"content": "", "tool_calls": [
            {"id": "c1", "index": 0, "type": "function", "function": {"name": "search_manual", "arguments": '{"query":'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"E1"}'}}]}}]},
        {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]},
    )
    pieces: list[str] = []
    msg = ai.chat([{"role": "user", "content": "E1"}], tools=[{}], on_text=pieces.append)
    assert pieces == []
    assert msg["tool_calls"] == [{"id": "c1", "type": "function",
                                  "function": {"name": "search_manual", "arguments": '{"query":"E1"}'}}]


def test_stream_failure_before_text_falls_back_to_one_shot(model):
    model["fail"] = RuntimeError("stream not supported")
    pieces: list[str] = []
    msg = ai.chat([{"role": "user", "content": "hi"}], on_text=pieces.append)
    assert msg["content"] == "한 번에 받은 답" and model["posts"] == 1
    assert model["usage"][0]["ok"] is False          # 스트리밍 실패도 기록에 남는다


def test_stream_failure_after_text_raises(model):
    def broken():
        yield "data: " + json.dumps({"choices": [{"delta": {"content": "쓰다가"}}]})
        raise RuntimeError("connection reset")
    model["lines"] = broken()
    with pytest.raises(ai.AIError):
        ai.chat([{"role": "user", "content": "hi"}], on_text=lambda p: None)
    assert model["posts"] == 0                         # 이미 글자를 보냈으면 다시 부르지 않는다


def _lines(gen) -> list[dict]:
    return [json.loads(line) for line in gen]


def test_events_stream_then_done():
    def work(emit):
        emit({"stage": "질문을 이해하는 중"})
        emit({"delta": "안녕"})
        return {"content": "안녕"}
    out = _lines(streaming.events("t", work))
    assert out == [{"stage": "질문을 이해하는 중"}, {"delta": "안녕"}, {"done": True, "message": {"content": "안녕"}}]


def test_events_http_error_and_crash():
    def http_fail(emit):
        raise HTTPException(503, "상담 모델 호출에 실패했습니다.")
    assert _lines(streaming.events("t", http_fail))[-1] == {
        "done": True, "error": {"status": 503, "message": "상담 모델 호출에 실패했습니다."}}

    def crash(emit):
        emit({"delta": "x"})
        raise ValueError("boom")
    last = _lines(streaming.events("t", crash))[-1]
    assert last["done"] and last["error"]["status"] == 500


def test_agent_reset_only_after_text_was_sent():
    got: list[dict] = []
    ctx = agent.Ctx({"id": 1}, {}, None, "q", None)
    ctx.on_event = got.append
    agent._reset(ctx)                     # 보낸 글자가 없으면 지울 것도 없다
    agent._delta(ctx, "가")
    agent._reset(ctx)
    agent._stage(ctx, "답변을 작성하는 중")
    assert got == [{"delta": "가"}, {"reset": True}, {"stage": "답변을 작성하는 중"}]
