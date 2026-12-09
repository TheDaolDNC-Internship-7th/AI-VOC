"""RAG 검색 평가 — 질문 세트로 검색 품질을 재고 min_score 후보를 고른다.

실행 (DB·Ollama 가 떠 있어야 함):
    cd backend
    uv run python -m evals.run_rag                 # 기본: config.yaml 설정 그대로
    uv run python -m evals.run_rag --window 0      # 앞뒤 청크 붙이기를 끄고 비교
    uv run python -m evals.run_rag --keep          # 평가용 DB 를 지우지 않고 남김

동작
  1. 같은 PostgreSQL 서버에 평가 전용 DB(voc_eval)를 새로 만든다 — 개발용 DB(voc)는 건드리지 않는다.
  2. 데모 시드 + rag_questions.yaml 의 평가 전용 업체·매뉴얼을 지금 설정(청킹·임베딩)으로 색인한다.
     업로드 파일은 임시 폴더에 쓴다.
  3. 질문마다 점수를 매기고, 정답 문구가 근거(context)에 들어왔는지 본다.
  4. 기준 점수(min_score)를 0.10~0.80 으로 바꿔 가며 정답률을 계산해 후보를 보여 준다.
  5. 평가용 DB 와 임시 폴더를 지운다.
"""
from __future__ import annotations

import argparse
import os
import shutil
import tempfile
import time
from pathlib import Path

import psycopg
import yaml
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from app import config

HERE = Path(__file__).resolve().parent


def _norm(s: str) -> str:
    return " ".join(s.split())


def _create_db(base_url: str, name: str) -> str:
    with psycopg.connect(base_url, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}"')
        c.execute(f'CREATE DATABASE "{name}"')
    url = make_conninfo(base_url, dbname=name)
    with psycopg.connect(url, autocommit=True) as c:
        for ext in ("vector", "pg_trgm"):
            try:
                c.execute(f"CREATE EXTENSION IF NOT EXISTS {ext}")
            except psycopg.Error:
                pass
    return url


