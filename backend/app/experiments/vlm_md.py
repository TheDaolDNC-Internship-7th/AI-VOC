"""실험: 매뉴얼 페이지를 비전 모델(Qwen)이 직접 마크다운으로 옮기기 vs 현재 OCR.

PDF의 글자 레이어를 정답으로 삼아, 같은 페이지 이미지를 두 방식으로 읽은 결과를 비교한다.
(글자 레이어가 있는 PDF를 '스캔본처럼' 이미지로만 넣어 정확도를 잰다.)

    cd backend
    uv run python -m app.experiments.vlm_md transcribe <PDF> --out data/experiments/bn81 [--pages 1-5] [--workers 2]
    uv run python -m app.experiments.vlm_md ocr        <PDF> --out data/experiments/bn81
    uv run python -m app.experiments.vlm_md score      --out data/experiments/bn81

RunPod 모델을 쓰려면 실행 전에 RunPod 설정을 환경변수로 넣는다 (개인 .env는 그대로):
    set -a; source ../.env.runpod; set +a
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import tempfile
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from .. import config

PROMPT = """이 이미지는 제품 사용 설명서의 한 페이지다. 페이지 내용을 마크다운으로 원문 그대로 옮겨라.

규칙:
- 요약·의역·생략 금지. 보이는 글자를 한 글자도 바꾸지 말고 그대로 옮긴다. 숫자·단위·모델명·기호는 특히 정확히.
- 제목은 글자 크기와 위계에 맞춰 #, ##, ### 로 표시한다.
- 표는 마크다운 표로 옮긴다. 병합된 셀은 해당하는 모든 행에 같은 값을 채운다.
- 목록은 - 또는 1. 로, 들여쓴 보조 설명은 하위 목록으로.
- 2단 레이아웃이면 왼쪽 단을 끝까지 읽은 뒤 오른쪽 단을 읽는다.
- 그림·도식은 [그림: 무엇을 보여주는지 한 문장] 으로 쓴다. 그림 속 라벨은 의미 있을 때만 문장에 넣는다.
- 글자 대신 쓰인 버튼·경고 아이콘은 [아이콘: 이름] 으로 쓴다.
- 페이지 번호는 쓰지 않는다.
- 읽을 수 없는 글자는 [판독불가] 로 쓴다. 추측해서 채우지 않는다.
- 마크다운 본문만 출력한다. 앞뒤 설명이나 ``` 코드블록으로 감싸지 않는다."""

HINT = """

[참고: 같은 페이지의 OCR 결과]
아래는 같은 페이지를 글자 인식기(OCR)로 읽은 결과다. 줄 순서·표 구조는 엉망일 수 있지만 글자 자체는 대체로 정확하다.
- 단어와 표현은 OCR 결과를 우선한다. 이미지에서 다르게 보이면 이미지를 다시 확인하고, 뜻이 통한다고 바꿔 쓰지 않는다.
- 숫자·모델명은 이미지와 OCR을 함께 확인한다.
- 제목·표·목록·읽는 순서는 이미지를 기준으로 잡는다.
- 한국어 설명서이므로 한자·일본어 글자를 쓰지 않는다.

{ocr}"""


# ---------------------------------------------------------------- 공통

def _pages(spec: str | None, n: int) -> list[int]:
    if not spec:
        return list(range(1, n + 1))
    out: list[int] = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return [p for p in out if 1 <= p <= n]


def _render(pdf_path: Path, page_no: int, dpi: int, dest: Path) -> Path:
    import pymupdf
    with pymupdf.open(pdf_path) as pdf:
        pdf[page_no - 1].get_pixmap(dpi=dpi, alpha=False).save(dest)
    return dest


def _truth(pdf_path: Path, out: Path) -> None:
    """PDF 글자 레이어 = 정답."""
    import pymupdf
    (out / "truth").mkdir(parents=True, exist_ok=True)
    with pymupdf.open(pdf_path) as pdf:
        for i, page in enumerate(pdf, start=1):
            # 첫 줄의 페이지 번호는 뺀다 (두 방식 모두 페이지 번호는 옮기지 않는다)
            text = re.sub(rf"\A\s*{i}\s*\n", "", page.get_text())
            (out / "truth" / f"p{i:03d}.txt").write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- ① 비전 모델 → 마크다운

TEXT_HINT = """

[참고: 같은 페이지의 PDF 글자 데이터]
아래는 이 PDF 페이지에 들어 있는 글자 데이터다. 글자는 100% 정확하지만 줄 순서·표 구조·제목 위계는 섞여 있다.
- 본문 글자는 반드시 아래 글자 데이터의 표현을 그대로 쓴다. 단어를 바꾸거나 다듬지 않는다.
- 제목·표·목록·읽는 순서는 이미지를 보고 잡는다.
- 그림 속 글자처럼 글자 데이터에 없는 내용은 이미지에서 읽는다.
- 한국어 설명서이므로 한자·일본어 글자를 쓰지 않는다.

{text}"""

FOLDERS = {None: "vlm", "ocr": "vlm_hint", "text": "vlm_text"}
_FOREIGN = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff]")


def _problem(md: str, finish: str | None) -> str | None:
    """보호 장치: 잘림·반복·외국 글자."""
    if finish == "length":
        return "length"
    lines = [ln.strip() for ln in md.splitlines() if ln.strip()]
    if lines and Counter(lines).most_common(1)[0][1] >= 15:
        return "repeat"
    if _FOREIGN.search(md):
        return "foreign"
    return None


def _ask_vlm(prompt: str, png: Path, max_tokens: int, temperature: float = 0) -> tuple[str, dict]:
    a = config.get()["ai"]
    url = "data:image/png;base64," + base64.b64encode(png.read_bytes()).decode()
    body = {"model": a["vision_model"], "temperature": temperature, "max_tokens": max_tokens,
            "reasoning_effort": "none",  # Ollama: 생각 모드 끔 (켜면 토큰을 생각에 다 씀)
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": url}}]}]}
    r = httpx.post(a["base_url"].rstrip("/") + "/chat/completions", json=body,
                   headers={"Authorization": f"Bearer {a['api_key']}"}, timeout=600)
    r.raise_for_status()
    data = r.json()
    choice = data["choices"][0]
    text = re.sub(r"^```(?:markdown|json)?\s*|\s*```$", "", (choice["message"].get("content") or "").strip())
    return text, {"finish": choice.get("finish_reason"), "usage": data.get("usage")}


def _vlm_page(pdf_path: Path, page_no: int, out: Path, dpi: int, max_tokens: int, hint: str | None = None) -> dict:
    folder = FOLDERS[hint]
    prompt = PROMPT
    if hint == "ocr":
        prompt += HINT.format(ocr=(out / "ocr" / f"p{page_no:03d}.txt").read_text(encoding="utf-8"))
    elif hint == "text":
        prompt += TEXT_HINT.format(text=(out / "truth" / f"p{page_no:03d}.txt").read_text(encoding="utf-8"))
    t0 = time.perf_counter()
    tries = []
    with tempfile.TemporaryDirectory() as tmp:
        png = _render(pdf_path, page_no, dpi, Path(tmp) / "p.png")
        md, info = _ask_vlm(prompt, png, max_tokens)
        bad = _problem(md, info["finish"])
        if bad:                                   # 한 번 다시 (온도를 조금 올려 같은 반복을 피함)
            tries.append(bad)
            md, info = _ask_vlm(prompt, png, max_tokens, temperature=0.3)
            bad = _problem(md, info["finish"])
        if bad and hint:                          # 그래도 안 되면 참고 자료 없이
            tries.append(bad)
            md, info = _ask_vlm(PROMPT, png, max_tokens)
            bad = _problem(md, info["finish"])
            tries.append("fallback")
    meta = {"page": page_no, "seconds": round(time.perf_counter() - t0, 1), **info, "retries": tries,
            "problem": bad}
    (out / folder / f"p{page_no:03d}.md").write_text(md, encoding="utf-8")
    (out / folder / f"p{page_no:03d}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    print(f"p{page_no:03d} {meta['seconds']:6.1f}s finish={meta['finish']} retries={tries} "
          f"out={(meta['usage'] or {}).get('completion_tokens')}", flush=True)
    return meta


def transcribe(args) -> None:
    import pymupdf
    out = Path(args.out)
    folder = FOLDERS[args.hint]
    (out / folder).mkdir(parents=True, exist_ok=True)
    _truth(Path(args.pdf), out)
    with pymupdf.open(args.pdf) as pdf:
        pages = _pages(args.pages, len(pdf))
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        metas = list(pool.map(lambda p: _vlm_page(Path(args.pdf), p, out, args.dpi, args.max_tokens, args.hint),
                              pages))
    wall = time.perf_counter() - t0
    print(f"{folder}: pages={len(pages)} workers={args.workers} wall={wall:.0f}s "
          f"avg/page={sum(m['seconds'] for m in metas) / len(metas):.1f}s throughput={wall / len(pages):.1f}s/page "
          f"retried={sum(bool(m['retries']) for m in metas)} unresolved={sum(bool(m['problem']) for m in metas)}")


# ---------------------------------------------------------------- 실험 1: OCR로 사후 검증

VERIFY_PROMPT = """너는 설명서 전사 검수자다. 이 페이지 이미지를 마크다운으로 옮긴 결과에서 아래 단어들이 이미지와 다를 수 있다.
각 단어를 이미지에서 직접 찾아 확인하라. (참고로 글자 인식기 OCR은 괄호 안처럼 읽었다. OCR도 틀릴 수 있다.)

{items}

이미지와 다르게 옮긴 단어만 고쳐라. 이미지와 같으면 넣지 않는다. 뜻이 통해도 이미지의 글자와 다르면 고친다.
한자·일본어 글자는 이미지의 한국어 글자로 고친다.
JSON 하나만 출력: {{"fix": {{"옮긴 단어": "이미지의 단어", ...}}}}"""

VERIFY_BLIND = """너는 설명서 전사 검수자다. 이 페이지 이미지를 마크다운으로 옮긴 결과에 아래 단어들이 들어 있다.
각 단어가 나온 문장을 이미지에서 직접 찾아, 이미지의 글자와 한 글자도 다르지 않은지 확인하라.

{items}

이미지와 다르게 옮긴 단어만 고쳐라. 이미지와 같으면 넣지 않는다. 뜻이 통해도 이미지의 글자와 다르면 고친다.
한자·일본어 글자는 이미지의 한국어 글자로 고친다.
JSON 하나만 출력: {{"fix": {{"옮긴 단어": "이미지의 단어", ...}}}}"""

_HANGUL_WORD = re.compile(r"[가-힣]{2,}")


def _suspects(md: str, ocr_text: str) -> list[tuple[str, str]]:
    """Qwen 결과의 단어 중 같은 쪽 OCR에 없는 것 (그림 설명 안의 단어는 모델이 쓴 문장이므로 뺀다)."""
    import difflib
    body = re.sub(r"\[(?:그림|아이콘)[^\]]*\]", " ", md)
    ocr_flat = re.sub(r"\s+", "", unicodedata.normalize("NFKC", ocr_text))
    ocr_words = sorted(set(re.findall(r"[가-힣]{2,}", ocr_text)))
    out, seen = [], set()
    for tok in re.findall(r"\S+", body):
        for w in _HANGUL_WORD.findall(tok) + _FOREIGN.findall(tok):
            if w in seen or w in ocr_flat:
                continue
            seen.add(w)
            near = difflib.get_close_matches(w, ocr_words, n=1, cutoff=0.4)
            out.append((w, near[0] if near else "OCR에 없음"))
    return out


def verify(args) -> None:
    import shutil

    import pymupdf
    out = Path(args.out)
    src, dst = out / args.folder, out / f"{args.folder}_{'blind' if args.blind else 'verified'}"
    dst.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(args.pdf) as pdf:
        pages = _pages(args.pages, len(pdf))
    log = []

    def one(p: int) -> dict:
        md = (src / f"p{p:03d}.md").read_text(encoding="utf-8")
        sus = _suspects(md, (out / "ocr" / f"p{p:03d}.txt").read_text(encoding="utf-8"))
        fixes: dict = {}
        t0 = time.perf_counter()
        if sus:
            # 문장 맥락을 같이 준다 (블라인드는 OCR 판독을 보여 주지 않는다 — OCR 오타를 따라가지 않게)
            ctx = {w: next((ln.strip()[:120] for ln in md.splitlines() if w in ln), "") for w, _ in sus}
            items = "\n".join(f"- {w}  ← 문장: {ctx[w]}" if args.blind else f"- {w} (OCR: {o})" for w, o in sus[:60])
            with tempfile.TemporaryDirectory() as tmp:
                png = _render(Path(args.pdf), p, args.dpi, Path(tmp) / "p.png")
                raw, _ = _ask_vlm((VERIFY_BLIND if args.blind else VERIFY_PROMPT).format(items=items), png, 2048)
            m = re.search(r"\{.*\}", raw, flags=re.S)
            try:
                fixes = {k: v for k, v in json.loads(m.group(0)).get("fix", {}).items()
                         if k and isinstance(v, str) and k != v and k in md} if m else {}
            except ValueError:
                fixes = {}
            for k, v in fixes.items():
                md = md.replace(k, v)
        (dst / f"p{p:03d}.md").write_text(md, encoding="utf-8")
        rec = {"page": p, "suspects": len(sus), "fixes": fixes, "seconds": round(time.perf_counter() - t0, 1)}
        print(f"p{p:03d} 의심 {len(sus):>3} 수정 {fixes}", flush=True)
        return rec

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        log = list(pool.map(one, pages))
    if (out / _outline_file(out, args.folder).name).exists():   # 줄 번호가 같으므로 제목 정리 결과를 그대로 쓴다
        shutil.copy(_outline_file(out, args.folder), _outline_file(out, dst.name))
    (dst / "verify.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"verify: pages={len(pages)} 의심단어={sum(r['suspects'] for r in log)} "
          f"검수요청쪽={sum(r['suspects'] > 0 for r in log)} 수정={sum(len(r['fixes']) for r in log)} "
          f"wall={time.perf_counter() - t0:.0f}s")


# ---------------------------------------------------------------- 비교 기준: 현재 OCR

def ocr(args) -> None:
    import pymupdf

    from ..services.extractors.ocr import extract_image_text
    out = Path(args.out)
    (out / "ocr").mkdir(parents=True, exist_ok=True)
    _truth(Path(args.pdf), out)
    with pymupdf.open(args.pdf) as pdf:
        pages = _pages(args.pages, len(pdf))
    dpi = config.get().get("pdf_ocr", {}).get("dpi", 180)
    total = 0.0
    for p in pages:
        with tempfile.TemporaryDirectory() as tmp:
            png = _render(Path(args.pdf), p, dpi, Path(tmp) / "p.png")
            t0 = time.perf_counter()
            text = extract_image_text(png)
            total += time.perf_counter() - t0
        (out / "ocr" / f"p{p:03d}.txt").write_text(text, encoding="utf-8")
    print(f"ocr pages={len(pages)} profile={config.get()['model_profile']} total={total:.0f}s avg={total / len(pages):.1f}s/page")


# ---------------------------------------------------------------- ② 채점

# 그림 설명 안의 글자도 청크에 들어가므로 표시만 걷어내고 내용은 채점에 넣는다
_MD_NOISE = re.compile(r"\[(?:그림|아이콘):?|\]|\\(?=[*_#|\\])|^#+\s*|\|[-: |]+\||\*\*|[|`>]|^\s*[-•*]\s+|^\s*\d+\.\s+",
                       re.M)


