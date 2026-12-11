"""AS 접수 대행·안내 (services/as_intake): 의도 판단, 연락처 검증, 주소 검사, 업체 API 호출, 회신 서명·중복. DB 없이."""
import json
import time

import httpx
import pytest

from app.services import agent, secrets
from app.services import as_intake as svc

COMPANY = {"id": 1, "name": "나비엥", "tools": '["search_manual", "external_api"]', "phone": "1588-3333",
           "email": "cs@navieng.example", "as_guide": "- 2년 무상\n- 전화 1588-3333, 메일 as@navieng.example",
           "fallback_message": "", "greeting": "", "description": "", "persona": "", "address": ""}
API = {"id": 7, "company_id": 1, "name": "AS 접수", "method": "POST", "url": "https://vendor.example/as",
       "auth_type": "none", "auth_secret": None, "receipt_path": "data.receipt_no",
       "field_map": json.dumps([{"key": "name", "field": "customer.name", "required": True},
                                {"key": "phone", "field": "tel", "required": True},
                                {"key": "symptom", "field": "symptom", "required": False},
                                {"key": "photo", "field": "photo", "required": False}])}


@pytest.fixture
def dev(monkeypatch):
    def set_dev(on: bool):
        monkeypatch.setattr(svc, "cfg", lambda: {"dev": on, "timeout_s": 2, "max_response_kb": 1, "retries": 1,
                                                 "webhook_tolerance_s": 300, "demo_delays_s": [0, 0]})
    set_dev(False)
    return set_dev


@pytest.mark.parametrize("text,expect", [
    ("AS 접수하고 싶어요", (True, True)),
    ("a/s 신청 가능한가요?", (True, True)),
    ("수리 요청합니다", (True, True)),
    ("기사님 방문 가능할까요", (True, True)),
    ("보일러 고장인 것 같아요", (True, False)),
    ("무상 수리 기간이 얼마나 되나요", (True, True)),
    ("보증 기간 지나면 비용이 얼마예요?", (True, True)),
    ("영업시간 알려주세요", (False, False)),
    ("CLASS 수업 있나요", (False, False)),
])
def test_detect(text, expect):
    assert svc.detect(text) == expect


def test_detect_after_self_check_and_followup():
    hist = [{"role": "user", "content": "온수가 안 나와요"}, {"role": "assistant", "content": "밸브를 확인해 보세요"}]
    assert svc.detect("그래도 여전히 안 돼요", hist) == (True, True)
    assert svc.detect("그래도 여전히 안 돼요", []) == (False, False)
    hist2 = [{"role": "user", "content": "AS 기간이 어떻게 되나요"}, {"role": "assistant", "content": "구매일을 알려주세요"}]
    assert svc.detect("작년 3월에 샀어요", hist2) == (True, True)      # AS 기준을 묻던 대화
    hist4 = [{"role": "user", "content": "보일러 고장인 것 같아요"}, {"role": "assistant", "content": "모델명을 알려주세요"}]
    assert svc.detect("NCB-500이에요", hist4) == (True, False)       # 고장 문의 → 자가진단 계속
    hist3 = [{"role": "user", "content": "수리 접수하고 싶어요"}, {"role": "assistant", "content": "구매일을 알려주세요"}]
    assert svc.detect("작년 3월에 샀어요", hist3) == (True, True)


def test_scrub_contacts_keeps_registered_only():
    answer = "전화 1588-3333 또는 02-123-4567로, 메일 as@navieng.example 또는 fake@x.com으로 연락하세요. 모델 RF-85-1234, 2026-12-11"
    out, n = svc.scrub_contacts(answer, svc.company_texts(COMPANY))
    assert n == 2
    assert "1588-3333" in out and "as@navieng.example" in out
    assert "02-123-4567" not in out and "fake@x.com" not in out
    assert "RF-85-1234" in out and "2026-12-11" in out


def test_mask_phone():
    assert svc.mask_phone("010-1234-5678") == "010-****-5678"
    assert svc.mask_phone("") == ""


def test_check_url(dev):
    svc.check_url("https://8.8.8.8/as")              # 공인 주소
    for bad in ("http://vendor.example/as", "https://10.0.0.5/as", "https://127.0.0.1/as", "https://169.254.169.254/x",
                "https://user:pw@vendor.example/as", "ftp://vendor.example"):
        with pytest.raises(ValueError):
            svc.check_url(bad, resolve=False)
    dev(True)
    svc.check_url("http://127.0.0.1:8000/api/dev/fake-vendor/as/1")
    with pytest.raises(ValueError):
        svc.check_url("http://192.168.0.10/as")


def test_build_payload_maps_fields_and_requires():
    body = svc.build_payload(API, {"name": "홍길동", "phone": "010-1", "symptom": " 물 샘 "},
                             svc.photo_payload("a.png", "image/png", b"x"))
    assert body == {"customer": {"name": "홍길동"}, "tel": "010-1", "symptom": "물 샘",
                    "photo": {"filename": "a.png", "content_type": "image/png", "base64": "eA=="}}
    with pytest.raises(ValueError, match="연락처"):
        svc.build_payload(API, {"name": "홍길동"})


def test_get_path():
    assert svc.get_path({"data": {"items": [{"id": "A1"}]}}, "data.items.0.id") == "A1"
    assert svc.get_path({"a": 1}, "b.c") is None


