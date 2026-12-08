"""SQLite 접근 계층 (프로토타입). 테이블 정의는 SCHEMA 참고 — docs/PROTOTYPE.md 의 ERD 와 같다.

본 개발에서 PostgreSQL + pgvector 로 바꿀 때는 knowledge_chunks.embedding(JSON 텍스트)을 vector 컬럼으로,
services/rag.py 의 search() 를 SQL 유사도 검색으로 교체하면 된다.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from typing import Any

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  category TEXT,
  description TEXT,
  address TEXT,
  phone TEXT,
  email TEXT,
  open_time TEXT DEFAULT '09:00',
  close_time TEXT DEFAULT '18:00',
  closed_days TEXT DEFAULT '[6]',          -- JSON: 휴무 요일 (0=월 … 6=일)
  greeting TEXT,                           -- 디폴트(인사) 메시지
  fallback_message TEXT,                   -- 답을 못 찾을 때 메시지
  persona TEXT,                            -- 상담 말투·지침 (시스템 프롬프트에 들어감)
  tools TEXT DEFAULT '["search_manual"]',  -- JSON: 사용 도구
  status TEXT DEFAULT 'active',            -- pending | active | suspended
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  role TEXT NOT NULL,                      -- admin | company | customer
  name TEXT NOT NULL,
  email TEXT,
  phone TEXT,
  company_id INTEGER REFERENCES companies(id),
  status TEXT DEFAULT 'active',            -- active | suspended
  created_at TEXT,
  last_login_at TEXT
);
CREATE TABLE IF NOT EXISTS knowledge_docs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL REFERENCES companies(id),
  title TEXT NOT NULL,
  kind TEXT NOT NULL,                      -- text | pdf | image
  filename TEXT,
  stored_path TEXT,
  image_caption TEXT,                      -- 이미지 매뉴얼의 설명 메타데이터 (업체 입력 또는 비전 모델 생성)
  tags TEXT,
  status TEXT DEFAULT 'ready',             -- ready | error
  chunk_count INTEGER DEFAULT 0,
  error TEXT,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS knowledge_chunks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  doc_id INTEGER NOT NULL REFERENCES knowledge_docs(id) ON DELETE CASCADE,
  company_id INTEGER NOT NULL,
  seq INTEGER,
  text TEXT NOT NULL,
  meta TEXT,                               -- JSON: {type, page, image, caption}
  embedding TEXT                           -- JSON float 배열 (pgvector 로 교체 예정)
);
CREATE TABLE IF NOT EXISTS conversations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL REFERENCES companies(id),
  customer_id INTEGER NOT NULL REFERENCES users(id),
  title TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  role TEXT NOT NULL,                      -- user | assistant
  content TEXT,
  image_path TEXT,
  trace TEXT,                              -- JSON: 에이전트가 호출한 도구 목록
  sources TEXT,                            -- JSON: RAG 근거
  latency_ms INTEGER,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS bookings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL REFERENCES companies(id),
  customer_id INTEGER NOT NULL REFERENCES users(id),
  conversation_id INTEGER,
  slot_at TEXT NOT NULL,                   -- 'YYYY-MM-DD HH:MM'
  note TEXT,
  status TEXT DEFAULT 'booked',            -- booked | done | canceled
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS model_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  model TEXT NOT NULL,
  kind TEXT NOT NULL,                      -- chat | vision | embedding
  company_id INTEGER,
  tool TEXT,
  tokens_in INTEGER DEFAULT 0,
  tokens_out INTEGER DEFAULT 0,
  latency_ms INTEGER DEFAULT 0,
  ok INTEGER DEFAULT 1,
  error TEXT
);
CREATE TABLE IF NOT EXISTS audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  level TEXT DEFAULT 'INFO',               -- INFO | WARN | ERROR
  actor_id INTEGER,
  actor_role TEXT,
  actor_name TEXT,
  action TEXT NOT NULL,                    -- 예: login, knowledge.upload, chat.message, company.status
  target TEXT,
  result TEXT DEFAULT 'ok',                -- ok | fail
  detail TEXT,
  latency_ms INTEGER
);
CREATE INDEX IF NOT EXISTS ix_chunks_company ON knowledge_chunks(company_id);
CREATE INDEX IF NOT EXISTS ix_usage_ts ON model_usage(ts);
CREATE INDEX IF NOT EXISTS ix_audit_ts ON audit_logs(ts);
CREATE INDEX IF NOT EXISTS ix_msg_conv ON messages(conversation_id);
"""

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        path = config.resolve(config.get()["storage"]["db_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA foreign_keys = ON")
        _conn.execute("PRAGMA journal_mode = WAL")
        _conn.executescript(SCHEMA)
    return _conn


def all(sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
    with _lock:
        return [dict(r) for r in conn().execute(sql, params).fetchall()]


def one(sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
    with _lock:
        r = conn().execute(sql, params).fetchone()
        return dict(r) if r else None


def run(sql: str, params: tuple | list = ()) -> int:
    """INSERT/UPDATE/DELETE. INSERT 면 새 id 를 돌려준다."""
    with _lock:
        cur = conn().execute(sql, params)
        return cur.lastrowid or cur.rowcount


def insert(table: str, data: dict[str, Any]) -> int:
    cols = ", ".join(data)
    qs = ", ".join("?" for _ in data)
    return run(f"INSERT INTO {table} ({cols}) VALUES ({qs})", list(data.values()))


def update(table: str, row_id: int, data: dict[str, Any]) -> None:
    if not data:
        return
    sets = ", ".join(f"{k} = ?" for k in data)
    run(f"UPDATE {table} SET {sets} WHERE id = ?", [*data.values(), row_id])


def jload(s: str | None, default: Any = None) -> Any:
    if not s:
        return default
    try:
        return json.loads(s)
    except ValueError:
        return default


def jdump(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)
