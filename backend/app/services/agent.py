"""상담 에이전트 — 채팅 서비스의 맨 위에서 질문을 판단해 필요한 도구를 호출한다.

    고객 메시지(+이미지)
          │
     [플래너]  fake: 규칙 기반 / openai: LLM tool calling
          │  필요한 도구 선택 (0개 이상, 최대 max_tool_rounds 회)
          ├─ search_manual         업체 매뉴얼 RAG 검색
          ├─ analyze_image         이미지 인식 모델 호출 (첨부 이미지가 있을 때)
          ├─ check_available_slots 예약 가능 시간 조회
          ├─ create_booking        예약 생성
          └─ list_my_bookings      내 예약 조회
          │
     [답변 생성] 도구 결과만 근거로 업체 설정(말투·인사·대체 메시지)대로 답한다

업체마다 tools 설정으로 쓸 수 있는 도구가 다르다 (예: 치과는 이미지 인식 끔).
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config, db
from . import ai, audit, booking, rag

# 업체 설정 키 → 실제 도구 이름
TOOL_GROUPS = {
    "search_manual": ["search_manual"],
    "analyze_image": ["analyze_image"],
    "booking": ["check_available_slots", "create_booking", "list_my_bookings"],
}
TOOL_LABELS = {
    "search_manual": "매뉴얼 검색(RAG)",
    "analyze_image": "이미지 인식",
    "check_available_slots": "예약 가능 시간 조회",
    "create_booking": "예약 생성",
    "list_my_bookings": "내 예약 조회",
    "llm_direct": "LLM 직접 응답",
}
TOOL_SCHEMAS = {
    "search_manual": {"type": "function", "function": {
        "name": "search_manual",
        "description": "이 업체가 등록한 매뉴얼·FAQ·안내문에서 고객 질문과 관련된 내용을 검색한다. 제품 사용법, 오류, 정책, 요금, 영업 안내 등 업체 고유 정보가 필요하면 반드시 호출.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "검색할 질문 또는 핵심어"}}, "required": ["query"]}}},
    "analyze_image": {"type": "function", "function": {
        "name": "analyze_image",
        "description": "고객이 첨부한 이미지를 이미지 인식 모델로 분석해 무엇이 보이는지(제품, 오류 코드, 표시등 등) 설명을 얻는다. 이미지가 첨부된 경우에만 호출.",
        "parameters": {"type": "object", "properties": {
            "question": {"type": "string", "description": "이미지에서 확인할 점"}}}}},
    "check_available_slots": {"type": "function", "function": {
        "name": "check_available_slots",
        "description": "업체의 예약 가능한 날짜·시간을 조회한다.",
        "parameters": {"type": "object", "properties": {
            "date": {"type": "string", "description": "YYYY-MM-DD. 생략하면 가까운 날짜 전체"}}}}},
    "create_booking": {"type": "function", "function": {
        "name": "create_booking",
        "description": "고객이 원하는 시간으로 예약(방문·상담·AS 접수)을 생성한다. 날짜와 시간이 확정됐을 때만 호출.",
        "parameters": {"type": "object", "properties": {
            "slot_at": {"type": "string", "description": "YYYY-MM-DD HH:MM"},
            "note": {"type": "string", "description": "예약 사유·증상 요약"}}, "required": ["slot_at"]}}},
    "list_my_bookings": {"type": "function", "function": {
        "name": "list_my_bookings",
        "description": "이 고객의 이 업체 예약 내역을 조회한다.",
        "parameters": {"type": "object", "properties": {}}}},
}


def enabled_tools(company: dict) -> list[str]:
    names: list[str] = []
    for key in db.jload(company.get("tools"), []):
        names += TOOL_GROUPS.get(key, [])
    return names


class Ctx:
    """한 번의 상담 요청 동안 도구들이 공유하는 상태."""

    def __init__(self, company: dict, customer: dict, conv_id: int, text: str, image: Path | None):
        self.company, self.customer, self.conv_id = company, customer, conv_id
        self.text, self.image = text, image
        self.trace: list[dict] = []
        self.sources: list[dict] = []
        self.image_desc: str | None = None
        self.results: dict[str, Any] = {}   # 도구 이름 → 마지막 결과 (원본)
        self.args: dict[str, dict] = {}


def _source_view(hit: dict) -> dict:
    meta = hit["meta"]
    body = hit["text"].split("\n", 1)[-1]
    return {"doc_title": hit["doc_title"], "score": hit["score"], "excerpt": body[:300],
            "page": meta.get("page"), "section": meta.get("section"),
            "image_url": f"/api/files/{meta['image']}" if meta.get("image") else None}


def execute(ctx: Ctx, name: str, args: dict) -> Any:
    """도구 실행 + trace 기록. 결과는 LLM 에게 줄 수 있는 JSON 직렬화 가능 값."""
    t0 = time.perf_counter()
    ok, result = True, None
    try:
        if name not in enabled_tools(ctx.company):
            result = {"error": f"이 업체는 '{TOOL_LABELS.get(name, name)}' 도구를 사용하지 않습니다."}
        elif name == "search_manual":
            hits = rag.search(ctx.company["id"], args.get("query") or ctx.text)
            for h in hits:
                if h["chunk_id"] not in {s.get("chunk_id") for s in ctx.sources}:
                    ctx.sources.append({"chunk_id": h["chunk_id"], **_source_view(h)})
            result = [{"title": h["doc_title"], "score": h["score"], "content": h["context"],
                       **({"image_caption": h["meta"].get("caption")} if h["meta"].get("image") else {})}
                      for h in hits] or {"found": False, "message": "관련 매뉴얼을 찾지 못함"}
        elif name == "analyze_image":
            if not ctx.image:
                result = {"error": "첨부된 이미지가 없습니다."}
            else:
                ctx.image_desc = ai.describe_image(ctx.image, args.get("question") or ctx.text,
                                                   company_id=ctx.company["id"])
                result = {"description": ctx.image_desc}
        elif name == "check_available_slots":
            slots = booking.available_slots(ctx.company, args.get("date"))
            result = {d: [s[11:] for s in v] for d, v in slots.items()} or {"message": "가능한 시간이 없습니다."}
        elif name == "create_booking":
            result = booking.create(ctx.company, ctx.customer, args.get("slot_at", ""), args.get("note", ""), ctx.conv_id)
            if result.get("ok"):
                audit.log("booking.create", user=ctx.customer, target=f"company:{ctx.company['id']}",
                          detail=result["slot_at"])
        elif name == "list_my_bookings":
            result = booking.my_bookings(ctx.company, ctx.customer) or {"message": "예약 내역이 없습니다."}
        else:
            result = {"error": f"알 수 없는 도구: {name}"}
    except Exception as e:  # noqa: BLE001
        ok, result = False, {"error": str(e)}
    ms = int((time.perf_counter() - t0) * 1000)
    ctx.results[name], ctx.args[name] = result, args
    summary = json.dumps(result, ensure_ascii=False)
    ctx.trace.append({"tool": name, "label": TOOL_LABELS.get(name, name), "args": args, "ok": ok,
                      "ms": ms, "summary": summary[:200]})
    return result


# ============================================================ 가짜 모드 (규칙 기반 플래너)

BOOK_RE = re.compile(r"예약|방문|접수|일정|스케줄|출장|기사")
BOOK_LIST_RE = re.compile(r"(예약|접수).*(확인|조회|내역|언제)|내\s*예약")
SMALLTALK_RE = re.compile(r"^(안녕|하이|hi|hello|감사|고마|ㄱㅅ|ㅎㅇ|네|넵|알겠|좋아요|수고)", re.I)


def _fake_plan(ctx: Ctx) -> None:
    tools = enabled_tools(ctx.company)
    text = ctx.text.strip()
    if ctx.image and "analyze_image" in tools:
        execute(ctx, "analyze_image", {"question": text})
    if BOOK_RE.search(text) and "create_booking" in tools:
        if BOOK_LIST_RE.search(text):
            execute(ctx, "list_my_bookings", {})
            return
        date, tm = booking.parse_datetime(text)
        if date and tm:
            execute(ctx, "create_booking", {"slot_at": f"{date} {tm}", "note": text[:100]})
        else:
            execute(ctx, "check_available_slots", {"date": date} if date else {})
        return
    if not ctx.image and len(text) <= 15 and SMALLTALK_RE.search(text):
        ctx.trace.append({"tool": "llm_direct", "label": TOOL_LABELS["llm_direct"], "args": {}, "ok": True,
                          "ms": 0, "summary": "도구 없이 응답"})
        return
    if text and "search_manual" in tools:
        execute(ctx, "search_manual", {"query": text})


def _fake_answer(ctx: Ctx) -> str:
    c = ctx.company
    parts: list[str] = []
    last = ctx.results
    if any(t["tool"] == "llm_direct" for t in ctx.trace):
        last = {**last, "llm_direct": True}
    if ctx.image_desc:
        parts.append(f"첨부하신 이미지를 확인했습니다.\n> {ctx.image_desc}")
    elif ctx.image:
        parts.append("이미지 인식 기능을 사용하지 않는 업체라 첨부 이미지는 분석하지 못했습니다.")
    if "check_available_slots" in last:
        slots = booking.available_slots(c, ctx.args["check_available_slots"].get("date"))
        if slots:
            lines = [f"- {booking.label(v[0])[:-6]} : " + ", ".join(s[11:] for s in v[:6]) for v in slots.values()]
            parts.append("예약 가능한 시간은 다음과 같습니다.\n" + "\n".join(lines[:4])
                         + "\n\n원하시는 날짜와 시간을 말씀해 주세요. (예: \"내일 오후 3시 예약해 주세요\")")
        else:
            parts.append(f"죄송합니다. 요청하신 날짜에는 예약 가능한 시간이 없습니다. 전화({c['phone']})로 문의해 주세요.")
    if "create_booking" in last:
        r = last["create_booking"] if isinstance(last["create_booking"], dict) else {}
        if r.get("ok"):
            parts.append(f"✅ {booking.label(r['slot_at'])} 로 예약되었습니다. (예약번호 #{r['booking_id']})\n"
                         f"변경·취소는 {c['phone']} 로 연락 주세요.")
        else:
            alt = ", ".join(booking.label(s) for s in r.get("alternatives", [])[:4])
            parts.append(f"{r.get('reason', '예약하지 못했습니다.')}" + (f"\n가능한 시간: {alt}" if alt else ""))
    if "list_my_bookings" in last:
        rows = booking.my_bookings(c, ctx.customer)
        if rows:
            st = {"booked": "예약", "done": "완료", "canceled": "취소"}
            parts.append("고객님의 예약 내역입니다.\n" + "\n".join(
                f"- #{r['id']} {booking.label(r['slot_at'])} [{st.get(r['status'], r['status'])}]" for r in rows))
        else:
            parts.append("등록된 예약이 없습니다.")
    if "search_manual" in last:
        if ctx.sources:
            top = ctx.sources[0]
            parts.append(f"'{top['doc_title']}' 안내에 따르면 다음과 같습니다.\n\n{top['excerpt']}")
            if len(ctx.sources) > 1:
                parts.append("관련 안내: " + ", ".join(f"'{s['doc_title']}'" for s in ctx.sources[1:]))
        else:
            parts.append(c.get("fallback_message") or "죄송합니다. 문의하신 내용은 상담원 확인이 필요합니다.")
    if "llm_direct" in last:
        parts.append("네, 무엇을 도와드릴까요? 궁금하신 점을 편하게 말씀해 주세요.")
    if BOOK_RE.search(ctx.text) and "create_booking" not in enabled_tools(c):
        parts.append(f"이 업체는 채팅 예약을 지원하지 않습니다. 전화({c['phone']})로 예약해 주세요.")
    if not parts:
        parts.append(c.get("fallback_message") or "죄송합니다. 다시 한 번 말씀해 주시겠어요?")
    return "\n\n".join(parts) + "\n\n(가짜 AI 모드 응답 — 실제 모델 연결 시 자연스러운 문장으로 생성됩니다)"


# ============================================================ 실제 모드 (LLM tool calling)

def _system_prompt(c: dict) -> str:
    wd = "월화수목금토일"
    closed = ", ".join(wd[i] for i in db.jload(c.get("closed_days"), []))
    from datetime import timedelta
    today = datetime.now()
    names = ["오늘", "내일", "모레"]
    dates = ", ".join(f"{names[i] if i < 3 else ''}{(today + timedelta(days=i)).strftime('%Y-%m-%d')}({wd[(today + timedelta(days=i)).weekday()]})"
                      for i in range(7))
    return f"""너는 '{c['name']}'({c.get('category') or ''})의 고객 상담 챗봇이다.
