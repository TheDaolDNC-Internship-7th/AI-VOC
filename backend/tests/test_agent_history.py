"""종합 테스트(저장하지 않는 상담)용: 넘겨받은 대화로 '추가 정보 요청' 이어가기를 판단한다."""
from app.services.agent import _pending_from_history


def test_no_history():
    assert _pending_from_history([]) is None


def test_last_answer_without_clarify():
    h = [{"role": "user", "content": "안녕"}, {"role": "assistant", "content": "안녕하세요", "trace": []}]
    assert _pending_from_history(h) is None


def test_clarify_with_query():
    h = [{"role": "user", "content": "고장났어요"},
         {"role": "assistant", "content": "어떤 제품인가요?", "trace": [{"tool": "clarify", "args": {"query": "고장났어요"}}]}]
    assert _pending_from_history(h) == "고장났어요"


def test_clarify_with_image_description():
    h = [{"role": "user", "content": ""},
         {"role": "assistant", "content": "?", "trace": [{"tool": "clarify", "args": {"image_description": "세탁기 화면 OE"}}]}]
    assert _pending_from_history(h) == "첨부 이미지 분석: 세탁기 화면 OE"


def test_clarify_without_args_uses_previous_user():
    h = [{"role": "user", "content": "물이 안 빠져요"},
         {"role": "assistant", "content": "?", "trace": [{"tool": "clarify", "args": {}}]}]
    assert _pending_from_history(h) == "물이 안 빠져요"


def test_only_latest_answer_counts():
    h = [{"role": "user", "content": "a"},
         {"role": "assistant", "content": "?", "trace": [{"tool": "clarify", "args": {"query": "a"}}]},
         {"role": "user", "content": "b"},
         {"role": "assistant", "content": "답", "trace": [{"tool": "search_manual"}]}]
    assert _pending_from_history(h) is None