@pytest.fixture
def vendor(monkeypatch):
    """httpx.Client 에 가짜 업체 서버(MockTransport)를 끼운다."""
    state = {"calls": 0, "handler": None, "requests": []}
    real = httpx.Client

    def client(**kw):
        def handle(req: httpx.Request):
            state["calls"] += 1
            state["requests"].append(req)
            return state["handler"](req)
        return real(transport=httpx.MockTransport(handle), **kw)
    monkeypatch.setattr(svc.httpx, "Client", client)
    monkeypatch.setattr(svc, "check_url", lambda url, resolve=True: None)
    return state


def test_call_vendor_success_with_bearer(dev, vendor, monkeypatch):
    monkeypatch.setattr(secrets, "decrypt", lambda token: "tok" if token else "")
    vendor["handler"] = lambda req: httpx.Response(200, json={"data": {"receipt_no": "R-1"}})
    receipt, data, status = svc.call_vendor({**API, "auth_type": "bearer", "auth_secret": "enc"}, {"tel": "010"})
    assert (receipt, status) == ("R-1", 200)
    req = vendor["requests"][0]
    assert req.headers["Authorization"] == "Bearer tok" and json.loads(req.content) == {"tel": "010"}


def test_call_vendor_retries_5xx_then_fails(dev, vendor):
    vendor["handler"] = lambda req: httpx.Response(503)
    with pytest.raises(svc.VendorError, match="503"):
        svc.call_vendor(API, {})
    assert vendor["calls"] == 2     # 처음 + 다시 시도 1번


def test_call_vendor_4xx_redirect_missing_receipt_and_size(dev, vendor):
    vendor["handler"] = lambda req: httpx.Response(400, json={})
    with pytest.raises(svc.VendorError, match="거절"):
        svc.call_vendor(API, {})
    assert vendor["calls"] == 1
    vendor["handler"] = lambda req: httpx.Response(302, headers={"Location": "http://10.0.0.1/"})
    with pytest.raises(svc.VendorError, match="다른 주소"):
        svc.call_vendor(API, {})
    vendor["handler"] = lambda req: httpx.Response(200, json={"ok": True})
    with pytest.raises(svc.VendorError, match="접수번호"):
        svc.call_vendor(API, {})
    vendor["handler"] = lambda req: httpx.Response(200, content=b'{"x": "' + b"a" * 2000 + b'"}')
    with pytest.raises(svc.VendorError, match="너무 큽니다"):
        svc.call_vendor(API, {})


def test_sign_verify(dev):
    body = b'{"receipt_no": "R-1", "status": "done"}'
    ts = str(int(time.time()))
    sig = svc.sign("whsec_x", ts, body)
    assert svc.verify("whsec_x", ts, sig, body)
    assert not svc.verify("whsec_y", ts, sig, body)
    assert not svc.verify("whsec_x", ts, sig, body + b" ")
    assert not svc.verify("whsec_x", str(int(time.time()) - 1000), svc.sign("whsec_x", str(int(time.time()) - 1000), body), body)


def test_merge_result_and_duplicate():
    row = {"status": "received", "result": None, "charge": None, "cost": None, "history": "[]"}
    upd = svc.merge_result(row, {"status": "처리 중", "result": "기사 배정"})
    assert upd["status"] == "in_progress" and upd["customer_seen"] is False
    assert json.loads(upd["history"])[-1]["status"] == "in_progress"
    row = {**row, **upd}
    assert svc.merge_result(row, {"status": "in_progress", "result": "기사 배정"}) is None
    assert svc.merge_result(row, {"status": "done", "charge": "무상", "cost": "0"})["cost"] == 0
    with pytest.raises(ValueError):
        svc.merge_result(row, {"status": "unknown"})


def test_secrets_roundtrip(monkeypatch, tmp_path):
    from cryptography.fernet import Fernet
    secrets._fernet.cache_clear()
    monkeypatch.setenv("VOC_SECRET_KEY", Fernet.generate_key().decode())
    try:
        token = secrets.encrypt("abc-123")
        assert token != "abc-123" and secrets.decrypt(token) == "abc-123"
        assert secrets.encrypt("") is None and secrets.decrypt(None) == ""
        assert secrets.mask("abcdefghijkl") == "abcd••••••kl"
    finally:
        secrets._fernet.cache_clear()


def test_guide_block():
    block = svc.guide_block(COMPANY, direct=True, api=API, guest=True)
    assert "2년 무상" in block and "AS 안내를 먼저" in block and "로그인하시면" in block and "[ ]" in block
    assert svc.guide_block({**COMPANY, "as_guide": ""}, direct=False, api=None, guest=False) == ""


def _ctx(conv_id):
    ctx = agent.Ctx(COMPANY, {"id": 3}, conv_id, "AS 접수하고 싶어요", None)
    ctx.as_intent, ctx.as_direct, ctx.as_guide, ctx.as_api = True, True, COMPANY["as_guide"], API
    return ctx


def test_finish_as_scrubs_and_adds_card():
    content, cards = agent._finish_as(_ctx(5), "전화 1588-3333 또는 010-9999-8888로 연락하세요.")
    assert "010-9999-8888" not in content and "1588-3333" in content
    assert cards == [{"type": "as_intake", "api_name": "AS 접수", "login_required": False, "preview": False}]
    _content, cards = agent._finish_as(_ctx(None), "안내")
    assert cards[0]["login_required"] is True
    ctx = _ctx(5)
    ctx.as_intent = False
    assert agent._finish_as(ctx, "그대로") == ("그대로", [])


def test_direct_request_skips_clarify():
    ctx = _ctx(5)
    assert agent._weak_or_ambiguous_search(ctx, "고장") is False
    ctx.as_direct = False
    assert agent._weak_or_ambiguous_search(ctx, "고장") is True    # 근거 없음 → 되묻기
