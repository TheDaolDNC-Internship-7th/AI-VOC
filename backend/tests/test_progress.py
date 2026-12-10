"""답변 준비 단계 저장소 (services/progress)."""
from app.services import progress


def test_set_get_done():
    rid = "abc12345-test"
    assert progress.get(rid) is None
    progress.set(rid, progress.SEARCH)
    assert progress.get(rid) == progress.SEARCH
    progress.set(rid, progress.WRITE)
    assert progress.get(rid) == progress.WRITE
    progress.done(rid)
    assert progress.get(rid) is None


def test_invalid_ids_are_ignored():
    for rid in (None, "", "short", "has space 123", "x" * 65, "../../etc"):
        progress.set(rid, progress.WRITE)
        assert not progress.valid(rid)
    assert progress.get("has space 123") is None
