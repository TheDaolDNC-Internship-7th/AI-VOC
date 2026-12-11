"""모델 호출 계층. 모드별로 같은 함수 시그니처를 제공한다 → 모델 교체가 설정 변경만으로 가능.

- fake   : 모델 없이 동작 (템플릿 답변·해시 임베딩)
- openai : OpenAI 호환 /v1/chat/completions, /v1/embeddings (Ollama, llama-server, vLLM …)
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import mimetypes
import re
import time
import zlib
from pathlib import Path
from typing import Any, Callable

import httpx

from .. import config
from . import audit


class AIError(RuntimeError):
    pass


def contains_han(text: str) -> bool:
    """Return whether user-facing text contains CJK ideographs (Han characters)."""
    return bool(re.search(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", text or ""))


def cfg() -> dict:
    return config.get()["ai"]


def mode() -> str:
    return cfg()["mode"]


def models_info() -> list[dict]:
    """관리자 화면 '사용 모델 현황' 의 모델 목록."""
    c, e = cfg(), config.get()["embedding"]
    fake = mode() == "fake"
    return [
        {"role": "상담 에이전트 (플래너·답변)", "kind": "chat",
         "model": "fake-rule-planner" if fake else c["chat_model"], "endpoint": "-" if fake else c["base_url"]},
        {"role": "이미지 인식 도구", "kind": "vision",
         "model": "fake-vision" if fake else c["vision_model"], "endpoint": "-" if fake else c["base_url"]},
        {"role": "임베딩 (RAG)", "kind": "embedding",
         "model": f"hash-ngram-{e['dim']}" if e["mode"] == "hash" else e["model"],
         "endpoint": "-" if e["mode"] == "hash" else c["base_url"]},
    ]


# ---------------------------------------------------------------- chat (tool calling)

def chat(messages: list[dict], *, tools: list[dict] | None = None, company_id: int | None = None,
         tool_tag: str | None = None, model: str | None = None, kind: str = "chat",
         on_text: Callable[[str], None] | None = None, options: dict | None = None) -> dict:
    """OpenAI 호환 chat completion 1회. 반환: choices[0].message (dict, 끝난 이유 finish_reason 포함).
    on_text 를 주면 스트리밍으로 받아 답변 글자 조각을 생기는 대로 넘긴다 (반환 값은 같다).
    options 는 요청 본문에 덧붙일 값 (temperature·max_tokens 등, 설정값보다 우선)."""
    c = cfg()
    model = model or c["chat_model"]
    body: dict[str, Any] = {"model": model, "messages": messages, "temperature": c.get("temperature", 0.3)}
    if tools:
        body["tools"] = tools
    body.update(c.get("extra_body") or {})
    body.update(options or {})
    if on_text is not None:
        sent: list[str] = []
        try:
            return _chat_stream(c, model, body, messages, company_id, tool_tag, kind,
                                lambda piece: (sent.append(piece), on_text(piece)))
        except AIError:
            if sent:            # 글자를 이미 보냈으면 다시 부르지 않는다 (화면에 같은 답이 두 번 나오지 않게)
                raise
            # 서버가 스트리밍을 지원하지 않는 경우 등: 한 번에 받는 방식으로 다시 시도 (실패는 사용량 기록에 남아 있음)
    t0 = time.perf_counter()
    try:
        r = httpx.post(f"{c['base_url'].rstrip('/')}/chat/completions", json=body,
                       headers={"Authorization": f"Bearer {c.get('api_key', '')}"}, timeout=c["timeout_s"])
        r.raise_for_status()
        data = r.json()
        msg = data["choices"][0]["message"]
        msg["finish_reason"] = data["choices"][0].get("finish_reason")
        u = data.get("usage") or {}
        audit.usage(model, kind, company_id=company_id, tool=tool_tag,
                    tokens_in=u.get("prompt_tokens") or audit.approx_tokens(messages),
                    tokens_out=u.get("completion_tokens") or audit.approx_tokens(msg.get("content") or ""),
                    latency_ms=int((time.perf_counter() - t0) * 1000))
        if msg.get("content"):
            msg["content"] = strip_think(msg["content"])
        return msg
    except Exception as e:  # noqa: BLE001 — 모든 모델 오류를 사용량·오류 로그에 남긴다
        audit.usage(model, kind, company_id=company_id, tool=tool_tag, ok=False, error=str(e)[:500],
                    latency_ms=int((time.perf_counter() - t0) * 1000))
        raise AIError(f"모델 호출 실패 ({model}): {e}") from e


def strip_think(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def visible_text(raw: str) -> str:
    """스트리밍 중인 글에서 화면에 보여도 되는 부분. 생각(<think>…</think>) 구간을 빼고,
    아직 닫히지 않은 <think> 이후와 끝에 걸쳐 있는 태그 조각('<thi' 등)은 보류한다."""
    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.S)
    if "<think>" in text:
        text = text[:text.index("<think>")]
    for k in range(min(len(text), 6), 0, -1):
        if "<think>".startswith(text[-k:]):
            return text[:-k].lstrip()
    return text.lstrip()


def _chat_stream(c: dict, model: str, body: dict, messages: list[dict], company_id: int | None,
                 tool_tag: str | None, kind: str, on_text: Callable[[str], None]) -> dict:
    """stream=true 로 받아 OpenAI 형식 message 로 합친다.
    글자(delta.content)는 이어 붙이며 보여도 되는 새 부분만 on_text 로 넘기고,
    도구 호출(delta.tool_calls)은 index 별로 조각을 합친다. 사용량은 마지막 usage 줄에서 받는다."""
    body = {**body, "stream": True, "stream_options": {"include_usage": True}}
    raw, shown = "", ""
    calls: dict[int, dict] = {}
    usage: dict = {}
    t0 = time.perf_counter()
    try:
        with httpx.stream("POST", f"{c['base_url'].rstrip('/')}/chat/completions", json=body,
                          headers={"Authorization": f"Bearer {c.get('api_key', '')}"},
                          timeout=c["timeout_s"]) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                chunk = json.loads(data)
                usage = chunk.get("usage") or usage
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    for tc in delta.get("tool_calls") or []:
                        cur = calls.setdefault(tc.get("index", len(calls)),
                                               {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                        cur["id"] = tc.get("id") or cur["id"]
                        fn = tc.get("function") or {}
                        cur["function"]["name"] += fn.get("name") or ""
                        cur["function"]["arguments"] += fn.get("arguments") or ""
                    if delta.get("content"):
                        raw += delta["content"]
                        vis = visible_text(raw)
                        if len(vis) > len(shown) and vis.startswith(shown):
                            on_text(vis[len(shown):])
                            shown = vis
    except Exception as e:  # noqa: BLE001 — 모든 모델 오류를 사용량·오류 로그에 남긴다
        audit.usage(model, kind, company_id=company_id, tool=tool_tag, ok=False, error=f"stream: {e}"[:500],
                    latency_ms=int((time.perf_counter() - t0) * 1000))
        raise AIError(f"모델 호출 실패 ({model}): {e}") from e
    content = strip_think(raw)
    audit.usage(model, kind, company_id=company_id, tool=tool_tag,
                tokens_in=usage.get("prompt_tokens") or audit.approx_tokens(messages),
                tokens_out=usage.get("completion_tokens") or audit.approx_tokens(content),
                latency_ms=int((time.perf_counter() - t0) * 1000))
    msg: dict[str, Any] = {"role": "assistant", "content": content}
    if calls:
        msg["tool_calls"] = [calls[i] for i in sorted(calls)]
    return msg


def image_data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def describe_image(path: Path, question: str = "", *, company_id: int | None = None) -> str:
    """이미지 인식 도구. 고객 첨부 이미지 분석·매뉴얼 이미지 캡션 생성에 쓴다."""
    if mode() == "fake":
        t0 = time.perf_counter()
        size = path.stat().st_size
        desc = (f"[가짜 비전 모델] '{path.name}' 이미지({size // 1024}KB)를 받았습니다. "
                "실제 모드에서는 비전 모델이 이미지 속 제품·오류 표시·문구를 읽어 설명합니다.")
        audit.usage("fake-vision", "vision", company_id=company_id, tool="analyze_image",
                    tokens_in=800, tokens_out=audit.approx_tokens(desc),
                    latency_ms=int((time.perf_counter() - t0) * 1000) + 5)
        return desc
    prompt = question or (
        "이 이미지를 매뉴얼 검색용으로 분석하라. 실제로 보이는 제목, 라벨, 숫자, 오류 코드와 문구를 "
        "가능한 한 정확히 옮기고, 이어서 그림·도표·제품·부품·절차의 의미를 한국어로 설명하라. "
        "확실히 읽히지 않는 부분은 추측하지 말고 판독 불가라고 표시하라."
    )
    msg = chat([{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": image_data_url(path)}},
    ]}], company_id=company_id, tool_tag="analyze_image", model=cfg()["vision_model"], kind="vision")
    return msg.get("content") or ""


# ---------------------------------------------------------------- embedding

def _hash_embed(text: str, dim: int) -> list[float]:
    """글자 1·2·3-gram 을 해시해 고정 차원 벡터로. 모델 없이 '비슷한 글자' 를 찾는 수준."""
    v = [0.0] * dim
    t = re.sub(r"\s+", " ", text.lower())
    for n, w in ((1, 0.3), (2, 1.0), (3, 0.7)):
        for i in range(len(t) - n + 1):
            g = t[i:i + n]
            if g.strip() == "":
                continue
            h = zlib.crc32(g.encode())
            v[h % dim] += w if (h >> 16) & 1 else -w
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / norm for x in v]


def embed(texts: list[str], *, company_id: int | None = None) -> list[list[float]]:
    e = config.get()["embedding"]
    t0 = time.perf_counter()
    if e["mode"] == "hash":
        out = [_hash_embed(t, e["dim"]) for t in texts]
        audit.usage(f"hash-ngram-{e['dim']}", "embedding", company_id=company_id,
                    tokens_in=sum(audit.approx_tokens(t) for t in texts),
                    latency_ms=int((time.perf_counter() - t0) * 1000))
        return out
    # 큰 매뉴얼은 청크가 수백 개라 한 번에 보내면 CPU 에서 timeout_s 를 넘긴다 → batch_size 개씩 나눠 요청.
    # 요청 하나가 모델 호출 1회이므로 사용량도 묶음마다 기록한다.
    c = cfg()
    size = max(1, int(e.get("batch_size", 32)))
    batches = [texts[i:i + size] for i in range(0, len(texts), size)]
    out: list[list[float]] = []
    for n, batch in enumerate(batches, start=1):
        t0 = time.perf_counter()
        try:
            r = httpx.post(f"{c['base_url'].rstrip('/')}/embeddings", json={"model": e["model"], "input": batch},
                           headers={"Authorization": f"Bearer {c.get('api_key', '')}"}, timeout=c["timeout_s"])
            r.raise_for_status()
            data = r.json()["data"]
            out += [_normalize(d["embedding"]) for d in sorted(data, key=lambda d: d["index"])]
            audit.usage(e["model"], "embedding", company_id=company_id,
                        tokens_in=sum(audit.approx_tokens(t) for t in batch),
                        latency_ms=int((time.perf_counter() - t0) * 1000))
        except Exception as ex:  # noqa: BLE001
            audit.usage(e["model"], "embedding", company_id=company_id, ok=False, error=str(ex)[:500],
                        latency_ms=int((time.perf_counter() - t0) * 1000))
            where = f" — {n}/{len(batches)}번째 묶음" if len(batches) > 1 else ""
            raise AIError(f"임베딩 실패 ({e['model']}{where}): {ex}") from ex
    return out


def _normalize(v: list[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def file_digest(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:12]
