"""상담 제목 변경 API 단위 테스트 (DB 없이 실행). 실행: cd backend && uv run pytest"""
import pytest
from fastapi import HTTPException

from app.routers import customer as router

ME = {"id": 7, "role": "customer", "name": "고객"}


@pytest.fixture
def fake_db(monkeypatch):
    """본인 상담(id 1)만 있는 DB 와 감사 로그를 흉내 낸다."""
    state = {"updates": [], "audits": []}

    def one(sql, params=()):
        cid, uid = params
        return {"id": cid, "customer_id": uid, "title": "새 상담"} if (cid, uid) == (1, ME["id"]) else None

    monkeypatch.setattr(router.db, "one", one)
    monkeypatch.setattr(router.db, "update", lambda table, rid, row: state["updates"].append((table, rid, row)))
    monkeypatch.setattr(router.audit, "log", lambda action, **kw: state["audits"].append((action, kw)))
    return state


def test_rename_trims_and_saves(fake_db):
    r = router.rename_conversation(1, router.RenameIn(title="  세탁기 OE 오류  "), ME)
    assert r == {"id": 1, "title": "세탁기 OE 오류"}
    assert fake_db["updates"] == [("conversations", 1, {"title": "세탁기 OE 오류"})]
    assert fake_db["audits"][0][0] == "chat.rename"


@pytest.mark.parametrize("title", ["", "   ", "가" * 51])
def test_rename_rejects_bad_length(fake_db, title):
    with pytest.raises(HTTPException) as e:
        router.rename_conversation(1, router.RenameIn(title=title), ME)
    assert e.value.status_code == 400
    assert fake_db["updates"] == []


def test_rename_allows_50_chars(fake_db):
    assert router.rename_conversation(1, router.RenameIn(title="가" * 50), ME)["title"] == "가" * 50


def test_rename_other_customers_conversation_is_404(fake_db):
    with pytest.raises(HTTPException) as e:
        router.rename_conversation(2, router.RenameIn(title="남의 상담"), ME)
    assert e.value.status_code == 404
    assert fake_db["updates"] == []
