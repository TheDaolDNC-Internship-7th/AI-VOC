"""상담 에이전트 — 채팅 서비스의 맨 위에서 질문을 판단해 필요한 도구를 호출한다.

    고객 메시지(+이미지)
          │
     [플래너]  fake: 규칙 기반 / openai: LLM tool calling
          │  필요한 도구 선택 (0개 이상, 최대 max_tool_rounds 회)
          ├─ 일반 대화             도구 없이 Qwen 직접 응답
          ├─ search_manual         업체 매뉴얼 RAG 검색
          └─ analyze_image         고객 첨부 이미지 분석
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
from typing import Any, Callable

from .. import config, db
from . import ai, as_intake, audit, progress, rag

# 업체 설정 키 → 실제 도구 이름
TOOL_GROUPS = {
    "search_manual": ["search_manual"],
    "analyze_image": ["analyze_image"],
    "external_api": [],   # LLM 도구 아님: AS 접수 대행(경로 A) 사용 여부 스위치 (services/as_intake)
}
TOOL_LABELS = {
    "search_manual": "매뉴얼 검색(RAG)",
    "analyze_image": "이미지 인식",
    "llm_direct": "일반 대화(도구 없이 응답)",
    "as_guide": "AS 안내",
    "contact_check": "연락처 검증",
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
}


def enabled_tools(company: dict) -> list[str]:
    names: list[str] = []
    for key in db.jload(company.get("tools"), []):
        names += TOOL_GROUPS.get(key, [])
    return names


class Ctx:
    """한 번의 상담 요청 동안 도구들이 공유하는 상태."""

    def __init__(self, company: dict, customer: dict, conv_id: int | None, text: str, image: Path | None):
        self.company, self.customer, self.conv_id = company, customer, conv_id  # conv_id None = 비회원(저장 안 함)
        self.pending_question: str | None = None  # 직전 답변에서 추가 정보를 물었다면 그 원 질문
        self.progress_id: str | None = None        # 화면에 보여 줄 준비 단계 id (services/progress)
        self.on_event: Callable[[dict], None] | None = None   # 스트리밍 응답: {"stage"} {"delta"} {"reset"} 을 받는다
        self.streamed = False                      # 답변 글자를 이미 화면에 보냈는지
        self.suppress_stream = False               # 한자 혼입 감지 후 현재 답변 스트림 중단
        self.text, self.image = text, image
        self.trace: list[dict] = []
        self.sources: list[dict] = []
        self.image_desc: str | None = None
        self.image_relevant: bool | None = None
        self.results: dict[str, Any] = {}   # 도구 이름 → 마지막 결과 (원본)
        self.args: dict[str, dict] = {}
        # AS 안내 (services/as_intake): 의도가 보일 때만 업체 안내 문구·접수 API 를 쓴다
        self.as_intent = self.as_direct = False
        self.as_guide = ""
        self.as_api: dict | None = None


def _source_view(hit: dict) -> dict:
    meta = hit["meta"]
    body = hit["text"].split("\n", 1)[-1]
    return {"doc_title": hit["doc_title"], "score": hit["score"], "excerpt": body[:300],
            "page": meta.get("page"), "section": meta.get("section"),
            "image_url": f"/api/files/{meta['image']}" if meta.get("image") else None}


def _emit(ctx: Ctx, event: dict) -> None:
    if ctx.on_event is None:
        return
    try:
        ctx.on_event(event)
    except Exception:  # noqa: BLE001 — 화면 전달이 실패해도 답변 생성은 계속한다
        pass


def _stage(ctx: Ctx, stage: str) -> None:
    """준비 단계 기록: 1초 조회용(progress)과 스트리밍 화면 둘 다에."""
    progress.set(ctx.progress_id, stage)
    _emit(ctx, {"stage": stage})


def _delta(ctx: Ctx, piece: str) -> None:
    if ctx.suppress_stream:
        return
    if ai.contains_han(piece):
        _reset(ctx)
        ctx.suppress_stream = True
        return
    ctx.streamed = True
    _emit(ctx, {"delta": piece})


def _reset(ctx: Ctx) -> None:
    """이미 보낸 글자를 화면에서 지우게 한다 (그 답을 쓰지 않게 된 경우)."""
    ctx.suppress_stream = False
    if ctx.streamed:
        ctx.streamed = False
        _emit(ctx, {"reset": True})


def _stream_whole(ctx: Ctx, text: str, *, size: int = 16, delay_s: float = 0.02) -> None:
    """모델 없이 만든 답변(가짜 AI)을 실제 모델처럼 조각으로 흘려 보낸다 (화면 개발·시연용)."""
    if ctx.on_event is None:
        return
    for k in range(0, len(text), size):
        _delta(ctx, text[k:k + size])
        time.sleep(delay_s)


def execute(ctx: Ctx, name: str, args: dict) -> Any:
    """도구 실행 + trace 기록. 결과는 LLM 에게 줄 수 있는 JSON 직렬화 가능 값."""
    t0 = time.perf_counter()
    ok, result = True, None
    if name == "search_manual":
        _stage(ctx, progress.SEARCH)
    elif name == "analyze_image" and ctx.image:
        _stage(ctx, progress.IMAGE)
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

SMALLTALK_RE = re.compile(
    r"^(?:안녕(?:하세요)?|하이|hi|hello|감사(?:합니다|해요)?|고마워요|고맙습니다|ㄱㅅ|ㅎㅇ|네|넵|예|"
    r"알겠습니다|좋아요|수고(?:하세요|하셨습니다)?)[\s.!?~]*$", re.I,
)
MANUAL_QUERY_RE = re.compile(
    r"제품|모델(?:명|번호)?|매뉴얼|설명서|보일러|세탁기|냉장고|에어컨|공유기|치과|"
    r"사용법|사용 방법|작동|조작|설치|연결|와이.?파이|온수|난방|온도|에러|오류|고장|코드|"
    r"표시등|램프|버튼|점검|수리|\ba\s*/?\s*s\b|보증|비용|가격|요금|환불|교환|해지|"
    r"정책|운영시간|영업시간|관리|청소|필터|예약|변경|취소", re.I,
)
FOLLOWUP_RE = re.compile(r"그럼|그거|그건|이거|이건|아까|방금|더 자세히|더 설명|그 방법|그 내용")
ISSUE_RE = re.compile(r"오류|에러|고장|문제|작동하지 않|안\s?(?:돼|되|나오|켜지|작동)|전원이|물이 안|온수가 안")
VAGUE_SUPPORT_RE = re.compile(r"도와줘|도와주세요|알려줘|알려주세요|어떻게 해야|어떻게 해|해결해|안\s?(?:돼|되|나오|켜지)|잘 안|문제가 있어|문제 생겼|고장 난 것 같")
DETAIL_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{1,5}[- ]?\d{1,5}(?!\d)|(?<!\d)\d{2,4}(?!\d)|모델(?:명|번호)?\s*[:은는이가]?\s*\S+", re.I)


def _is_smalltalk(text: str) -> bool:
    return bool(SMALLTALK_RE.fullmatch(text.strip()))


def _needs_manual_search(text: str, history: list[dict] | None = None) -> bool:
    if MANUAL_QUERY_RE.search(text or "") or VAGUE_SUPPORT_RE.search(text or ""):
        return True
    if FOLLOWUP_RE.search(text or ""):
        recent = (history or [])[-6:]
        previous_answers = [m.get("content", "") for m in recent if m.get("role") == "assistant"]
        previous_user = [m.get("content", "") for m in recent if m.get("role") == "user"]
        return any(MANUAL_QUERY_RE.search(answer) for answer in previous_answers) or any(
            MANUAL_QUERY_RE.search(question or "") for question in previous_user)
    return False


def _pending_from_trace(trace: list, prev_user: Callable[[], str | None]) -> str | None:
    """직전 답변의 trace 에 추가 정보 요청(clarify)이 있으면 원 질문을 돌려준다. prev_user = 그 답변 직전 고객 말."""
    clarifications = [t for t in trace if isinstance(t, dict) and t.get("tool") == "clarify"]
    if not clarifications:
        return None
    args = clarifications[-1].get("args") or {}
    if args.get("query"):
        return str(args["query"])
    if args.get("image_description"):
        return f"첨부 이미지 분석: {args['image_description']}"
    return prev_user() or None


def _pending_rag_question(conv_id: int) -> str | None:
    """저장된 대화: 직전 응답에서 추가 정보를 물었는지 확인하고, 원 질문을 돌려준다."""
    assistant = db.one("SELECT id, trace FROM messages WHERE conversation_id = ? AND role = 'assistant' ORDER BY id DESC LIMIT 1",
                       (conv_id,))
    if not assistant:
        return None

    def prev_user() -> str | None:
        user = db.one("SELECT content FROM messages WHERE conversation_id = ? AND role = 'user' AND id < ? ORDER BY id DESC LIMIT 1",
                      (conv_id, assistant["id"]))
        return (user or {}).get("content")
    return _pending_from_trace(db.jload(assistant.get("trace"), []), prev_user)


def _pending_from_history(history: list[dict]) -> str | None:
    """화면이 보낸 이력(비회원 상담·업체 종합 테스트): 마지막 답변의 trace 로 _pending_rag_question 과 같은 판단을 한다."""
    for i in range(len(history) - 1, -1, -1):
        if history[i].get("role") == "assistant":
            before = [h for h in history[:i] if h.get("role") == "user"]
            return _pending_from_trace(history[i].get("trace") or [], lambda: before[-1]["content"] if before else None)
    return None


def _weak_or_ambiguous_search(ctx: Ctx, query: str) -> bool:
    if ctx.as_direct and (ctx.as_guide or ctx.as_api):
        return False    # 수리·접수를 직접 요청: 되묻지 않고 AS 안내로 답한다
    threshold = config.get()["rag"].get("clarify_score", 0.35)
    if not ctx.sources or max((float(s.get("score") or 0) for s in ctx.sources), default=0) < threshold:
        return True
    compact = re.sub(r"\s+", "", query)
    return bool(ISSUE_RE.search(query) and not DETAIL_RE.search(query) and len(compact) <= 24)


def _clarification_reply(ctx: Ctx, query: str, *, already_clarified: bool = False) -> str:
    if already_clarified:
        return ctx.company.get("fallback_message") or "아직 등록된 안내에서 정확한 답을 찾지 못했습니다. 상담원에게 문의해 주세요."
    if ISSUE_RE.search(query) and not DETAIL_RE.search(query):
        question = "어떤 제품인지, 화면에 표시된 오류 코드와 문제가 발생하는 상황을 알려주시겠어요?"
    elif not DETAIL_RE.search(query):
        question = "어떤 제품이나 서비스에 관한 질문인지, 모델명이나 현재 상황을 조금 더 알려주시겠어요?"
    else:
        question = "정확한 안내를 위해 문제가 발생한 상황이나 확인하신 내용을 조금만 더 설명해 주시겠어요?"
    ctx.trace.append({"tool": "clarify", "label": "추가 정보 확인", "args": {"query": query}, "ok": True,
                      "ms": 0, "summary": question})
    return question


def _image_is_relevant(ctx: Ctx) -> bool:
    """Use the company's own manuals to determine whether an uploaded image is in scope."""
    if not ctx.image_desc:
        return False
    if "search_manual" in enabled_tools(ctx.company):
        execute(ctx, "search_manual", {"query": f"{ctx.text} {ctx.image_desc}".strip()})
        if ctx.sources and max(float(s.get("score") or 0) for s in ctx.sources) >= config.get()["rag"].get("clarify_score", 0.35):
            return True
    return False


