"""첫 실행 때 데모 데이터 생성 (가상 업체·사용자·매뉴얼 + 대시보드용 과거 30일 사용량 샘플).
데이터를 처음부터 다시 만들려면 backend/data 폴더를 지우고 다시 실행한다."""
from __future__ import annotations

import random
import struct
import zlib
from datetime import datetime, timedelta

from . import config, db
from .services import rag

COMPANIES = [
    {
        "name": "온누리 가전서비스", "category": "가전 AS",
        "description": "세탁기·냉장고·에어컨 출장 수리 및 점검 서비스",
        "address": "서울특별시 중구 세종대로 110", "phone": "02-1234-5678", "email": "cs@onnuri.example",
        "open_time": "09:00", "close_time": "18:00", "closed_days": "[6]",
        "greeting": "안녕하세요, 온누리 가전서비스입니다 🙂\n제품 오류 코드, 사용 방법, 출장 수리 예약을 도와드려요. 고장 부위 사진을 보내주시면 함께 확인해 드립니다.",
        "fallback_message": "해당 내용은 매뉴얼에서 확인되지 않습니다. 정확한 안내를 위해 고객센터(02-1234-5678)로 연락 주시거나 출장 점검을 예약해 주세요.",
        "persona": "가전 수리 전문 상담원처럼 친절하고 단계별로 안내한다. 안전 관련 내용(전원 차단 등)은 먼저 강조한다.",
        "tools": '["search_manual", "analyze_image", "booking"]', "status": "active",
        "manager": ("정하늘", "manager@onnuri.example"),
        "docs": [
            ("드럼세탁기 오류 코드 안내", """# 드럼세탁기 오류 코드
## E1 급수 오류
물이 들어오지 않을 때 표시됩니다. 수도꼭지가 잠겨 있는지, 급수 호스가 꺾이거나 얼지 않았는지 확인하세요. 급수 필터에 이물질이 있으면 청소 후 다시 작동하세요.

## OE 배수 오류
물이 빠지지 않을 때 표시됩니다. 배수 필터(제품 앞면 오른쪽 아래 덮개 안)를 청소하고, 배수 호스가 꺾이지 않았는지 확인하세요. 필터 청소 전 반드시 전원을 끄고 잔수를 먼저 빼 주세요.

## UE 불균형 오류
세탁물이 한쪽으로 쏠려 탈수가 되지 않을 때 표시됩니다. 세탁물을 고르게 펴 주고, 이불 등 큰 빨래는 단독 세탁하세요.

## dE 문 열림 오류
도어가 제대로 닫히지 않았을 때 표시됩니다. 문 사이에 세탁물이 끼어 있지 않은지 확인하고 '딸깍' 소리가 날 때까지 닫으세요.

## LE 모터 오류 / tE 온도 센서 오류
부품 점검이 필요한 오류입니다. 전원 플러그를 뽑고 10분 후 다시 켜도 같은 오류가 나오면 출장 점검을 예약하세요."""),
            ("보증 기간 및 출장 수리 비용", """# 보증 및 비용 안내
## 무상 보증 기간
구입일로부터 1년간 제품 결함에 대해 무상 수리합니다. 핵심 부품(인버터 모터, 컴프레서)은 10년 보증입니다. 구입 영수증 또는 제품 등록 정보가 필요합니다.

## 출장비
보증 기간 내 제품 결함: 출장비 무료.
보증 기간 경과 또는 고객 과실: 출장비 18,000원 + 부품비 + 기술료가 청구됩니다. 야간·주말 출장은 운영하지 않습니다.

## 수리 예약
평일 09:00~18:00 사이 1시간 단위로 방문 예약이 가능합니다. 상담 채팅에서 원하는 날짜와 시간을 말씀하시면 바로 예약됩니다."""),
            ("세탁기 정기 관리 방법", """# 세탁기 관리
## 배수 필터 청소 (월 1회 권장)
1. 전원을 끄고 플러그를 뽑습니다.
2. 앞면 오른쪽 아래 서비스 덮개를 엽니다.
3. 잔수 호스를 빼서 물을 받아낸 뒤 필터를 시계 반대 방향으로 돌려 빼냅니다.
4. 이물질을 씻어내고 다시 끼웁니다.

## 통세척
한 달에 한 번 '통세척' 코스를 세제 없이 실행하면 곰팡이와 냄새를 줄일 수 있습니다. 세탁 후 문을 열어 두어 내부를 건조하세요."""),
        ],
        "image": ("배수 필터 위치 그림", "드럼세탁기 앞면 오른쪽 아래 서비스 덮개 안에 있는 배수 필터 위치를 표시한 그림. 동그란 필터 손잡이와 잔수 호스가 보인다. OE 배수 오류 때 청소하는 부품.", "배수필터, OE, 배수 오류"),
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
        "name": "한빛 인터넷 고객센터", "category": "통신",
        "description": "가정용 인터넷·와이파이 공유기 고객 지원",
        "address": "대전광역시 서구 둔산로 100", "phone": "1588-0000", "email": "help@hanbit-net.example",
        "open_time": "09:00", "close_time": "21:00", "closed_days": "[]",
        "greeting": "한빛 인터넷입니다. 인터넷 연결 문제, 공유기 설정, 요금 문의를 도와드립니다. 공유기 불빛 사진을 보내주시면 상태를 확인해 드릴게요.",
        "fallback_message": "확인이 어려운 문의입니다. 1588-0000 으로 연락 주시면 상담원이 도와드립니다.",
        "persona": "IT 지원 상담원처럼 쉬운 용어로 한 단계씩 안내한다.",
        "tools": '["search_manual", "analyze_image"]', "status": "active",
        "manager": ("오세진", "admin@hanbit-net.example"),
        "docs": [
            ("공유기 표시등(LED) 상태 안내", """# 공유기 LED 상태
## POWER (전원)
초록색이면 정상, 꺼져 있으면 전원 어댑터 연결을 확인하세요.

## WAN / 인터넷
초록색 깜빡임: 정상 통신 중.
주황색 또는 빨간색: 인터넷 회선이 연결되지 않은 상태입니다. 벽면 단자와 공유기 WAN 포트의 랜선을 다시 꽂고 공유기 전원을 30초간 껐다 켜세요. 계속되면 회선 장애일 수 있어 기사 점검이 필요합니다.

## WiFi
꺼져 있으면 공유기 뒷면 WiFi 버튼을 3초간 누르세요."""),
            ("와이파이 비밀번호 변경", """# 와이파이 비밀번호 변경
1. 공유기에 연결된 PC나 휴대폰에서 브라우저로 192.168.0.1 에 접속합니다.
2. 공유기 아래 스티커의 관리자 비밀번호로 로그인합니다.
3. [무선 설정] > [보안] 에서 새 비밀번호(8자 이상)를 입력하고 저장합니다."""),
            ("요금제 및 해지 안내", """# 요금 및 해지
기본 500M 요금제 월 33,000원, 1G 요금제 월 38,500원(3년 약정 기준, 부가세 포함)입니다. 약정 기간 내 해지하면 남은 기간에 따라 할인 반환금(위약금)이 발생합니다. 이사 시에는 이전 설치가 무료입니다."""),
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
        # 지식 문서는 업체 담당자가 화면에서 직접 등록한다 (시드는 업체·담당자만).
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
]

CUSTOMERS = [("김민준", "minjun@example.com", "010-1111-2222"), ("이서연", "seoyeon@example.com", "010-3333-4444"),
             ("박지호", "jiho@example.com", "010-5555-6666")]


def _png(w: int, h: int, draw) -> bytes:
    """의존성 없이 간단한 PNG 생성 (데모 이미지용)."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw += bytes(draw(x, y))
    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def _washer(x: int, y: int) -> tuple[int, int, int]:
    """세탁기 앞면 + 오른쪽 아래 배수 필터(빨간 원 강조)."""
    if not (40 <= x <= 280 and 20 <= y <= 300):
        return (244, 246, 250)
    if (x - 160) ** 2 + (y - 140) ** 2 <= 75 ** 2:
        return (70, 90, 120) if (x - 160) ** 2 + (y - 140) ** 2 >= 60 ** 2 else (190, 210, 235)
    if 40 <= y <= 50:
        return (60, 70, 90)
    if 215 <= x <= 265 and 250 <= y <= 290:
        if (x - 240) ** 2 + (y - 270) ** 2 <= 14 ** 2:
            return (200, 40, 40)
        return (150, 160, 175)
    return (225, 228, 234)


def ensure() -> bool:
    has_users = db.one("SELECT id FROM users LIMIT 1") is not None
    seed_admin = db.one("SELECT id FROM users WHERE email = 'admin@voc.example'")
    if has_users and not seed_admin:
        return False
    companies_complete = all(db.one("SELECT id FROM companies WHERE name = ?", (c["name"],)) for c in COMPANIES)
    managers_complete = all(db.one("SELECT id FROM users WHERE email = ?", (c["manager"][1],)) for c in COMPANIES)
    customers_complete = all(db.one("SELECT id FROM users WHERE email = ?", (email,)) for _, email, _ in CUSTOMERS)
    has_usage = bool(db.one("SELECT COUNT(*) AS n FROM model_usage")["n"])
    if has_users and companies_complete and managers_complete and customers_complete and has_usage:
        return False

    rnd = random.Random(42)
    now = datetime.now()
    created = (now - timedelta(days=40)).strftime("%Y-%m-%d %H:%M:%S")
    if not seed_admin:
        db.insert("users", {"role": "admin", "name": "시스템관리자", "email": "admin@voc.example", "created_at": created})
    company_ids: list[int] = []
    for c in COMPANIES:
        data = {k: v for k, v in c.items() if k not in ("manager", "docs", "image")}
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
        if c.get("image"):
            title, caption, tags = c["image"]
            existing_doc = db.one("SELECT id, stored_path FROM knowledge_docs WHERE company_id = ? AND title = ?",
                                  (cid, title))
            rel = existing_doc["stored_path"] if existing_doc else f"kb/{cid}/seed_washer_filter.png"
            image_path = config.upload_dir() / rel
            image_path.parent.mkdir(parents=True, exist_ok=True)
            if not image_path.exists():
                image_path.write_bytes(_png(320, 320, _washer))
            did = existing_doc["id"] if existing_doc else db.insert(
                "knowledge_docs", {"company_id": cid, "title": title, "kind": "image",
                                   "filename": "washer_filter.png", "stored_path": rel,
                                   "image_caption": caption, "tags": tags, "created_at": created})
            if not db.one("SELECT id FROM knowledge_chunks WHERE doc_id = ? AND embedding_vector IS NOT NULL LIMIT 1", (did,)):
                rag.ingest(did)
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