def _drop_db(base_url: str, name: str) -> None:
    with psycopg.connect(base_url, autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _load_eval_companies(spec: list[dict]) -> None:
    from app import db
    from app.services import rag
    for comp in spec:
        cid = db.insert("companies", {"name": comp["name"], "category": comp.get("category"), "status": "active",
                                      "tools": '["search_manual"]', "created_at": db.now()})
        for d in comp.get("docs", []):
            src = HERE / d["file"]
            rel = f"kb/{cid}/{src.name}"
            dst = config.upload_dir() / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            did = db.insert("knowledge_docs", {"company_id": cid, "title": d["title"], "kind": "text",
                                               "filename": src.name, "stored_path": rel, "created_at": db.now()})
            rag.ingest(did)


def evaluate(questions: list[dict], window: int) -> list[dict]:
    from app import db
    from app.services import rag
    rc = config.get()["rag"]
    ids = {r["name"]: r["id"] for r in db.all("SELECT id, name FROM companies")}
    rows = []
    for item in questions:
        scored = rag.score_chunks(ids[item["company"]], item["q"])
        top = scored[: rc["top_k"]]
        expect = item.get("expect")
        row = {"company": item["company"], "q": item["q"], "expect": expect,
               "top": scored[0]["score"] if scored else 0.0, "hits": top}
        if expect:
            need = [_norm(e) for e in expect]
            # 청크 하나에 정답이 다 있는 첫 순위 (앞뒤 붙이기 없이)
            row["rank"] = next((i + 1 for i, h in enumerate(scored) if all(n in _norm(h["text"]) for n in need)), None)
            # 상위 top_k 를 앞뒤로 넓힌 근거 중 정답이 들어 있는 것 — 그 근거의 최고 점수
            ctx = rag.expand(top, window)
            ok = [g["score"] for g in ctx if all(n in _norm(g["context"]) for n in need)]
            row["found_score"] = max(ok) if ok else None
        rows.append(row)
    return rows


def sweep(rows: list[dict]) -> list[tuple[float, int, int, int, int]]:
    """기준 점수 t 마다 (t, 답 있는 질문 정답 수, 전체, 답 없는 질문 정답 수, 전체)."""
    pos = [r for r in rows if r["expect"]]
    neg = [r for r in rows if not r["expect"]]
    out = []
    for i in range(10, 81):
        t = i / 100
        tp = sum(1 for r in pos if r["found_score"] is not None and r["found_score"] >= t)
        tn = sum(1 for r in neg if r["top"] < t)
        out.append((t, tp, len(pos), tn, len(neg)))
    return out


def report(rows: list[dict], window: int, seconds: float) -> None:
    rc, emb = config.get()["rag"], config.get()["embedding"]
    print(f"\n# RAG 평가 — 임베딩 {emb['mode']}:{emb['model'] if emb['mode'] != 'hash' else 'hash'} · "
          f"청크 {rc['chunk_chars']}자/겹침 {rc['chunk_overlap']} · top_k {rc['top_k']} · 앞뒤 {window}개 · "
          f"현재 min_score {rc['min_score']} · {seconds:.0f}초\n")
    print("| 결과 | 최고점 | 정답 청크 순위 | 업체 | 질문 |")
    print("|---|---|---|---|---|")
    ms = rc["min_score"]
    for r in rows:
        if r["expect"]:
            good = r["found_score"] is not None and r["found_score"] >= ms
            rank = r["rank"] if r["rank"] else "없음"
        else:
            good, rank = r["top"] < ms, "(답 없어야 함)"
        print(f"| {'✅' if good else '❌'} | {r['top']:.3f} | {rank} | {r['company']} | {r['q']} |")

    pos = [r for r in rows if r["expect"]]
    found = sum(1 for r in pos if r["found_score"] is not None)
    rank1 = sum(1 for r in pos if r["rank"] == 1)
    in_topk = sum(1 for r in pos if r["rank"] and r["rank"] <= rc["top_k"])
    print(f"\n- 답 있는 질문 {len(pos)}개: 정답이 든 청크가 1등 {rank1}개, 상위 {rc['top_k']} 안 {in_topk}개, "
          f"앞뒤 {window}개를 붙인 근거에 정답 포함 {found}개 (기준 점수 적용 전)")

    table = sweep(rows)
    best = max(tp + tn for _, tp, _, tn, _ in table)
    best_ts = [t for t, tp, _, tn, _ in table if tp + tn == best]
    pick = best_ts[len(best_ts) // 2]
    print(f"\n## 기준 점수(min_score)별 정답 수 — 최고 {best}/{len(rows)}: t = {best_ts[0]:.2f} ~ {best_ts[-1]:.2f}, "
          f"가운데 값 {pick:.2f} 추천\n")
    print("| min_score | 답 있는 질문 통과 | 답 없는 질문 거름 | 합계 |")
    print("|---|---|---|---|")
    for t, tp, np_, tn, nn in table:
        if round(t * 100) % 5 == 0 or t in (ms, pick):
            mark = " ← 현재" if t == ms else (" ← 추천" if t == pick else "")
            print(f"| {t:.2f}{mark} | {tp}/{np_} | {tn}/{nn} | {tp + tn}/{np_ + nn} |")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--questions", default=str(HERE / "rag_questions.yaml"))
    ap.add_argument("--window", type=int, default=None, help="앞뒤 청크 수 (기본: config rag.neighbor_window)")
    ap.add_argument("--db-name", default="voc_eval")
    ap.add_argument("--keep", action="store_true", help="평가용 DB 를 지우지 않는다")
    args = ap.parse_args()

    spec = yaml.safe_load(Path(args.questions).read_text(encoding="utf-8"))
    window = config.get()["rag"].get("neighbor_window", 0) if args.window is None else args.window
    base_url = config.database_url()
    if args.db_name == conninfo_to_dict(base_url).get("dbname"):
        raise SystemExit("평가용 DB 이름이 개발용 DB 와 같습니다. --db-name 을 바꾸세요.")

    t0 = time.perf_counter()
    eval_url = _create_db(base_url, args.db_name)
    os.environ["DATABASE_URL"] = eval_url
    tmp = Path(tempfile.mkdtemp(prefix="voc_eval_"))
    config.get()["storage"]["upload_dir"] = str(tmp)

    from app import db, seed
    try:
        db.init()
        seed.ensure()
        _load_eval_companies(spec.get("eval_companies", []))
        rows = evaluate(spec["questions"], window)
        report(rows, window, time.perf_counter() - t0)
    finally:
        db.close()
        shutil.rmtree(tmp, ignore_errors=True)
        if not args.keep:
            _drop_db(base_url, args.db_name)


if __name__ == "__main__":
    main()