def _fake_plan(ctx: Ctx) -> None:
    tools = enabled_tools(ctx.company)
    text = ctx.text.strip()
    if ctx.image and "analyze_image" in tools:
        execute(ctx, "analyze_image", {"question": text})
    if text and "search_manual" in tools and _needs_manual_search(text):
        execute(ctx, "search_manual", {"query": text})
    if not any(t["tool"] == "search_manual" for t in ctx.trace):
        ctx.trace.append({"tool": "llm_direct", "label": TOOL_LABELS["llm_direct"], "args": {}, "ok": True,
                          "ms": 0, "summary": "일반 대화 경로"})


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
    if ctx.as_guide:
        parts.append("AS 안내\n\n" + ctx.as_guide)
    if ctx.as_api:
        parts.append("로그인하시면 아래 버튼으로 바로 접수하실 수 있어요." if ctx.conv_id is None
                     else "아래 버튼으로 바로 접수하실 수 있어요.")
    if not parts:
        parts.append(c.get("fallback_message") or "죄송합니다. 다시 한 번 말씀해 주시겠어요?")
    return "\n\n".join(parts) + "\n\n(가짜 AI 모드 응답 — 실제 모델 연결 시 자연스러운 문장으로 생성됩니다)"


# ============================================================ 실제 모드 (LLM tool calling)