def _plain(text: str, markdown: bool) -> str:
    text = unicodedata.normalize("NFKC", text)
    if markdown:
        text = _MD_NOISE.sub(" ", text)
    return re.sub(r"\s+", "", text.replace("―", "").replace("‒", "").replace("—", ""))


def _grams(s: str, n: int = 3) -> Counter:
    return Counter(s[i:i + n] for i in range(max(len(s) - n + 1, 0)))


def _keys(text: str) -> set[str]:
    """숫자가 든 토큰(모델명·수치·단위). 틀리면 답변이 틀리는 것들."""
    text = unicodedata.normalize("NFKC", text).replace("\\*", "*")
    return {t.strip(".,:;()*") for t in re.findall(r"[A-Za-z0-9*.~±°%/+-]*\d[A-Za-z0-9*.~±°%/+-]*", text)
            if t.strip(".,:;()*")}


def _score(truth: str, got: str, markdown: bool) -> dict:
    t, g = _plain(truth, False), _plain(got, markdown)
    tg, gg = _grams(t), _grams(g)
    inter = sum((tg & gg).values())
    tk, gk = _keys(truth), _keys(got)
    return {"recall": inter / max(sum(tg.values()), 1), "precision": inter / max(sum(gg.values()), 1),
            "missing": sorted(tk - gk), "extra": sorted(gk - tk), "keys": len(tk)}


