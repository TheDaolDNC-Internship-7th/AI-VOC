"""빈 DB에 데모 데이터 만들기 (가상 업체·담당자·고객·시스템관리자 + 대시보드용 과거 30일 사용량 샘플).

백엔드 실행 때 자동으로 돌지 않는다 (지운 데이터가 되살아나지 않도록). 새 PC에서 처음 한 번 직접 실행한다:
  uv run python -m app.seed
DB에 사용자가 한 명이라도 있으면 아무것도 하지 않는다."""
from __future__ import annotations

import random
from datetime import datetime, timedelta

from . import config, db
from .services import rag

COMPANIES = [
    # 지식 문서가 없는 업체는 담당자가 화면에서 직접 등록한다 (시드는 업체·담당자만).
    {
        "name": "샘성", "category": "가전/전자제품",
        "description": "TV·냉장고·세탁기·스마트폰 등 가전/전자제품 고객 지원",
        "address": "경기도 수원시 영통구 삼성로 1", "phone": "1588-1111", "email": "cs@samsung-parody.example",
        "open_time": "09:00", "close_time": "18:00", "closed_days": "[6]",
        "greeting": "샘성 고객지원입니다. 제품 사용법, 오류 코드, 서비스 접수를 도와드려요. 제품 화면이나 고장 부위 사진을 보내주셔도 됩니다.",
        "fallback_message": "안내 자료에서 확인되지 않는 내용입니다. 서비스센터(1588-1111)로 문의해 주세요.",
        "persona": "가전 상담원처럼 친절하고 단계별로 안내한다. 안전 관련 내용(전원 차단 등)을 먼저 강조한다.",
        "tools": '["search_manual", "analyze_image"]', "status": "active",
        "manager": ("강민서", "cs@samsung-parody.example"), "docs": [],
    },
    {
        "name": "엘쥐", "category": "가전/전자제품",
        "description": "TV·냉장고·세탁기·에어컨 등 가전/전자제품 고객 지원",
        "address": "서울특별시 영등포구 여의대로 128", "phone": "1544-2222", "email": "cs@elg-parody.example",
        "open_time": "09:00", "close_time": "18:00", "closed_days": "[6]",
        "greeting": "엘쥐 고객센터입니다. 제품 사용법, 오류 해결, 수리 접수를 도와드려요. 제품 사진을 보내주시면 함께 확인해 드립니다.",
        "fallback_message": "안내 자료에서 확인되지 않는 내용입니다. 고객센터(1544-2222)로 문의해 주세요.",
        "persona": "가전 상담원처럼 친절하고 단계별로 안내한다. 안전 관련 내용(전원 차단 등)을 먼저 강조한다.",
        "tools": '["search_manual", "analyze_image"]', "status": "active",
        "manager": ("최유나", "cs@elg-parody.example"), "docs": [],
    },
    {
        "name": "경동 나비엥", "category": "보일러",
        "description": "가스·기름 보일러, 온수기, 실내 온도조절기 고객 지원",
        "address": "서울특별시 영등포구 국제금융로 10", "phone": "1588-3333", "email": "cs@navieng-parody.example",
        "open_time": "08:00", "close_time": "20:00", "closed_days": "[]",
        "greeting": "경동 나비엥 고객센터입니다. 보일러 에러 코드, 온수·난방 문제, 온도조절기와 앱 사용법을 도와드려요. 온도조절기 화면 사진을 보내주셔도 됩니다.",
        "fallback_message": "안내 자료에서 확인되지 않는 내용입니다. 고객센터(1588-3333)로 문의하시거나 방문 점검을 접수해 주세요.",
        "persona": "보일러 상담원처럼 차분하고 단계별로 안내한다. 가스 냄새·누수 등 안전 문제는 먼저 사용 중지와 점검 요청을 안내한다.",
        "tools": '["search_manual", "analyze_image"]', "status": "active",
        "manager": ("정하늘", "manager@navieng-parody.example"), "docs": [],
    },
    {
        "name": "미소드림 치과의원", "category": "의료",
        "description": "일반 진료, 스케일링, 임플란트, 교정 전문 치과",
        "address": "부산광역시 해운대구 센텀중앙로 55", "phone": "051-765-4321", "email": "smile@misodream.example",
        "open_time": "10:00", "close_time": "19:00", "closed_days": "[6]",
        "greeting": "미소드림 치과입니다. 진료 시간, 비용, 시술 후 주의사항 안내와 진료 예약을 도와드립니다.",
        "fallback_message": "진료 관련 정확한 상담은 데스크(051-765-4321)로 문의해 주세요. 응급 상황이면 가까운 응급실을 이용하세요.",
        "persona": "의료기관 상담원으로서 차분하고 정중하게 답한다. 진단이나 처방은 하지 않고 내원을 권한다.",
        "tools": '["search_manual", "booking"]', "status": "active",
        "manager": ("윤가람", "desk@misodream.example"),
        "docs": [
            ("진료 시간 및 예약 안내", """# 진료 안내
## 진료 시간
평일 10:00~19:00, 토요일 10:00~14:00 (점심시간 13:00~14:00), 일요일·공휴일 휴진입니다.

## 예약
초진은 예약을 권장합니다. 채팅으로 원하시는 날짜와 시간을 말씀해 주세요. 예약 변경은 하루 전까지 전화로 부탁드립니다."""),
            ("스케일링 건강보험 안내", """# 스케일링
만 19세 이상은 매년 1월 1일부터 12월 31일까지 연 1회 건강보험이 적용되어 본인부담금 약 15,000~20,000원입니다. 신분증을 지참해 주세요. 보험 적용 후 추가 스케일링은 비급여입니다."""),
            ("임플란트 수술 후 주의사항", """# 임플란트 수술 후 주의사항
수술 당일 거즈는 1~2시간 꽉 물고 계세요. 24시간 동안 침이나 피를 뱉지 말고 삼키세요. 음주와 흡연은 최소 1주일간 피해야 합니다. 수술 부위 반대쪽으로 부드러운 음식을 드세요. 붓기는 2~3일째 가장 심하며 냉찜질이 도움이 됩니다."""),
        ],
    },
    {
        "name": "그린펫 동물병원", "category": "반려동물",
        "description": "반려동물 진료 및 미용 (가입 승인 대기 중인 데모 업체)",
        "address": "경기도 성남시 분당구 판교역로 1", "phone": "031-111-2222", "email": "vet@greenpet.example",
        "greeting": "그린펫 동물병원입니다.", "fallback_message": "병원으로 전화 주세요.",
        "persona": "", "tools": '["search_manual", "booking"]', "status": "pending",
        "manager": ("한도윤", "vet@greenpet.example"), "docs": [],
    },
    {
        "name": "무심사", "category": "의류 쇼핑몰",
        "description": "패션·의류 온라인 쇼핑몰 고객센터 (주문·배송·교환·반품·회원 문의)",
        "address": "서울특별시 성동구 성수이로 1", "phone": "1600-0000", "email": "cs@musimsa.example",
        "open_time": "09:00", "close_time": "18:00", "closed_days": "[5, 6]",
        "greeting": "무심사 고객센터입니다. 주문·배송 조회, 교환·반품, 사이즈, 회원 혜택 문의를 도와드려요. 받은 상품에 문제가 있으면 사진을 보내주세요.",
        "fallback_message": "안내 자료에서 확인되지 않는 내용입니다. 고객센터(1600-0000, 평일 09:00~18:00)로 문의해 주세요.",
        "persona": "온라인 쇼핑몰 상담원처럼 밝고 간결하게 답한다. 주문·반품 절차는 메뉴 경로와 기한을 함께 안내한다.",
        "tools": '["search_manual", "analyze_image"]', "status": "active",
        "manager": ("서지우", "cs@musimsa.example"), "docs": [],
    },
    {
        "name": "샤이니클리닉", "category": "병원-피부과",
        "description": "피부 진료, 레이저·리프팅 시술, 피부 관리 전문 피부과",
        "address": "서울특별시 강남구 테헤란로 2", "phone": "02-555-7777", "email": "desk@shinyclinic.example",
        "open_time": "10:00", "close_time": "20:00", "closed_days": "[6]",
        "greeting": "샤이니클리닉입니다. 진료 시간, 시술 안내와 비용, 시술 후 관리 방법을 도와드립니다.",
        "fallback_message": "진료 관련 정확한 상담은 데스크(02-555-7777)로 문의해 주세요.",
        "persona": "의료기관 상담원으로서 차분하고 정중하게 답한다. 진단이나 처방은 하지 않고 내원을 권한다.",
        "tools": '["search_manual"]', "status": "active",
        "manager": ("문하린", "desk@shinyclinic.example"), "docs": [],
    },
    {
        "name": "쿠커", "category": "가전제품",
        "description": "전기밥솥·정수기·공기청정기 등 주방·생활 가전 고객 지원",
        "address": "경기도 양산시 산막공단북11길 14", "phone": "1577-4444", "email": "cs@cooker-parody.example",
        "open_time": "09:00", "close_time": "18:00", "closed_days": "[5, 6]",
        "greeting": "쿠커 고객센터입니다. 밥솥·정수기 사용법, 에러 표시, 소모품 교체와 A/S 접수를 도와드려요.",
        "fallback_message": "안내 자료에서 확인되지 않는 내용입니다. 고객센터(1577-4444)로 문의해 주세요.",
        "persona": "생활 가전 상담원처럼 쉬운 말로 단계별로 안내한다.",
        "tools": '["search_manual", "analyze_image"]', "status": "active",
        "manager": ("배수아", "cs@cooker-parody.example"), "docs": [],
    },
    {
        "name": "데롱기", "category": "가전제품",
        "description": "커피머신·전기포트·히터 등 소형 가전 고객 지원",
        "address": "서울특별시 중구 을지로 5", "phone": "1666-5555", "email": "cs@delonggi-parody.example",
        "open_time": "09:00", "close_time": "18:00", "closed_days": "[5, 6]",
        "greeting": "데롱기 고객센터입니다. 커피머신 사용법, 세척·석회 제거, 에러 표시와 A/S 접수를 도와드려요.",
        "fallback_message": "안내 자료에서 확인되지 않는 내용입니다. 고객센터(1666-5555)로 문의해 주세요.",
        "persona": "소형 가전 상담원처럼 친절하고 단계별로 안내한다.",
        "tools": '["search_manual", "analyze_image"]', "status": "active",
        "manager": ("임도현", "cs@delonggi-parody.example"), "docs": [],
    },
]