def _system_prompt(c: dict, *, image_attached: bool = False, as_block: str = "") -> str:
    wd = "월화수목금토일"
    closed = ", ".join(wd[i] for i in db.jload(c.get("closed_days"), []))
    from datetime import timedelta
    today = datetime.now()
    names = ["오늘", "내일", "모레"]
    dates = ", ".join(f"{names[i] if i < 3 else ''}{(today + timedelta(days=i)).strftime('%Y-%m-%d')}({wd[(today + timedelta(days=i)).weekday()]})"
                      for i in range(7))
    prompt = f"""너는 '{c['name']}'({c.get('category') or ''})의 고객 상담 챗봇이다.
오늘은 {datetime.now().strftime('%Y-%m-%d %H:%M')} ({wd[datetime.now().weekday()]}요일)이다.
날짜표: {dates}

[업체 정보]
- 소개: {c.get('description') or '-'}
- 주소: {c.get('address') or '-'} / 전화: {c.get('phone') or '-'}
- 영업시간: {c.get('open_time')}~{c.get('close_time')}, 휴무: {closed or '없음'}

[상담 지침]
{c.get('persona') or '친절하고 간결하게 답한다.'}

[규칙]
0. 모든 고객용 문장은 자연스러운 한국어로만 작성한다. 한자나 중국어·일본어 문자를 쓰지 않는다. 업체명·제품명은 제공된 표기를 유지하고, 그 외 외국어는 꼭 필요한 고유명사만 허용한다.
1. 인사, 잡담, 일반 지식 질문에는 도구 없이 바로 답한다. 업체 정보가 필요하지 않은 질문에 매뉴얼 검색을 하지 않는다.
2. 이 업체의 제품, 서비스, 사용법, 오류, 정책, 가격, 운영 정보가 질문의 핵심이면 search_manual을 호출하고 검색 근거에 맞춰 답한다. 검색 결과에 없는 사실은 추측하지 않는다.
3. 검색 결과가 없거나 질문에 답할 근거가 부족하면 다음 안내를 사용한다: "{c.get('fallback_message') or '상담원 확인이 필요합니다.'}"
4. 이미지 분석 결과는 눈에 보이는 대상과 불확실한 추정을 구분한다. 이미지에 없는 세부 사항을 단정하지 않는다.
5. 절차는 읽기 쉬운 순서로 안내하고, 사용자의 언어에 맞춰 자연스럽고 충분한 설명을 제공한다. 불필요한 반복과 도구·모델·내부 처리 언급은 피한다.
6. 예약 생성·조회는 아직 지원하지 않는다. 예약 요청에는 업체 연락처를 안내한다."""
    if as_block:
        prompt += "\n\n" + as_block
    if image_attached:
        return prompt + """

[현재 요청은 이미지 상담]
이번 답변은 방금 첨부된 이미지를 중심으로 한다. 최근 대화는 사용자가 현재 메시지에서 이전 내용을 가리키거나 이미지와 직접 관련될 때만 참고하고, 무관한 이전 주제로 답변을 돌리지 않는다.
이미지 분석 결과에 보이는 내용을 먼저 설명한다. 사용자가 별도 질문을 쓰지 않았다면 이미지의 주요 대상을 1~2문장으로 묘사하되, 최근 대화가 사진의 맥락을 분명히 설명하면 그 연결도 반영한다.
분석 결과가 이미지와 관련 없거나 비어 있으면 추측하지 말고 분석이 어려웠다고 짧게 알린다."""
    return prompt