def score(args) -> None:
    out = Path(args.out)
    rows = []
    for tp in sorted((out / "truth").glob("p*.txt")):
        p = int(tp.stem[1:])
        truth = tp.read_text(encoding="utf-8")
        row = {"page": p, "truth_chars": len(_plain(truth, False))}
        for name, ext, md in (("vlm", "md", True), ("vlm_verified", "md", True), ("vlm_blind", "md", True), ("vlm_hint", "md", True),
                              ("vlm_text", "md", True), ("ocr", "txt", False)):
            f = out / name / f"{tp.stem}.{ext}"
            if f.exists():
                row[name] = _score(truth, f.read_text(encoding="utf-8"), md)
        meta = out / "vlm" / f"{tp.stem}.json"
        if meta.exists():
            row["vlm_meta"] = json.loads(meta.read_text(encoding="utf-8"))
        rows.append(row)
    (out / "score.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    def total(name: str) -> str:
        rs = [r for r in rows if name in r]
        if not rs:
            return f"{name}: 없음"
        w = sum(r["truth_chars"] for r in rs)
        rec = sum(r[name]["recall"] * r["truth_chars"] for r in rs) / w
        pre = sum(r[name]["precision"] * r["truth_chars"] for r in rs) / w
        keys = sum(r[name]["keys"] for r in rs)
        miss = sum(len(r[name]["missing"]) for r in rs)
        extra = sum(len(r[name]["extra"]) for r in rs)
        return (f"{name}: pages={len(rs)} 글자재현율={rec:.3f} 정밀도={pre:.3f} "
                f"숫자토큰 누락={miss}/{keys} 원문에없는숫자={extra}")
    for name in ("vlm", "vlm_verified", "vlm_blind", "vlm_hint", "vlm_text"):
        print(total(name))
    print(total("ocr"))
    print("\n쪽  글자수  vlm재현  ocr재현  vlm누락/추가  ocr누락/추가  vlm초  finish")
    for r in rows:
        v, o, m = r.get("vlm"), r.get("ocr"), r.get("vlm_meta", {})
        print(f"{r['page']:>3} {r['truth_chars']:>6}  {v['recall'] if v else 0:6.3f}  {o['recall'] if o else 0:6.3f}"
              f"  {len(v['missing']) if v else '-':>3}/{len(v['extra']) if v else '-':<3}"
              f"     {len(o['missing']) if o else '-':>3}/{len(o['extra']) if o else '-':<3}"
              f"   {m.get('seconds', '-'):>6}  {m.get('finish', '-')}")


# ---------------------------------------------------------------- ③ 문서 구조: 제목 단계 맞추기

OUTLINE_PROMPT = """아래는 한 제품 설명서를 쪽마다 따로 마크다운으로 옮기면서 나온 제목 목록이다.
쪽마다 따로 옮겼기 때문에 같은 위계의 제목이 쪽마다 다른 단계(#, ##, ###)로 적혔을 수 있다.
설명서 앞쪽의 목차를 참고해, 문서 전체에서 일관된 단계(1=장, 2=절, 3=항, 4=그 아래)를 정하라.
제목이 아닌 것(표 머리글, 모델명만 있는 줄, 경고/주의 같은 표시어)은 0으로 표시하라.

[목차]
{toc}

[제목 목록] 번호|쪽|현재단계|제목
{items}

JSON 하나만 출력: {{"levels": {{"번호": 단계, ...}}}}"""


def _outline_file(out: Path, folder: str) -> Path:
    return out / ("outline.json" if folder == "vlm" else f"outline_{folder}.json")


def _headings(out: Path, folder: str) -> list[dict]:
    items = []
    for f in sorted((out / folder).glob("p*.md")):
        for ln, line in enumerate(f.read_text(encoding="utf-8").splitlines()):
            m = re.match(r"^(#{1,6})\s+(.*)", line)
            if m:
                items.append({"id": len(items), "page": int(f.stem[1:]), "line": ln,
                              "level": len(m.group(1)), "text": m.group(2).strip()})
    return items


def structure(args) -> None:
    out = Path(args.out)
    items = _headings(out, args.folder)
    toc = "\n".join((out / args.folder / f"p{p:03d}.md").read_text(encoding="utf-8")
                    for p in args.toc_pages if (out / args.folder / f"p{p:03d}.md").exists())
    prompt = OUTLINE_PROMPT.format(toc=toc, items="\n".join(
        f"{h['id']}|{h['page']}|{h['level']}|{h['text']}" for h in items))
    a = config.get()["ai"]
    t0 = time.perf_counter()
    r = httpx.post(a["base_url"].rstrip("/") + "/chat/completions", timeout=600,
                   headers={"Authorization": f"Bearer {a['api_key']}"},
                   json={"model": a["chat_model"], "temperature": 0, "max_tokens": 4096, "reasoning_effort": "none",
                         "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    raw = r.json()["choices"][0]["message"].get("content") or ""
    levels = json.loads(re.search(r"\{.*\}", raw, flags=re.S).group(0))["levels"]
    for h in items:
        h["new"] = int(levels.get(str(h["id"]), h["level"]))
    _outline_file(out, args.folder).write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    changed = [h for h in items if h["new"] != h["level"]]
    print(f"headings={len(items)} changed={len(changed)} dropped={sum(h['new'] == 0 for h in items)} "
          f"{time.perf_counter() - t0:.1f}s")
    for h in items:
        print(f"  p{h['page']:<3} {h['level']}→{h['new']}  {'  ' * max(h['new'] - 1, 0)}{h['text']}")


# ---------------------------------------------------------------- ④ 청킹 + 검색 비교

TITLE = "BN81 게이밍 모니터 사용 설명서"


def _table_chunks(lines: list[str], size: int) -> list[str]:
    """긴 표는 행 단위로 나누고 조각마다 머리글 행을 다시 붙인다."""
    head, rows = lines[:2], lines[2:]
    out, cur = [], []
    for row in rows:
        if cur and len("\n".join(head + cur + [row])) > size:
            out.append("\n".join(head + cur))
            cur = []
        cur.append(row)
    if cur or not out:
        out.append("\n".join(head + cur))
    return out


def chunks_vlm(out: Path, folder: str = "vlm") -> list[dict]:
    from ..services.rag import chunk_text
    size = config.get()["rag"]["chunk_chars"]
    of = _outline_file(out, folder)
    outline = {(h["page"], h["line"]): h["new"] for h in json.loads(of.read_text("utf-8"))} if of.exists() else {}
    path: list[str] = []          # 현재 제목 경로
    sections: list[dict] = []     # {path, page, lines}
    cur = {"path": [], "page": 1, "lines": []}
    for f in sorted((out / folder).glob("p*.md")):
        page = int(f.stem[1:])
        for ln, line in enumerate(f.read_text(encoding="utf-8").splitlines()):
            m = re.match(r"^(#{1,6})\s+(.*)", line)
            level = outline.get((page, ln), len(m.group(1))) if m else None
            if m and level:
                sections.append(cur)
                path = path[:level - 1] + [""] * max(0, level - 1 - len(path)) + [m.group(2).strip()]
                cur = {"path": [p for p in path if p], "page": page, "lines": []}
            else:
                cur["lines"].append(line if not m else m.group(2))   # 제목 아님(0) → 본문
    sections.append(cur)
    result = []
    for s in sections:
        # 굵게(**)·표 안 줄바꿈(<br>) 같은 꾸밈은 검색에 쓸모없으므로 걷어낸다
        body = re.sub(r"\\(?=[*_#|\\])", "", "\n".join(s["lines"]))     # 마크다운 이스케이프(\*) 제거
        body = re.sub(r"\*\*|__", "", body).replace("<br>", " ").strip()
        if not body:
            continue
        prefix = f"{TITLE} (p.{s['page']})" + "".join(f" > {p}" for p in s["path"])
        # 표 블록과 글 블록을 나눠, 표는 머리글을 반복하며 자르고 글은 운영 청킹 그대로
        blocks, buf, is_table = [], [], False
        for line in body.splitlines():
            t = line.lstrip().startswith("|")
            if buf and t != is_table:
                blocks.append((is_table, buf))
                buf = []
            buf.append(line)
            is_table = t
        if buf:
            blocks.append((is_table, buf))
        for table, lines in blocks:
            text = "\n".join(lines).strip()
            if not text:
                continue
            pieces = _table_chunks(lines, size) if table and len(text) > size else \
                [text] if table else [c for _, c in chunk_text(text)]
            result += [{"text": f"{prefix}\n{p}", "page": s["page"]} for p in pieces if p.strip()]
    return result


def chunks_plain(out: Path, folder: str, ext: str) -> list[dict]:
    from ..services.rag import chunk_text
    result = []
    for f in sorted((out / folder).glob(f"p*.{ext}")):
        page = int(f.stem[1:])
        for head, c in chunk_text(f.read_text(encoding="utf-8")):
            result.append({"text": f"{TITLE} (p.{page})" + (f" > {head}" if head else "") + f"\n{c}", "page": page})
    return result


def _n(s: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def search(args) -> None:
    import math

    import yaml

    from ..services import ai
    from ..services.rag import lexical
    out = Path(args.out)
    questions = yaml.safe_load((Path(__file__).parent / "bn81_questions.yaml").read_text("utf-8"))
    sets = {"A 현재(글자PDF)": chunks_plain(out, "truth", "txt"),
            "B 현재(스캔→OCR)": chunks_plain(out, "ocr", "txt"),
            "C Qwen 마크다운": chunks_vlm(out),
            "D Qwen+OCR참고": chunks_vlm(out, "vlm_hint") if (out / "vlm_hint").exists() else [],
            "E Qwen+OCR사후검증": chunks_vlm(out, "vlm_verified") if (out / "vlm_verified").exists() else [],
            "E2 Qwen+블라인드검수": chunks_vlm(out, "vlm_blind") if (out / "vlm_blind").exists() else [],
            "F Qwen+PDF글자참고": chunks_vlm(out, "vlm_text") if (out / "vlm_text").exists() else []}
    (out / "chunks_vlm.json").write_text(json.dumps(sets["C Qwen 마크다운"], ensure_ascii=False, indent=1), "utf-8")
    w = config.get()["rag"].get("vector_weight", 0.5)
    qv = ai.embed([q["q"] for q in questions])
    report = {}
    for name, chunks in sets.items():
        if not chunks:
            continue
        cv = []
        for i in range(0, len(chunks), 64):
            cv += ai.embed([c["text"] for c in chunks[i:i + 64]])
        hits = {1: 0, 3: 0, 5: 0}
        misses = []
        for q, v in zip(questions, qv, strict=True):
            scored = sorted(((w * sum(a * b for a, b in zip(v, c, strict=True)) / (math.hypot(*v) * math.hypot(*c))
                              + (1 - w) * lexical(q["q"], ch["text"]), ch) for ch, c in zip(chunks, cv, strict=True)),
                            key=lambda x: x[0], reverse=True)
            rank = next((i + 1 for i, (_, ch) in enumerate(scored[:5]) if _n(q["answer"]) in _n(ch["text"])), None)
            for k in hits:
                hits[k] += bool(rank and rank <= k)
            if not rank or rank > 3:
                misses.append(f"{q['q']}  (정답 p.{q['page']}, 1위 p.{scored[0][1]['page']})")
        lens = [len(c["text"]) for c in chunks]
        report[name] = misses
        print(f"{name}: 청크 {len(chunks)}개 (평균 {sum(lens) // len(lens)}자) | "
              f"top1 {hits[1]}/{len(questions)}  top3 {hits[3]}/{len(questions)}  top5 {hits[5]}/{len(questions)}")
    for name, misses in report.items():
        print(f"\n[{name}] top3 밖:")
        for m in misses:
            print("  -", m)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("structure")
    s.add_argument("--out", required=True)
    s.add_argument("--folder", default="vlm")
    s.add_argument("--toc-pages", type=lambda v: [int(x) for x in v.split(",")], default=[2, 3])
    s = sub.add_parser("search")
    s.add_argument("--out", required=True)
    for name in ("transcribe", "ocr"):
        s = sub.add_parser(name)
        s.add_argument("pdf")
        s.add_argument("--out", required=True)
        s.add_argument("--pages")
        if name == "transcribe":
            s.add_argument("--dpi", type=int, default=150)
            s.add_argument("--workers", type=int, default=2)
            s.add_argument("--max-tokens", type=int, default=8192)
            s.add_argument("--hint", choices=["ocr", "text"],
                           help="ocr: OCR 결과를 참고로 (먼저 ocr 실행) / text: PDF 글자 데이터를 참고로")
    s = sub.add_parser("verify")
    s.add_argument("pdf")
    s.add_argument("--out", required=True)
    s.add_argument("--folder", default="vlm")
    s.add_argument("--pages")
    s.add_argument("--dpi", type=int, default=150)
    s.add_argument("--workers", type=int, default=4)
    s.add_argument("--blind", action="store_true", help="검수 때 OCR 판독을 보여 주지 않는다")
    s = sub.add_parser("score")
    s.add_argument("--out", required=True)
    args = ap.parse_args()
    {"transcribe": transcribe, "ocr": ocr, "score": score, "structure": structure, "verify": verify,
     "search": search}[args.cmd](args)


if __name__ == "__main__":
    main()