오늘은 {datetime.now().strftime('%Y-%m-%d %H:%M')} ({wd[datetime.now().weekday()]}요일)이다.
날짜표: {dates}

[업체 정보]
- 소개: {c.get('description') or '-'}
- 주소: {c.get('address') or '-'} / 전화: {c.get('phone') or '-'}
- 영업시간: {c.get('open_time')}~{c.get('close_time')}, 휴무: {closed or '없음'}

[상담 지침]
{c.get('persona') or '친절하고 간결하게 답한다.'}

[규칙]
1. 업체 고유 정보(제품, 오류, 정책, 가격 등)는 반드시 search_manual 로 찾은 내용만 근거로 답한다. 지어내지 않는다.
2. 이미지가 첨부되면 analyze_image 로 먼저 확인한다.
3. 예약: 고객이 날짜와 시간을 모두 말했으면 바로 create_booking 을 호출한다(날짜는 날짜표 기준). 시간이 정해지지 않았으면 check_available_slots 로 빈 시간을 알려 준다.
   create_booking 결과가 ok:true 일 때만 "예약되었습니다" 라고 말한다. 실패하면 대안 시간을 안내한다.
4. 찾지 못하면 다음 문장으로 안내한다: "{c.get('fallback_message') or '상담원 확인이 필요합니다.'}"
5. 한국어로, 3~6문장 이내로 답한다."""


def _llm_run(ctx: Ctx, history: list[dict]) -> str:
    tools = [TOOL_SCHEMAS[n] for n in enabled_tools(ctx.company) if n != "analyze_image" or ctx.image]
    user_text = ctx.text or "(이미지만 보냄)"
    if ctx.image:
        user_text += "\n[고객이 이미지를 첨부함 — analyze_image 로 확인 가능]"
    messages: list[dict] = [{"role": "system", "content": _system_prompt(ctx.company)}, *history,
                            {"role": "user", "content": user_text}]
    for _ in range(config.get()["ai"]["max_tool_rounds"]):
        msg = ai.chat(messages, tools=tools or None, company_id=ctx.company["id"], tool_tag="agent")
        calls = msg.get("tool_calls") or []
        if (not calls and not ctx.trace and "search_manual" in enabled_tools(ctx.company)
                and ctx.text and not SMALLTALK_RE.search(ctx.text.strip())):
            # 안전장치: 소형 모델이 검색 없이 답하려 하면 매뉴얼 검색을 한 번 강제하고 다시 답하게 한다
            result = execute(ctx, "search_manual", {"query": ctx.text})
            ctx.trace[-1]["label"] += " (자동)"
            messages.append({"role": "user", "content": "[시스템: 매뉴얼 검색 결과]\n"
                             + json.dumps(result, ensure_ascii=False)[:4000]
                             + "\n위 검색 결과를 근거로 고객 질문에 다시 답하라."})
            continue
        if not calls:
            if not ctx.trace:
                ctx.trace.append({"tool": "llm_direct", "label": TOOL_LABELS["llm_direct"], "args": {},
                                  "ok": True, "ms": 0, "summary": "도구 없이 응답"})
            return msg.get("content") or ""
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
        for call in calls:
            fn = call["function"]
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except ValueError:
                args = {}
            result = execute(ctx, fn["name"], args)
            messages.append({"role": "tool", "tool_call_id": call.get("id", fn["name"]),
                             "content": json.dumps(result, ensure_ascii=False)[:4000]})
    msg = ai.chat(messages, company_id=ctx.company["id"], tool_tag="agent-final")
    return msg.get("content") or ""


# ============================================================ 진입점

def respond(company: dict, customer: dict, conv_id: int, text: str, image: Path | None) -> dict:
    ctx = Ctx(company, customer, conv_id, text, image)
    t0 = time.perf_counter()
    if ai.mode() == "fake":
        _fake_plan(ctx)
        content = _fake_answer(ctx)
        audit.usage("fake-rule-planner", "chat", company_id=company["id"], tool="agent",
                    tokens_in=audit.approx_tokens(text) + 300, tokens_out=audit.approx_tokens(content),
                    latency_ms=int((time.perf_counter() - t0) * 1000) + 3)
    else:
        rows = db.all("""SELECT role, content FROM messages WHERE conversation_id = ? AND content IS NOT NULL
                         ORDER BY id DESC LIMIT 8""", (conv_id,))
        history = [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
        try:
            content = _llm_run(ctx, history)
        except ai.AIError as e:
            audit.log("agent.llm", user=customer, target=f"company:{company['id']}", result="fail", detail=str(e))
            ctx.trace.append({"tool": "fallback", "label": "LLM 오류 → 규칙 기반 대체", "args": {}, "ok": False,
                              "ms": 0, "summary": str(e)[:200]})
            _fake_plan(ctx)
            content = _fake_answer(ctx)
    return {"content": content, "trace": ctx.trace, "sources": ctx.sources[:4],
            "latency_ms": int((time.perf_counter() - t0) * 1000)}
