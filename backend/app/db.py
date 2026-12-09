"""PostgreSQL 접근 계층.

- 테이블 정의는 schema.sql 한 곳에만 있다. init() 이 백엔드 시작 때 실행한다.
- 연결 풀(psycopg_pool)을 쓴다. 함수 호출마다 연결을 빌려 쓰고 돌려준다.
  정상 종료면 commit, 예외면 rollback 되므로 SQL 오류가 다음 요청에 영향을 주지 않는다.
- 프로토타입 SQL 의 ? 자리표시자는 %s 로 바꿔 실행한다.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

from . import config

log = logging.getLogger("voc.db")

SCHEMA_FILE = Path(__file__).with_name("schema.sql")

_pool: ConnectionPool | None = None


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _sql(sql: str) -> str:
    return sql.replace("?", "%s")


def init() -> None:
    """연결 풀을 열고 schema.sql 을 적용한다. 백엔드 시작 때 한 번 호출."""
    global _pool
    if _pool is not None:
        return
    pool = ConnectionPool(config.database_url(), kwargs={"row_factory": dict_row},
                          min_size=1, max_size=10, open=False, name="voc")
    try:
        pool.open(wait=True, timeout=10)
    except PoolTimeout as e:
        pool.close()
        raise RuntimeError("PostgreSQL에 연결할 수 없습니다. `docker compose up -d`로 DB를 띄웠는지, "
                           ".env 의 POSTGRES_PORT 가 맞는지 확인하세요.") from e
    with pool.connection() as c:
        c.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
        meta_type = c.execute("""SELECT data_type FROM information_schema.columns
                                WHERE table_schema = current_schema()
                                  AND table_name = 'knowledge_chunks' AND column_name = 'meta'""").fetchone()
        if meta_type and meta_type["data_type"] == "text":
            c.execute("""ALTER TABLE knowledge_chunks ALTER COLUMN meta TYPE JSONB
                         USING CASE WHEN meta IS NULL OR meta = '' THEN '{}'::jsonb ELSE meta::jsonb END""")
    _pool = pool
    log.info("DB 연결 풀 준비 (스키마 적용: %s)", SCHEMA_FILE.name)


def close() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def _get_pool() -> ConnectionPool:
    if _pool is None:
        init()
    assert _pool is not None
    return _pool


def all(sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
    with _get_pool().connection() as c:
        return c.execute(_sql(sql), params).fetchall()


def one(sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    with _get_pool().connection() as c:
        return c.execute(_sql(sql), params).fetchone()


def run(sql: str, params: tuple | list = ()) -> int:
    """INSERT/UPDATE/DELETE. RETURNING id 가 있으면 그 id, 아니면 바뀐 행 수."""
    with _get_pool().connection() as c:
        cur = c.execute(_sql(sql), params)
        result = cur.fetchone() if cur.description else None
        return result["id"] if result and "id" in result else cur.rowcount


def insert(table: str, data: dict[str, Any]) -> int:
    cols = ", ".join(data)
    qs = ", ".join("%s" for _ in data)
    with _get_pool().connection() as c:
        row = c.execute(f"INSERT INTO {table} ({cols}) VALUES ({qs}) RETURNING id", list(data.values())).fetchone()
        return row["id"]


def replace_chunks(doc_id: int, rows: list[tuple[int, int, str, str, str, str]]) -> None:
    """문서 청크와 임베딩을 한 트랜잭션으로 교체한다. 실패하면 이전 청크를 보존한다."""
    with _get_pool().connection() as c:
        c.execute("DELETE FROM knowledge_chunks WHERE doc_id = %s", (doc_id,))
        if rows:
            with c.cursor() as cur:
                cur.executemany(
                    """INSERT INTO knowledge_chunks
                       (doc_id, company_id, seq, text, meta, chunk_type, embedding_vector)
                       VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s::vector)""",
                    [(doc_id, *row) for row in rows],
                )


def update_chunk_embedding(chunk_id: int, text: str, meta: str, vector: str) -> None:
    with _get_pool().connection() as c:
        c.execute("""UPDATE knowledge_chunks SET text = %s, meta = %s::jsonb, embedding_vector = %s::vector
                     WHERE id = %s""", (text, meta, vector, chunk_id))


def update(table: str, row_id: int, data: dict[str, Any]) -> None:
    if not data:
        return
    sets = ", ".join(f"{k} = ?" for k in data)
    run(f"UPDATE {table} SET {sets} WHERE id = ?", [*data.values(), row_id])


def jload(s: str | None, default: Any = None) -> Any:
    if not s:
        return default
    if isinstance(s, (dict, list, int, float, bool)):
        return s
    try:
        return json.loads(s)
    except (ValueError, TypeError):
        return default


def jdump(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)