def _llm_run(ctx: Ctx, history: list[dict]) -> str:
    enabled = enabled_tools(ctx.company)
    if ctx.image:
        if "analyze_image" not in enabled:
            ctx.trace.append({"tool": "analyze_image", "label": "이미지 인식 비활성화", "args": {},
                              "ok": False, "ms": 0, "summary": "업체 설정에서 이미지 인식이 꺼져 있음"})
            return "이 업체는 이미지 인식을 사용하지 않아 첨부된 사진을 확인할 수 없습니다. 업체에 문의해 주세요."
        execute(ctx, "analyze_image", {"question": ctx.text or "이미지에 무엇이 보이는지 한국어로 간단히 설명해 주세요."})
        if not ctx.image_desc:
            return "첨부된 이미지를 분석하지 못했습니다. 다른 사진으로 다시 시도해 주세요."
        ctx.image_relevant = _image_is_relevant(ctx)
        if not ctx.image_relevant:
            ctx.trace.append({"tool": "clarify", "label": "업체 문의 범위 확인",
                              "args": {"query": ctx.text, "image_description": ctx.image_desc}, "ok": True,
                              "ms": 0, "summary": "이미지가 업체 매뉴얼과 관련 있는지 확인되지 않음"})
            return ("사진은 확인했지만 이 업체의 제품이나 서비스와 관련된 내용인지는 찾지 못했습니다. "
                    "어떤 제품·서비스에 관한 문의인지, 사진에서 확인이 필요한 점을 함께 알려주시겠어요?")
    pending_question = ctx.pending_question
    retrieval_query = f"{pending_question}\n추가 정보: {ctx.text}" if pending_question else ctx.text
    if pending_question:
        if "search_manual" not in enabled:
            return ctx.company.get("fallback_message") or "매뉴얼 검색을 사용할 수 없어 안내를 찾지 못했습니다. 상담원에게 문의해 주세요."
        result = execute(ctx, "search_manual", {"query": retrieval_query})
        if _weak_or_ambiguous_search(ctx, retrieval_query):
            return _clarification_reply(ctx, retrieval_query, already_clarified=True)
    tools = ([TOOL_SCHEMAS["search_manual"]]
             if "search_manual" in enabled and not pending_question and not ctx.image and not _is_smalltalk(ctx.text) else [])
    user_text = ctx.text or "(이미지만 보냄)"
    if pending_question:
        user_text = (f"이전 문의: {pending_question}\n추가로 알려준 내용: {ctx.text}\n"
                     "이 정보를 합쳐 매뉴얼 근거로 답변해 주세요.")
        user_text += "\n\n[관련 매뉴얼 검색 결과]\n" + json.dumps(result, ensure_ascii=False)[:4000]
    if ctx.image:
        user_text += "\n\n[현재 첨부 이미지 분석 결과]\n" + ctx.image_desc
        if "search_manual" in ctx.results:
            user_text += "\n\n[업체 매뉴얼 관련성 검색 결과]\n" + json.dumps(ctx.results["search_manual"], ensure_ascii=False)[:4000]
    # 이미지가 중심이 되도록 최근 대화만 남기고, 시스템 지침에 따라 관련 맥락만 활용한다.
    relevant_history = [] if pending_question else (history[-4:] if ctx.image else history)
    as_block = as_intake.guide_block(ctx.company, direct=ctx.as_direct, api=ctx.as_api,
                                     guest=ctx.conv_id is None) if ctx.as_intent else ""
    messages: list[dict] = [{"role": "system", "content": _system_prompt(ctx.company, image_attached=bool(ctx.image),
                                                                         as_block=as_block)}, *relevant_history,
                            {"role": "user", "content": user_text}]
    for i in range(config.get()["ai"]["max_tool_rounds"]):
        # 첫 호출은 질문 판단(도구 선택), 도구 결과를 받은 뒤의 호출은 사실상 답변 작성
        _stage(ctx, progress.UNDERSTAND if i == 0 and not ctx.trace else progress.WRITE)
        # 도구 없이 답하면 서버가 대신 검색하고 그 답은 버릴 질문이면, 이 호출의 글자는 보내지 않는다
        auto_search = (not any(t["tool"] == "search_manual" for t in ctx.trace)
                       and "search_manual" in enabled and _needs_manual_search(ctx.text, history))
        msg = ai.chat(messages, tools=tools or None, company_id=ctx.company["id"], tool_tag="agent",
                      on_text=None if ctx.on_event is None or auto_search else (lambda p: _delta(ctx, p)))
        calls = msg.get("tool_calls") or []
        if calls:
            _reset(ctx)     # 글을 쓰다가 도구를 고른 경우: 쓰던 글은 답이 아니다
        if not calls and auto_search:
            # 업체 지식이 필요한 질문인데 모델이 검색을 생략하면 한 번 검색해 답변 근거로 제공한다.
            result = execute(ctx, "search_manual", {"query": ctx.text})
            if _weak_or_ambiguous_search(ctx, ctx.text):
                return _clarification_reply(ctx, ctx.text)
            ctx.trace[-1]["label"] += " (자동)"
            messages.append({"role": "user", "content": "[업체 매뉴얼 검색 결과]\n"
                             + json.dumps(result, ensure_ascii=False)[:4000]
                             + "\n검색 결과를 근거로 답하라. 근거가 부족하면 업체의 안내 문구를 사용하라."})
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
            if fn["name"] == "search_manual" and _weak_or_ambiguous_search(ctx, args.get("query") or ctx.text):
                return _clarification_reply(ctx, args.get("query") or ctx.text)
            messages.append({"role": "tool", "tool_call_id": call.get("id", fn["name"]),
                             "content": json.dumps(result, ensure_ascii=False)[:4000]})
    _stage(ctx, progress.WRITE)
    msg = ai.chat(messages, company_id=ctx.company["id"], tool_tag="agent-final",
                  on_text=None if ctx.on_event is None else (lambda p: _delta(ctx, p)))
    return msg.get("content") or ""


