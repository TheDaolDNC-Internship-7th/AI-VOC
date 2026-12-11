"""비전 모델(Qwen) PDF 등록의 모델 없이 검사할 수 있는 부분: 보호 장치·의심 단어·제목 단계·청크 재료·검토 반영."""
from app.services.extractors import vlm


def test_problem_guards():
    assert vlm.problem("본문", "length") == "length"
    assert vlm.problem("\n".join(["| | |"] * 15), "stop") == "repeat"
    assert vlm.problem("본문 产品 설명", "stop") == "foreign"
    assert vlm.problem("# 제목\n정상 본문", "stop") is None


def test_suspects_flags_words_missing_from_ocr():
    md = "# 안전\n전원 케이블을 해체하세요.\n[그림: 모니터 뒷면 해제 버튼]"
    found = vlm.suspects(md, "안전\n전원 케이블을 해제하세요.")
    assert [s["word"] for s in found] == ["해체하세요"]
    assert found[0]["ocr"] == "해제하세요" and found[0]["status"] == "pending"
    assert "케이블" in found[0]["context"]          # 그림 설명 속 단어는 대조하지 않는다


def test_apply_levels_rewrites_and_demotes():
    pages = [{"page": 1, "md": "# 장\n본문\n### 절"}, {"page": 2, "md": "# 다른 절\n| 머리 |"}]
    items = vlm.headings(pages)
    vlm.apply_levels(pages, items, {"0": 1, "1": 2, "2": 0})
    assert pages[0]["md"] == "# 장\n본문\n## 절"
    assert pages[1]["md"] == "다른 절\n| 머리 |"


def test_sections_keep_heading_path_across_pages():
    pages = [{"page": 1, "md": "# 설치\n## 받침대\n받침대를 끼운다."},
             {"page": 2, "md": "계속 끼운다.\n## 벽걸이\n벽에 건다."}]
    got = [(s["path"], s["page"], [ln for ln in s["lines"] if ln.strip()]) for s in vlm.sections(pages)]
    assert got == [(["설치", "받침대"], 1, ["받침대를 끼운다.", "계속 끼운다."]),
                   (["설치", "벽걸이"], 2, ["벽에 건다."])]


def test_table_pieces_repeat_header():
    lines = ["| 항목 | 값 |", "|---|---|"] + [f"| 항목{i} | {'가' * 30} |" for i in range(10)]
    pieces = vlm.table_pieces(lines, 120)
    assert len(pieces) > 1
    assert all(p.startswith("| 항목 | 값 |\n|---|---|\n") for p in pieces)
    assert sum(p.count("| 항목") - 1 for p in pieces) == 10   # 행은 빠짐없이 한 번씩


def test_build_items_prefix_and_table(monkeypatch):
    monkeypatch.setattr(vlm.config, "get", lambda: {"rag": {"chunk_chars": 1400}})
    pages = [{"page": 3, "md": "# 사양\n**전원** 정보\n| 항목 | 값 |\n|---|---|\n| 전압 | 100\\~240 V |"}]
    items = vlm.build_items(pages, {"title": "BN81 설명서"})
    assert [(i.chunk_type, i.chunkable) for i in items] == [("text", True), ("table", False)]
    assert items[0].text == "전원 정보" and items[0].meta["section"] == "사양"
    assert items[1].text.startswith("BN81 설명서 (p.3) > 사양\n| 항목 | 값 |")
    assert "100~240 V" in items[1].text


def test_apply_review_fixes_and_keeps(tmp_path, monkeypatch):
    monkeypatch.setattr(vlm, "result_path", lambda doc: tmp_path / "r.json")
    vlm.save_result({}, {"pages": [{"page": 1, "md": "해체 버튼, 해체", "suspects": [
        {"word": "해체", "ocr": "해제", "context": "", "status": "pending"},
        {"word": "버튼", "ocr": "", "context": "", "status": "pending"}]}]})
    left = vlm.apply_review({}, [{"page": 1, "word": "해체", "fix": "해제"}, {"page": 1, "word": "버튼", "fix": ""}])
    result = vlm.load_result({})
    assert left == 0
    assert result["pages"][0]["md"] == "해제 버튼, 해제"
    assert [s["status"] for s in result["pages"][0]["suspects"]] == ["fixed", "kept"]


def test_figure_blocks_get_page_image(monkeypatch):
    monkeypatch.setattr(vlm.config, "get", lambda: {"rag": {"chunk_chars": 1400}})
    pages = [{"page": 1, "md": "# 각부 명칭\n설명만 있는 줄", "image": "kb/1/extracted/9_page1.png"},
             {"page": 2, "md": "[그림: 모니터 뒷면 버튼]\n버튼을 누른다.", "image": "kb/1/extracted/9_page2.png"}]
    items = vlm.build_items(pages, {"title": "설명서"})
    assert len(items) == 1                          # 쪽을 넘어도 같은 절이면 한 블록
    assert items[0].meta["image"] == "kb/1/extracted/9_page2.png"   # 그림이 있는 쪽의 이미지
    no_fig = vlm.build_items([{"page": 1, "md": "# 안전\n본문", "image": "x.png"}], {"title": "설명서"})
    assert "image" not in no_fig[0].meta


def test_suspects_skip_table_header_and_show_plain_context():
    md = ("| 항목 | 내용 |\n|---|---|\n| 보증 기간 | 1년 |\n"
          "| - 제품 고장이 아닌 사용방법 설명 및 이해하지 않고 간단한 조정 시<br>- 낙하 등 외부 충격에 의한 고장 |")
    found = {s["word"]: s for s in vlm.suspects(md, "보증 기간 1년 제품 고장이 아닌 사용방법 설명 및 않고 간단한 조정 시 낙하 등 외부 의한 고장")}
    assert "항목" not in found and "내용" not in found       # Qwen이 붙인 표 머리글
    assert set(found) == {"이해하지", "충격에"}
    ctx = found["충격에"]["context"]
    assert "충격에" in ctx and "|" not in ctx and "<br>" not in ctx   # 긴 표 줄에서도 단어 주변을 보여 준다


def test_review_list_hides_old_header_suspects_and_returns_draft(tmp_path, monkeypatch):
    monkeypatch.setattr(vlm, "result_path", lambda doc: tmp_path / "r.json")
    vlm.save_result({}, {"pages": [{"page": 23, "md": "| 항목 | 내용 |\n|---|---|\n| 보증 | 전여금액에 환불 |", "suspects": [
        {"word": "항목", "ocr": "", "context": "| 항목 | 내용 |", "status": "pending"},     # 규칙이 생기기 전 결과
        {"word": "전여금액에", "ocr": "잔여금액에", "context": "", "status": "pending"}]}]})
    assert [r["word"] for r in vlm.review_list({})] == ["전여금액에"]
    assert vlm.pending_reviews(vlm.load_result({})) == 1

    assert vlm.save_draft({}, [{"page": 23, "word": "전여금액에", "fix": "잔여금액에", "seen": True}]) == 1
    item = vlm.review_list({})[0]
    assert item["draft"] == "잔여금액에" and item["seen"] is True
    assert "전여금액에" in vlm.load_result({})["pages"][0]["md"]          # 중간 저장은 본문을 바꾸지 않는다

    vlm.apply_review({}, [{"page": 23, "word": "전여금액에", "fix": "잔여금액에"}])
    s = vlm.load_result({})["pages"][0]["suspects"][1]
    assert s["status"] == "fixed" and "draft" not in s and "seen" not in s
