"""등록 실패 문서 다시 색인 API 단위 테스트 (DB 없이 실행). 실행: cd backend && uv run pytest"""
import pytest
from fastapi import BackgroundTasks, HTTPException

from app.routers import company as router

ME = {"id": 2, "role": "company", "name": "담당자"}


@pytest.fixture
def env(monkeypatch, tmp_path):
    """업체 8의 문서 하나와 업로드 폴더, 감사 로그를 흉내 낸다."""
    (tmp_path / "kb" / "8").mkdir(parents=True)
    (tmp_path / "kb" / "8" / "a.pdf").write_bytes(b"%PDF")
    state = {"doc": {"id": 43, "company_id": 8, "status": "error", "stored_path": "kb/8/a.pdf",
                     "error": "임베딩 실패"}, "updates": [], "audits": []}

    def one(sql, params=()):
        return dict(state["doc"]) if params and params[0] == 43 else None

    def update(table, rid, row):
        state["updates"].append((table, rid, row))
        state["doc"].update(row)

    monkeypatch.setattr(router, "my_company", lambda u: {"id": 8})
    monkeypatch.setattr(router.config, "upload_dir", lambda: tmp_path)
    monkeypatch.setattr(router.db, "one", one)
    monkeypatch.setattr(router.db, "update", update)
    monkeypatch.setattr(router.audit, "log", lambda action, **kw: state["audits"].append(action))
    return state


def test_reindex_queues_job_and_clears_error(env):
    bg = BackgroundTasks()
    r = router.reindex_doc(43, bg, ME)
    assert r["status"] == "processing" and r["error"] is None
    assert len(bg.tasks) == 1 and bg.tasks[0].func is router._ingest_job
    assert env["audits"] == ["knowledge.reindex"]


def test_reindex_rejects_processing(env):
    env["doc"]["status"] = "processing"
    with pytest.raises(HTTPException) as e:
        router.reindex_doc(43, BackgroundTasks(), ME)
    assert e.value.status_code == 409 and env["updates"] == []


def test_reindex_needs_original_file(env):
    env["doc"]["stored_path"] = "kb/8/missing.pdf"
    with pytest.raises(HTTPException) as e:
        router.reindex_doc(43, BackgroundTasks(), ME)
    assert e.value.status_code == 400 and env["updates"] == []


def test_reindex_other_company_404(env):
    with pytest.raises(HTTPException) as e:
        router.reindex_doc(99, BackgroundTasks(), ME)
    assert e.value.status_code == 404