def _repair_han_output(ctx: Ctx, content: str) -> str:
    """Rewrite rare mixed-script model output before returning it to the customer."""
    if not ai.contains_han(content):
        return content
    _reset(ctx)
    ctx.suppress_stream = False
    fallback = "답변을 한국어로 정리하지 못했어요. 질문을 조금 바꿔서 다시 말씀해 주세요."

    def use_fallback() -> str:
        ctx.suppress_stream = False
        _stream_whole(ctx, fallback)
        return fallback

    messages = [
        {"role": "system", "content": (
            "너는 한국어 문장 교정기다. 입력된 상담 답변의 뜻과 사실을 그대로 유지하면서 "
            "자연스러운 한국어로 다시 쓴다. 한자, 중국어, 일본어 문자는 절대 쓰지 않는다. "
            "새로운 정보나 인사말을 덧붙이지 말고 교정된 답변만 출력한다."
        )},
        {"role": "user", "content": content},
    ]
    try:
        repaired = ai.chat(messages, company_id=ctx.company["id"], tool_tag="korean-output-repair",
                           on_text=None if ctx.on_event is None else (lambda p: _delta(ctx, p)))
        text = (repaired.get("content") or "").strip()
    except ai.AIError:
        _reset(ctx)
        return use_fallback()
    if ai.contains_han(text):
        _reset(ctx)
        return use_fallback()
    return text or use_fallback()


