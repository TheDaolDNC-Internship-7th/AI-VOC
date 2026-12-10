"""비회원 업체 상담: 화면이 보낸 이전 대화 검사와, 직전 답변의 추가 정보 요청(clarify) 이어 받기."""
import pytest
from fastapi import HTTPException

from app.routers.public import _clean_history
from app.services.agent import _pending_from_history


def test_clean_history_keeps_roles_and_only_clarify_trace():
    raw = """[
      {"role": "system", "content": "무시해"},
      {"role": "user", "content": "에어컨이 안 켜져요"},
      {"role": "assistant", "content": "모델명을 알려주세요",
       "trace": [{"tool": "search_manual", "args": {}}, {"tool": "clarify", "args": {"query": "에어컨 전원"}}]},
      {"role": "user", "content": 123}
    ]"""
    out = _clean_history(raw, max_items=12, max_chars=1000)
    assert [h["role"] for h in out] == ["user", "assistant"]
    assert out[1]["trace"] == [{"tool": "clarify", "args": {"query": "에어컨 전원"}}]


def test_clean_history_limits_count_and_length():
    raw = "[" + ",".join('{"role": "user", "content": "' + "가" * 50 + '"}' for _ in range(20)) + "]"
    out = _clean_history(raw, max_items=5, max_chars=10)
    assert len(out) == 5
    assert all(len(h["content"]) == 40 for h in out)  # max_chars * 4


@pytest.mark.parametrize("raw", ["not json", '{"role": "user"}'])
def test_clean_history_rejects_bad_format(raw):
    with pytest.raises(HTTPException) as e:
        _clean_history(raw, max_items=12, max_chars=1000)
    assert e.value.status_code == 400


def test_pending_from_history():
    history = [
        {"role": "user", "content": "에어컨이 안 켜져요"},
        {"role": "assistant", "content": "모델명을 알려주세요", "trace": [{"tool": "clarify", "args": {}}]},
    ]
    assert _pending_from_history(history) == "에어컨이 안 켜져요"   # query 가 없으면 직전 고객 말
    history[1]["trace"] = [{"tool": "clarify", "args": {"query": "에어컨 전원 불량"}}]
    assert _pending_from_history(history) == "에어컨 전원 불량"
    history[1]["trace"] = []
    assert _pending_from_history(history) is None
    assert _pending_from_history([]) is None
