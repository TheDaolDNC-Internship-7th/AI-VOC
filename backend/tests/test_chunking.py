"""청킹·근거 잇기 단위 테스트 (DB·모델 없이 실행). 실행: cd backend && uv run pytest"""
import re

import pytest

from app import config
from app.services import rag


@pytest.fixture
def small_chunks(monkeypatch):
    """짧은 청크 크기로 경계 동작을 확인한다."""
    rc = dict(config.get()["rag"], chunk_chars=120, chunk_overlap=40)
    monkeypatch.setitem(config.get(), "rag", rc)
    return rc


ERRORS = "\n\n".join(
    f"ERR{i:02d} 오류 {i}번\n{i}번 오류가 나면 전원을 끄고 다시 켜세요. 계속되면 고객센터로 연락하세요." for i in range(1, 9))


def test_chunks_respect_size_and_never_cut_sentences(small_chunks):
    chunks = rag.chunk_text(ERRORS)
    assert len(chunks) > 1
    for _, c in chunks:
        assert len(c) <= small_chunks["chunk_chars"]
        # 모든 청크는 문장(또는 줄) 시작에서 시작하고 문장 끝에서 끝난다
        assert re.match(r"^(ERR\d{2}|\d+번|계속되면)", c), c
        assert c.rstrip().endswith((".", "번")), c


def test_overlap_repeats_whole_sentences_only(small_chunks):
    chunks = [c for _, c in rag.chunk_text(ERRORS)]
    sentences = {s for c in chunks for s in re.split(r"(?<=[.])\s+|\n", c) if s}
    for a, b in zip(chunks, chunks[1:]):
        first = re.split(r"(?<=[.])\s+|\n", b)[0]
        assert first in sentences          # 다음 청크 첫 문장은 완전한 문장


def test_markdown_headings_are_chunk_boundaries():
    text = "# 매뉴얼\n## ERR01\n점화 불량입니다.\n## ERR02\n과열입니다."
    assert rag.chunk_text(text) == [("ERR01", "점화 불량입니다."), ("ERR02", "과열입니다.")]


def test_sentence_longer_than_chunk_is_split(small_chunks):
    long = "가" * 50 + " " + "나" * 50 + " " + "다" * 50
    chunks = [c for _, c in rag.chunk_text(long)]
    assert len(chunks) >= 2 and all(len(c) <= 120 for c in chunks)
    assert "".join(chunks).replace(" ", "") == long.replace(" ", "")


def test_join_chunks_drops_repeated_heading_and_overlap():
    a = "보일러 매뉴얼\nERR01 점화 불량. 밸브를 여세요. 리셋을 누르세요."
    b = "보일러 매뉴얼\n리셋을 누르세요. ERR02 과열. 보충수를 채우세요."
    joined = rag.join_chunks([a, b])
    assert joined.count("보일러 매뉴얼") == 1
    assert joined.count("리셋을 누르세요.") == 1
    assert "ERR02 과열" in joined


def test_join_chunks_keeps_different_section_headings():
    a = "매뉴얼 > ERR01\n점화 불량입니다."
    b = "매뉴얼 > ERR02\n과열입니다."
    assert rag.join_chunks([a, b]) == "매뉴얼 > ERR01\n점화 불량입니다.\n매뉴얼 > ERR02\n과열입니다."
