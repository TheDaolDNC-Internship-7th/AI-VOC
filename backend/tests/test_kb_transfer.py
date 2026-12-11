"""지식 주고받기 zip 형식: 예전 형식 1(업체 하나)도 형식 2(여러 업체)와 같은 모양으로 읽는다."""
import pytest

from app import kb_import


def test_entries_reads_v1_and_v2():
    v1 = {"format": "ai-voc-kb", "version": 1, "company": {"id": 5, "name": "무심사"}, "docs": [{"title": "a"}]}
    assert kb_import._entries(v1) == [{"company": {"name": "무심사"}, "managers": [], "docs": [{"title": "a"}]}]
    v2 = {"format": "ai-voc-kb", "version": 2, "companies": [{"company": {"name": "샘성 전자"}, "managers": [], "docs": []}]}
    assert kb_import._entries(v2) == v2["companies"]


def test_entries_rejects_unknown():
    with pytest.raises(ValueError):
        kb_import._entries({"format": "ai-voc-kb", "version": 9})
