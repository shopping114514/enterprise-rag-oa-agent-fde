"""SQLite schema for Enterprise RBAC RAG + OA Approval Agent."""

import sqlite3
from pathlib import Path
from app.config import settings


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    department TEXT NOT NULL,
    security_level INTEGER NOT NULL,  -- 1=L1公开, 2=L2内部, 3=L3机密
    role TEXT NOT NULL                -- EMPLOYEE | SPECIALIST | MANAGER
);

CREATE TABLE IF NOT EXISTS doc_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_code TEXT NOT NULL,
    doc_title TEXT NOT NULL,
    page_no INTEGER NOT NULL,
    department TEXT NOT NULL,         -- ALL 或具体部门名
    security_level INTEGER NOT NULL,  -- 1 | 2 | 3
    content TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS doc_chunks_fts USING fts5(
    doc_title,
    content,
    content='doc_chunks',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS doc_chunks_ai AFTER INSERT ON doc_chunks BEGIN
    INSERT INTO doc_chunks_fts(rowid, doc_title, content) VALUES (new.id, new.doc_title, new.content);
END;

CREATE TRIGGER IF NOT EXISTS doc_chunks_ad AFTER DELETE ON doc_chunks BEGIN
    INSERT INTO doc_chunks_fts(doc_chunks_fts, rowid, doc_title, content) VALUES ('delete', old.id, old.doc_title, old.content);
END;

CREATE TABLE IF NOT EXISTS oa_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    applicant_id TEXT NOT NULL,
    request_type TEXT NOT NULL,       -- EXPENSE | PROCUREMENT | CONTRACT | LEAVE
    title TEXT NOT NULL,
    amount REAL NOT NULL,
    detail TEXT NOT NULL,
    policy_check_json TEXT NOT NULL,
    status TEXT NOT NULL,             -- PENDING_APPROVAL | APPROVED | REJECTED
    ai_auto_approved INTEGER NOT NULL DEFAULT 0,
    approver_id TEXT,
    approver_comment TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or settings.resolved_db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | None = None) -> Path:
    target = db_path or settings.resolved_db_path
    conn = get_connection(target)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()
    return target
