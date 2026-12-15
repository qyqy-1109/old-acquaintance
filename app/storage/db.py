# -*- coding: utf-8 -*-
"""V2 SQLite 持久化底座：唯一建表真源（7 张核心表），零业务逻辑。

表清单：
1. chat_sessions  — 会话列表
2. messages       — 对话原文（不含内部 @@@ 标记）
3. summaries      — 滑窗之前的滚动摘要
4. memories       — 长期记忆（kind: fact | constraint，带向量 BLOB 与归档软删）
5. world_entries  — 轻量世界书（subject + aliases + content + vec，纯按需召回）
6. open_loops     — 未完话头（常驻 ≤5 条，默认 TTL 过期退租）
7. meta           — 元信息（schema_version、v1 迁移标记等）
"""

from __future__ import annotations

import os
import sqlite3
import threading
import time
from contextlib import contextmanager

import numpy as np

SCHEMA_VERSION = "2"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS chat_sessions (
    id         TEXT PRIMARY KEY,
    title      TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS messages (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    session  TEXT NOT NULL,
    seq      INTEGER NOT NULL,
    role     TEXT NOT NULL,
    content  TEXT NOT NULL,
    ts       REAL NOT NULL DEFAULT 0,
    UNIQUE(session, seq)
);
CREATE INDEX IF NOT EXISTS idx_messages_session_seq ON messages(session, seq);

CREATE TABLE IF NOT EXISTS summaries (
    session    TEXT PRIMARY KEY,
    text       TEXT NOT NULL DEFAULT '',
    cursor     INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS memories (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    text            TEXT NOT NULL,
    kind            TEXT NOT NULL DEFAULT 'fact',
    ts              REAL NOT NULL,
    session         TEXT NOT NULL DEFAULT '',
    hits            INTEGER NOT NULL DEFAULT 0,
    last_hit        REAL NOT NULL DEFAULT 0,
    explicit        INTEGER NOT NULL DEFAULT 0,
    event_date      TEXT,
    vec             BLOB,
    archived_at     REAL,
    archived_reason TEXT
);
CREATE INDEX IF NOT EXISTS idx_memories_active_kind ON memories(archived_at, kind);

CREATE TABLE IF NOT EXISTS world_entries (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    subject    TEXT NOT NULL,
    aliases    TEXT NOT NULL DEFAULT '[]',
    content    TEXT NOT NULL,
    vec        BLOB,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_world_subject ON world_entries(subject);

CREATE TABLE IF NOT EXISTS open_loops (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    topic      TEXT NOT NULL,
    summary    TEXT NOT NULL,
    due_date   TEXT,
    status     TEXT NOT NULL DEFAULT 'open',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    expires_at REAL
);
CREATE INDEX IF NOT EXISTS idx_open_loops_status ON open_loops(status, expires_at);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def pack_vec(vec: np.ndarray | list[float] | None) -> bytes | None:
    if vec is None:
        return None
    arr = np.asarray(vec, dtype=np.float32)
    if arr.size == 0:
        return None
    return arr.tobytes()


def unpack_vec(blob: bytes | None) -> np.ndarray | None:
    if not blob:
        return None
    arr = np.frombuffer(blob, dtype=np.float32)
    return arr.copy() if arr.size else None


class Database:
    """线程安全的单用户 SQLite V2 连接封装。"""

    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.lock = threading.RLock()
        self._tx_depth = 0
        self.conn = sqlite3.connect(
            self.path,
            check_same_thread=False,
            timeout=15.0,
            isolation_level=None,
        )
        self.conn.row_factory = sqlite3.Row
        try:
            with self.lock:
                self.conn.execute("PRAGMA journal_mode=WAL")
                self.conn.execute("PRAGMA synchronous=NORMAL")
                self.conn.execute("PRAGMA foreign_keys=ON")
                self.conn.executescript(SCHEMA_SQL)
                with self.tx() as con:
                    con.execute(
                        "INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', ?)",
                        (SCHEMA_VERSION,),
                    )
        except Exception:
            self.conn.close()
            raise

    @contextmanager
    def tx(self):
        """加锁并执行一个原子事务；外层使用 BEGIN IMMEDIATE，嵌套使用 SAVEPOINT。"""
        with self.lock:
            depth = self._tx_depth
            if depth == 0:
                self.conn.execute("BEGIN IMMEDIATE")
            else:
                self.conn.execute(f"SAVEPOINT sp_{depth}")
            self._tx_depth = depth + 1
            try:
                yield self.conn
            except Exception:
                try:
                    if depth == 0:
                        self.conn.execute("ROLLBACK")
                    else:
                        sp = f"sp_{depth}"
                        self.conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
                        self.conn.execute(f"RELEASE SAVEPOINT {sp}")
                finally:
                    self._tx_depth = depth
                raise
            else:
                try:
                    if depth == 0:
                        self.conn.execute("COMMIT")
                    else:
                        self.conn.execute(f"RELEASE SAVEPOINT sp_{depth}")
                except Exception:
                    if depth == 0:
                        try:
                            self.conn.execute("ROLLBACK")
                        except Exception:
                            pass
                    raise
                finally:
                    self._tx_depth = depth

    def get_meta(self, key: str, default: str = "") -> str:
        with self.lock:
            row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self.tx() as con:
            con.execute(
                "INSERT INTO meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )

    def backup_to(self, dest_path: str) -> None:
        with self.lock:
            dest = sqlite3.connect(dest_path)
            try:
                self.conn.backup(dest)
            finally:
                dest.close()

    def close(self) -> None:
        with self.lock:
            try:
                self.conn.close()
            except Exception:
                pass


def now_ts() -> float:
    return time.time()