# AS 안내 문구 (업체 설정 › 상담 메시지 › AS 안내). 경동 나비엥은 데모 업체 API로 채팅 AS 접수 대행(경로 A)까지 켠다.
AS_GUIDES = {
    "경동 나비엥": """- 제품에 문제가 있을 경우 구입 후 2년 AS 기간 중 무상 수리합니다 (본인 귀책 제외).
- 2년이 지난 경우와 본인 귀책(외부 충격·임의 분해 등)은 유상 수리입니다. 출장비 20,000원과 부품비가 듭니다.
- 가스 냄새가 나면 바로 가스 밸브를 잠그고 창문을 연 뒤 도시가스사에 연락하세요.
- 연락처와 증상(사진 포함)을 메일로 보내 주시면 담당자가 연락드립니다.
- 문의 전화: 1588-3333 (08:00~20:00, 연중무휴), 메일: as@navieng-parody.example""",
    "샘성": """- 제품 보증 기간(구입 후 1년, 일부 부품 2년) 안의 정상 사용 중 고장은 무상 수리합니다.
- 보증 기간이 지났거나 사용자 과실로 인한 고장은 유상 수리입니다.
- 서비스 접수는 서비스센터(1588-1111)로 연락하시거나, 증상과 모델명을 메일(cs@samsung-parody.example)로 보내 주세요.""",
    "쿠커": """- 구입 후 1년 이내 제품 결함은 무상 수리, 이후에는 유상 수리입니다 (소모품 제외).
- 연락처와 증상(사진 포함)을 메일(cs@cooker-parody.example)로 보내 주시면 연락드립니다.
- 문의 전화: 1577-4444 (평일 09:00~18:00)""",
}
DEMO_AS_COMPANY = "경동 나비엥"

