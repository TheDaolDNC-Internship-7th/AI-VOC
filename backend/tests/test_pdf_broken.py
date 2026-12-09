"""PDF 텍스트 층이 깨졌는지(→ OCR 필요) 판별하는 _looks_broken 회귀 테스트."""
from app.services.extractors.pdf import _looks_broken

# 나비엔 스마트톡 설명서 3·6쪽에서 PyMuPDF 가 뽑은 실제 깨진 글자(ToUnicode 매핑 오류).
# 옛한글 자모(ᅕ U+1115 등)가 섞여 있어 예전 판별은 "한글 있음"으로 보고 OCR 을 건너뛰었다.
BROKEN = "ᅕᯝ్ ᪡ᝅԕ᪉ࠥ᳑ ᱩʑෝᖅ⊹᪥ഭ⦽⬥ᅕᯝ్ ᪡ᝅԕ᪉ࠥ᳑ ᱩʑᱥᬱᯕ ॅᨕ᪅۵ḡ"


def test_garbled_cmap_detected_without_korean_title():
    # 제목이 NFD 라 한국어로 판별되지 않아도 깨짐을 잡아야 한다.
    assert _looks_broken(BROKEN, expect_korean=False)
    assert _looks_broken(BROKEN, expect_korean=True)


def test_normal_text_not_broken():
    ko = "유무선 공유기와 실내온도조절기 네트웍 연결하기. 보일러와 실내온도조절기를 설치 완료한 후 전원을 켜세요."
    en = "Connect the room controller to the wireless router, then press the OK button to save the password."
    for text in (ko, en):
        assert not _looks_broken(text, expect_korean=True)
        assert not _looks_broken(text, expect_korean=False)