# ============================================================ 진입점

def respond(company: dict, customer: dict, conv_id: int | None, text: str, image: Path | None,
            history: list[dict] | None = None, progress_id: str | None = None,
            on_event: Callable[[dict], None] | None = None) -> dict:
    """이전 대화를 어디서 읽을지:
    - history 없음: 저장된 대화(conv_id)에서 읽는다 (고객·업체 사용자 상담).
    - history 있음: 화면이 보낸 이전 대화를 쓴다, 오래된 순 [{role, content, trace?}], 이번 메시지 제외.
      비회원 상담(conv_id=None)과 업체 '종합 테스트'(conv_id=0)가 쓰며 DB에 저장하지 않는다.
    progress_id: 화면이 답을 기다리며 준비 단계를 읽을 id (없으면 기록 안 함).
    on_event: 스트리밍 응답용. 준비 단계 {"stage"}, 답변 글자 조각 {"delta"}, 보낸 글자 지우기 {"reset"} 를 받는다.
      모델이 쓰지 않는 답(되묻기·안내 문구·규칙 기반 대체)은 조각 없이 반환 값으로만 나온다."""
    try:
        return _respond(company, customer, conv_id, text, image, history, progress_id, on_event)
    finally:
        progress.done(progress_id)


def _respond(company: dict, customer: dict, conv_id: int | None, text: str, image: Path | None,
             history: list[dict] | None, progress_id: str | None,
             on_event: Callable[[dict], None] | None = None) -> dict:
    ctx = Ctx(company, customer, conv_id, text, image)
    ctx.progress_id, ctx.on_event = progress_id, on_event
    _stage(ctx, progress.UNDERSTAND)
    t0 = time.perf_counter()
    _detect_as(ctx, history)
    if ai.mode() == "fake":
        _fake_plan(ctx)
        content = _fake_answer(ctx)
        _stage(ctx, progress.WRITE)
        _stream_whole(ctx, content)
        audit.usage("fake-rule-planner", "chat", company_id=company["id"], tool="agent",
                    tokens_in=audit.approx_tokens(text) + 300, tokens_out=audit.approx_tokens(content),
                    latency_ms=int((time.perf_counter() - t0) * 1000) + 3)
    else:
        if history is None:
            rows = db.all("""SELECT role, content FROM messages
                             WHERE conversation_id = ? AND content IS NOT NULL
                               AND id < (SELECT MAX(id) FROM messages WHERE conversation_id = ? AND role = 'user')
                             ORDER BY id DESC LIMIT 8""", (conv_id, conv_id))
            llm_history = [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
            ctx.pending_question = _pending_rag_question(conv_id)
        else:
            # 실제 상담(DB)과 같은 규칙: content 가 NULL 이 아닌 최근 8개 (사진만 보낸 빈 문자열도 포함)
            past = [m for m in history if m.get("role") in ("user", "assistant") and m.get("content") is not None]
            llm_history = [{"role": m["role"], "content": m["content"]} for m in past[-8:]]
            ctx.pending_question = _pending_from_history(history)
        try:
            content = _llm_run(ctx, llm_history)
            content = _repair_han_output(ctx, content)
        except ai.AIError as e:
            audit.log("agent.llm", user=customer, target=f"company:{company['id']}", result="fail", detail=str(e))
            if config.get()["model_profile"] == "runpod":
                raise
            _reset(ctx)     # 쓰다 만 답은 지우고 규칙 기반 답변으로 대신한다
            ctx.trace.append({"tool": "fallback", "label": "LLM 오류 → 규칙 기반 대체", "args": {}, "ok": False,
                              "ms": 0, "summary": str(e)[:200]})
            _fake_plan(ctx)
            content = _fake_answer(ctx)
    content, cards = _finish_as(ctx, content)
    return {"content": content, "trace": ctx.trace, "sources": ctx.sources[:4], "cards": cards,
            "latency_ms": int((time.perf_counter() - t0) * 1000)}


def _detect_as(ctx: Ctx, history: list[dict] | None) -> None:
    """AS 의도 판단 → 업체 안내 문구·접수 API 준비. 안내 문구도 접수 API 도 없는 업체는 아무것도 하지 않는다."""
    if history is None:
        rows = db.all("""SELECT role, content FROM messages WHERE conversation_id = ? AND content IS NOT NULL
                         ORDER BY id DESC LIMIT 7""", (ctx.conv_id,)) if ctx.conv_id else []
        history = [r for r in reversed(rows)][:-1]   # 방금 저장한 이번 질문은 뺀다
    ctx.as_intent, ctx.as_direct = as_intake.detect(ctx.text, history)
    if not ctx.as_intent:
        return
    ctx.as_guide = (ctx.company.get("as_guide") or "").strip()
    ctx.as_api = as_intake.intake_api(ctx.company)
    if not ctx.as_guide and not ctx.as_api:
        ctx.as_intent = ctx.as_direct = False


def _finish_as(ctx: Ctx, content: str) -> tuple[str, list[dict]]:
    """AS 안내를 쓴 답변: 지어낸 연락처를 지우고, 접수 대행 업체면 [AS 접수하기] 카드를 붙인다."""
    if not ctx.as_intent:
        return content, []
    path = "접수 대행" if ctx.as_api else "안내 문구"
    ctx.trace.append({"tool": "as_guide", "label": TOOL_LABELS["as_guide"], "args": {"direct": ctx.as_direct},
                      "ok": True, "ms": 0, "summary": f"AS 의도 감지 → {path}"})
    found = json.dumps(ctx.results.get("search_manual") or "", ensure_ascii=False)
    content, removed = as_intake.scrub_contacts(content, [*as_intake.company_texts(ctx.company), found, ctx.text])
    if removed:
        ctx.trace.append({"tool": "contact_check", "label": TOOL_LABELS["contact_check"], "args": {}, "ok": True,
                          "ms": 0, "summary": f"등록되지 않은 연락처 {removed}건을 지움"})
    return content, [as_intake.card(ctx.as_api, conv_id=ctx.conv_id)] if ctx.as_api else []