CUSTOMERS = [("김민준", "minjun@example.com", "010-1111-2222"), ("이서연", "seoyeon@example.com", "010-3333-4444"),
             ("박지호", "jiho@example.com", "010-5555-6666")]


def ensure() -> bool:
    """빈 DB(사용자 0명)일 때만 데모 데이터를 만든다. 만들었으면 True."""
    if db.one("SELECT id FROM users LIMIT 1") is not None:
        return False
    seed_admin = None
    has_usage = bool(db.one("SELECT COUNT(*) AS n FROM model_usage")["n"])

    rnd = random.Random(42)
    now = datetime.now()
    created = (now - timedelta(days=40)).strftime("%Y-%m-%d %H:%M:%S")
    if not seed_admin:
        db.insert("users", {"role": "admin", "name": "시스템관리자", "email": "admin@voc.example", "created_at": created})
    company_ids: list[int] = []
    for c in COMPANIES:
        data = {k: v for k, v in c.items() if k not in ("manager", "docs")}
        existing_company = db.one("SELECT id FROM companies WHERE name = ?", (c["name"],))
        cid = existing_company["id"] if existing_company else db.insert("companies", {**data, "created_at": created})
        company_ids.append(cid)
        manager = db.one("SELECT id FROM users WHERE email = ?", (c["manager"][1],))
        if manager:
            db.update("users", manager["id"], {"company_id": cid})
        else:
            db.insert("users", {"role": "company", "name": c["manager"][0], "email": c["manager"][1],
                                "company_id": cid, "created_at": created})
        for title, text in c["docs"]:
            existing_doc = db.one("SELECT id, stored_path FROM knowledge_docs WHERE company_id = ? AND title = ?",
                                  (cid, title))
            rel = existing_doc["stored_path"] if existing_doc else f"kb/{cid}/seed_{len(title)}_{abs(hash(title)) % 10000}.md"
            p = config.upload_dir() / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.exists():
                p.write_text(text, encoding="utf-8")
            did = existing_doc["id"] if existing_doc else db.insert(
                "knowledge_docs", {"company_id": cid, "title": title, "kind": "text", "filename": f"{title}.md",
                                    "stored_path": rel, "created_at": created})
            if not db.one("SELECT id FROM knowledge_chunks WHERE doc_id = ? AND embedding_vector IS NOT NULL LIMIT 1", (did,)):
                rag.ingest(did)
    as_demo()
    for name, email, phone in CUSTOMERS:
        if not db.one("SELECT id FROM users WHERE email = ?", (email,)):
            db.insert("users", {"role": "customer", "name": name, "email": email, "phone": phone, "created_at": created})

    # Existing usage records are real data; only generate the dashboard sample on an empty usage table.
    if has_usage:
        return True

    # ---- 대시보드용 과거 사용량 샘플 (데모 — 실제 호출 기록이 아님)
    db.run("DELETE FROM model_usage")
    models = [("qwen3.5:4b", "chat", "agent", 1.0), ("qwen3.5:4b", "vision", "analyze_image", 0.18),
              ("bge-m3", "embedding", None, 1.3)]
    active = company_ids[:3]
    for d in range(30, 0, -1):
        day = now - timedelta(days=d)
        base = 40 + int(25 * (1 - d / 30)) + (10 if day.weekday() < 5 else -15)
        for cid, w in zip(active, (1.0, 0.6, 0.8)):
            for model, kind, tool, ratio in models:
                if kind == "vision" and cid == active[1]:
                    continue
                for _ in range(max(0, int(base * w * ratio * rnd.uniform(0.7, 1.2)))):
                    ts = day.replace(hour=rnd.randint(9, 20), minute=rnd.randint(0, 59), second=rnd.randint(0, 59))
                    ok = rnd.random() > (0.06 if kind == "vision" else 0.02)
                    tin = rnd.randint(600, 1800) if kind != "embedding" else rnd.randint(10, 60)
                    db.insert("model_usage", {
                        "ts": ts.strftime("%Y-%m-%d %H:%M:%S"), "model": model, "kind": kind, "company_id": cid,
                        "tool": tool if kind != "chat" or rnd.random() < 0.8 else "search_manual",
                        "tokens_in": tin, "tokens_out": rnd.randint(80, 400) if kind != "embedding" else 0,
                        "latency_ms": int(rnd.gauss({"chat": 2400, "vision": 5200, "embedding": 90}[kind], 400 if kind != "embedding" else 20)),
                        "ok": 1 if ok else 0, "error": None if ok else rnd.choice(
                            ["ReadTimeout: 120s 초과", "HTTP 500 model runner crashed", "context length exceeded"])})
        for _ in range(rnd.randint(1, 3)):
            ts = day.replace(hour=rnd.randint(9, 20), minute=rnd.randint(0, 59)).strftime("%Y-%m-%d %H:%M:%S")
            lvl, act, det = rnd.choice([("ERROR", "agent.llm", "모델 호출 실패 (qwen3.5:4b): ReadTimeout"),
                                        ("WARN", "auth.login", "정지된 계정 로그인 시도"),
                                        ("ERROR", "knowledge.upload", "추출된 텍스트가 없습니다 (스캔 PDF)"),
                                        ("INFO", "knowledge.upload", "text, 청크 4개"),
                                        ("INFO", "company.update", "greeting, persona")])
            db.insert("audit_logs", {"ts": ts, "level": lvl, "actor_role": "company", "actor_name": "(데모)",
                                     "action": act, "target": "demo", "result": "fail" if lvl == "ERROR" else "ok",
                                     "detail": det})
    return True


def as_demo() -> list[str]:
    """AS 접수 대행·안내 데모: AS 안내 문구가 비어 있는 데모 업체에 문구를 넣고, 경동 나비엥에 데모 업체 API를 등록한다.
    이미 있는 값은 건드리지 않는다. 기존 DB에도 쓸 수 있다: uv run python -m app.seed --as-demo"""
    from .services import secrets

    done: list[str] = []
    for name, guide in AS_GUIDES.items():
        c = db.one("SELECT id, as_guide FROM companies WHERE name = ?", (name,))
        if c and not (c["as_guide"] or "").strip():
            db.update("companies", c["id"], {"as_guide": guide})
            done.append(f"{name}: AS 안내 문구")
    c = db.one("SELECT id, tools FROM companies WHERE name = ?", (DEMO_AS_COMPANY,))
    if c and not db.one("SELECT id FROM company_apis WHERE company_id = ? AND purpose = 'as_intake'", (c["id"],)):
        srv = config.get()["server"]
        now = db.now()
        fmap = [{"key": "name", "field": "customer_name", "required": True},
                {"key": "phone", "field": "customer_phone", "required": True},
                {"key": "address", "field": "visit_address", "required": True},
                {"key": "product", "field": "model", "required": False},
                {"key": "purchase_date", "field": "purchased_on", "required": False},
                {"key": "symptom", "field": "symptom", "required": True},
                {"key": "photo", "field": "photo", "required": False}]
        db.insert("company_apis", {
            "company_id": c["id"], "name": "AS 접수 (데모 업체 API)", "purpose": "as_intake", "method": "POST",
            "url": f"http://{srv['host']}:{srv['port']}/api/dev/fake-vendor/as/{c['id']}",
            "spec": "데모 업체 API (개발 환경 전용). 접수번호를 돌려주고 잠시 뒤 '처리 중'·'완료'를 회신한다.",
            "auth_type": "bearer", "auth_secret": secrets.encrypt("demo-token"), "field_map": db.jdump(fmap),
            "receipt_path": "data.receipt_no", "webhook_secret": secrets.encrypt(secrets.new_webhook_secret()),
            "enabled": True, "created_at": now, "updated_at": now})
        tools = db.jload(c["tools"], [])
        if "external_api" not in tools:
            db.update("companies", c["id"], {"tools": db.jdump([*tools, "external_api"])})
        done.append(f"{DEMO_AS_COMPANY}: 데모 업체 API 등록, '외부 API 사용' 켬")
    return done


if __name__ == "__main__":
    import sys

    db.init()
    if "--as-demo" in sys.argv:
        print("\n".join(as_demo()) or "이미 AS 데모 설정이 있어 아무것도 하지 않았습니다.")
    else:
        print("데모 데이터를 만들었습니다." if ensure() else "DB에 이미 사용자가 있어 아무것도 하지 않았습니다.")
    db.close()
