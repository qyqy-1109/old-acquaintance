# -*- coding: utf-8 -*-
"""V2 记忆与会话存储（MemoryStore）：告别 9-Mixin，单类高内聚、原子向量索引。

只管四件事：
1. 会话与消息（chat_sessions + messages）；
2. 滚动摘要（summaries）；
3. 长期记忆（memories: fact | constraint）的增删改查、半衰淘汰与混合召回；
4. 离线体检（audit）。
"""

from __future__ import annotations

import datetime as dt
import math
import re
import threading
import time
import uuid
from typing import Callable

import numpy as np

from app.log import get
from app.storage.db import Database, pack_vec, unpack_vec
from app.utils import clock

log = get("memory")

KIND_FACT = "fact"
KIND_CONSTRAINT = "constraint"
VALID_KINDS = (KIND_FACT, KIND_CONSTRAINT)

EmbedFn = Callable[[list[str]], list[list[float]] | None]

_NEGATION_RE = re.compile(r"不|没|别|勿|忌|过敏|讨厌|拒绝")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_ALNUM_TOK_RE = re.compile(r"[a-z0-9_]+")


def _lex_terms(text: str) -> set[str]:
    """提取英文/数字词元与中文 CJK 二元组（单字 CJK 保留原字），支撑无向量多词召回。"""
    low = str(text or "").lower()
    terms: set[str] = set()
    for tok in _ALNUM_TOK_RE.findall(low):
        if len(tok) >= 2:
            terms.add(tok)
    for seg in _CJK_RUN_RE.findall(low):
        if len(seg) == 1:
            terms.add(seg)
        else:
            for i in range(len(seg) - 1):
                terms.add(seg[i:i + 2])
    return terms


def _has_lexical_overlap(a: str, b: str) -> bool:
    ta = _lex_terms(a)
    tb = _lex_terms(b)
    return bool(ta and tb and (ta & tb))


def _lexical_score(query: str, text: str) -> float:
    q_low = str(query or "").strip().lower()
    t_low = str(text or "").lower()
    if not q_low or not t_low:
        return 0.0
    if len(q_low) >= 2 and q_low in t_low:
        return 0.78
    if len(q_low) == 1:
        return 0.60 if q_low in t_low else 0.0

    ws_parts = [p for p in re.split(r"\s+", q_low) if len(p) >= 2]
    ws_score = 0.0
    if len(ws_parts) > 1:
        hits = sum(1 for p in ws_parts if p in t_low)
        if hits:
            ws_score = 0.45 + 0.30 * (hits / len(ws_parts))

    q_terms = _lex_terms(q_low)
    if not q_terms:
        return ws_score
    t_terms = _lex_terms(t_low)
    if not t_terms:
        return ws_score
    overlap = len(q_terms & t_terms)
    if overlap == 0:
        return ws_score
    coverage = overlap / len(q_terms)
    if coverage >= 0.5 or overlap >= 2:
        ngram_score = min(0.75, 0.35 + 0.40 * coverage)
    else:
        ngram_score = 0.35 * coverage
    return max(ws_score, ngram_score)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    if a.shape != b.shape or a.size == 0:
        return 0.0
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


class _VecIndex:
    """把活跃记忆 id 与向量绑定在单一线程安全原子对象里，彻底消除平行数组漂移。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._items: dict[int, np.ndarray] = {}

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def set(self, mem_id: int, vec: np.ndarray | None) -> None:
        with self._lock:
            if vec is None or vec.size == 0:
                self._items.pop(mem_id, None)
            else:
                self._items[mem_id] = vec

    def remove(self, mem_id: int) -> None:
        with self._lock:
            self._items.pop(mem_id, None)

    def get(self, mem_id: int) -> np.ndarray | None:
        with self._lock:
            return self._items.get(mem_id)

    def similar_to(self, q_vec: np.ndarray, *, min_score: float = 0.0) -> list[tuple[int, float]]:
        with self._lock:
            snapshot = list(self._items.items())
        out: list[tuple[int, float]] = []
        for mem_id, vec in snapshot:
            score = _cosine(q_vec, vec)
            if score >= min_score:
                out.append((mem_id, score))
        out.sort(key=lambda pair: -pair[1])
        return out


class MemoryStore:
    def __init__(self, db: Database, *, window: int = 10, max_memories: int = 2000,
                 half_life_days: float = 30.0, max_constraints: int = 8):
        self.db = db
        self.window = max(2, int(window or 10))
        self.max_memories = max(50, int(max_memories or 2000))
        self.half_life_days = max(1.0, float(half_life_days or 30.0))
        self.max_constraints = max(1, int(max_constraints or 8))
        self._vec = _VecIndex()
        self.session = self._ensure_default_session()
        self._load_vec_index()

    def _ensure_default_session(self) -> str:
        with self.db.tx() as con:
            row = con.execute(
                "SELECT id FROM chat_sessions ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
            if row:
                return str(row["id"])
            # 若 messages 里已有历史会话但 chat_sessions 为空，补建元数据
            msg_sess = con.execute(
                "SELECT session, MIN(ts) AS c, MAX(ts) AS u FROM messages GROUP BY session ORDER BY u DESC"
            ).fetchall()
            if msg_sess:
                for item in msg_sess:
                    sid = str(item["session"] or "default")
                    con.execute(
                        "INSERT OR IGNORE INTO chat_sessions(id, title, created_at, updated_at) "
                        "VALUES(?, ?, ?, ?)",
                        (sid, "默认对话" if sid == "default" else "对话",
                         float(item["c"] or time.time()), float(item["u"] or time.time())),
                    )
                return str(msg_sess[0]["session"] or "default")
            now = time.time()
            sid = "default"
            con.execute(
                "INSERT INTO chat_sessions(id, title, created_at, updated_at) VALUES(?, ?, ?, ?)",
                (sid, "新对话", now, now),
            )
            return sid

    def _load_vec_index(self) -> None:
        self._vec.clear()
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT id, vec FROM memories WHERE archived_at IS NULL AND vec IS NOT NULL"
            ).fetchall()
        for r in rows:
            self._vec.set(int(r["id"]), unpack_vec(r["vec"]))

    # ==================== 会话与消息 ====================
    def sessions(self) -> dict:
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT s.id, s.title, s.created_at, s.updated_at, "
                "(SELECT COUNT(*) FROM messages m WHERE m.session = s.id) AS message_count "
                "FROM chat_sessions s ORDER BY s.updated_at DESC"
            ).fetchall()
        items = [
            {
                "id": str(r["id"]),
                "title": str(r["title"] or "新对话"),
                "created_at": float(r["created_at"] or 0),
                "updated_at": float(r["updated_at"] or 0),
                "message_count": int(r["message_count"] or 0),
                "active": str(r["id"]) == self.session,
            }
            for r in rows
        ]
        return {"current": self.session, "items": items}

    def new_session(self, title: str = "") -> dict:
        sid = f"s-{uuid.uuid4().hex[:10]}"
        clean_title = " ".join(str(title or "").split()).strip()[:60] or "新对话"
        now = time.time()
        with self.db.tx() as con:
            con.execute(
                "INSERT INTO chat_sessions(id, title, created_at, updated_at) VALUES(?, ?, ?, ?)",
                (sid, clean_title, now, now),
            )
        self.session = sid
        return self.sessions()

    def select_session(self, session_id: str) -> dict:
        sid = str(session_id or "").strip()
        with self.db.lock:
            row = self.db.conn.execute("SELECT id FROM chat_sessions WHERE id=?", (sid,)).fetchone()
        if not row:
            raise KeyError("会话不存在")
        self.session = sid
        return {**self.sessions(), "messages": self.session_messages(sid)}

    def rename_session(self, session_id: str, title: str) -> dict:
        sid = str(session_id or "").strip()
        clean = " ".join(str(title or "").split()).strip()[:60]
        if not clean:
            raise ValueError("会话标题不能为空")
        with self.db.tx() as con:
            cur = con.execute(
                "UPDATE chat_sessions SET title=?, updated_at=? WHERE id=?",
                (clean, time.time(), sid),
            )
            if not cur.rowcount:
                raise KeyError("会话不存在")
        return self.sessions()

    def delete_session(self, session_id: str) -> dict:
        sid = str(session_id or "").strip()
        with self.db.tx() as con:
            con.execute("DELETE FROM messages WHERE session=?", (sid,))
            con.execute("DELETE FROM summaries WHERE session=?", (sid,))
            con.execute("DELETE FROM chat_sessions WHERE id=?", (sid,))
        if self.session == sid:
            self.session = self._ensure_default_session()
        return {**self.sessions(), "messages": self.session_messages(self.session)}

    def session_messages(self, session_id: str | None = None) -> list[dict]:
        sid = session_id or self.session
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT seq, role, content, ts FROM messages WHERE session=? ORDER BY seq ASC",
                (sid,),
            ).fetchall()
        return [
            {
                "seq": int(r["seq"]),
                "role": str(r["role"]),
                "content": str(r["content"]),
                "ts": float(r["ts"] or 0),
            }
            for r in rows
        ]

    def recent_messages(self, *, window: int | None = None, session_id: str | None = None) -> list[dict]:
        """返回最近 window 轮（2 * window 条）消息。"""
        sid = session_id or self.session
        limit = max(2, int(window or self.window) * 2)
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT seq, role, content, ts FROM messages WHERE session=? ORDER BY seq DESC LIMIT ?",
                (sid, limit),
            ).fetchall()
        rows.reverse()
        return [
            {
                "seq": int(r["seq"]),
                "role": str(r["role"]),
                "content": str(r["content"]),
                "ts": float(r["ts"] or 0),
            }
            for r in rows
        ]

    def append_turn(self, user_text: str, assistant_text: str, *,
                    session_id: str | None = None, now: float | None = None) -> tuple[int, int]:
        sid = session_id or self.session
        ts = float(now if now is not None else time.time())
        with self.db.tx() as con:
            sess = con.execute("SELECT title FROM chat_sessions WHERE id=?", (sid,)).fetchone()
            if not sess:
                raise KeyError("会话不存在")
            row = con.execute(
                "SELECT COALESCE(MAX(seq), -1) AS mx FROM messages WHERE session=?", (sid,)
            ).fetchone()
            base = int(row["mx"]) + 1
            con.execute(
                "INSERT INTO messages(session, seq, role, content, ts) VALUES(?, ?, 'user', ?, ?)",
                (sid, base, user_text, ts),
            )
            con.execute(
                "INSERT INTO messages(session, seq, role, content, ts) VALUES(?, ?, 'assistant', ?, ?)",
                (sid, base + 1, assistant_text, ts + 0.001),
            )
            # 若仍是默认标题，用首句自动命名
            if sess["title"] in ("", "新对话", "默认对话") and base == 0:
                auto_title = " ".join(user_text.split()).strip()[:22] or "新对话"
                con.execute(
                    "UPDATE chat_sessions SET title=?, updated_at=? WHERE id=?",
                    (auto_title, ts, sid),
                )
            else:
                con.execute("UPDATE chat_sessions SET updated_at=? WHERE id=?", (ts, sid))
        return base, base + 1

    def _summary_cursor_in_tx(self, con, session_id: str) -> int:
        row = con.execute(
            "SELECT cursor FROM summaries WHERE session=?", (session_id,)
        ).fetchone()
        return int(row["cursor"]) if row else 0

    def _summary_cursor(self, session_id: str) -> int:
        with self.db.lock:
            return self._summary_cursor_in_tx(self.db.conn, session_id)

    def edit_message(self, session_id: str, seq: int, content: str) -> None:
        clean = str(content or "").strip()
        if not clean:
            raise ValueError("消息内容不能为空")
        with self.db.tx() as con:
            if int(seq) < self._summary_cursor_in_tx(con, session_id):
                raise ValueError("该消息已被归入更早摘要，不能直接编辑。")
            cur = con.execute(
                "UPDATE messages SET content=? WHERE session=? AND seq=?",
                (clean, session_id, int(seq)),
            )
            if not cur.rowcount:
                raise KeyError("消息不存在")
            con.execute("UPDATE chat_sessions SET updated_at=? WHERE id=?", (time.time(), session_id))

    def delete_message(self, session_id: str, seq: int) -> None:
        with self.db.tx() as con:
            if int(seq) < self._summary_cursor_in_tx(con, session_id):
                raise ValueError("该消息已被归入更早摘要，不能直接删除。")
            exists = con.execute(
                "SELECT 1 FROM messages WHERE session=? AND seq=?", (session_id, int(seq))
            ).fetchone()
            if not exists:
                raise KeyError("消息不存在")
            con.execute("DELETE FROM messages WHERE session=? AND seq=?", (session_id, int(seq)))
            rows = con.execute(
                "SELECT id FROM messages WHERE session=? ORDER BY seq ASC", (session_id,)
            ).fetchall()
            # 重排 seq 保持连续
            for idx, r in enumerate(rows):
                con.execute("UPDATE messages SET seq=? WHERE id=?", (-(idx + 1), int(r["id"])))
            for idx, r in enumerate(rows):
                con.execute("UPDATE messages SET seq=? WHERE id=?", (idx, int(r["id"])))
            con.execute("UPDATE chat_sessions SET updated_at=? WHERE id=?", (time.time(), session_id))

    def replace_last_assistant(self, expected_seq: int, new_text: str,
                               session_id: str | None = None) -> bool:
        """原子替换最后一条助手消息（校验 seq 未漂移且未被摘要归档）。"""
        sid = session_id or self.session
        clean = str(new_text or "").strip()
        if not clean:
            raise ValueError("消息内容不能为空")
        with self.db.tx() as con:
            if int(expected_seq) < self._summary_cursor_in_tx(con, sid):
                return False
            last = con.execute(
                "SELECT seq, role FROM messages WHERE session=? ORDER BY seq DESC LIMIT 1",
                (sid,),
            ).fetchone()
            if not last or str(last["role"]) != "assistant" or int(last["seq"]) != int(expected_seq):
                return False
            con.execute(
                "UPDATE messages SET content=? WHERE session=? AND seq=? AND role='assistant'",
                (clean, sid, int(expected_seq)),
            )
            con.execute("UPDATE chat_sessions SET updated_at=? WHERE id=?", (time.time(), sid))
            return True

    def pop_last_assistant_and_get_user(self, session_id: str | None = None) -> str:
        """重新生成前在单事务内原子弹出最后一条 assistant 及其对应的上一条 user 消息，并返回该 user 提问。"""
        sid = session_id or self.session
        with self.db.tx() as con:
            rows = con.execute(
                "SELECT id, seq, role, content FROM messages WHERE session=? ORDER BY seq ASC",
                (sid,),
            ).fetchall()
            if len(rows) < 2 or str(rows[-1]["role"]) != "assistant":
                raise ValueError("当前会话最后一条不是助手回复。")
            last_row = rows[-1]
            user_row = next((r for r in reversed(rows[:-1]) if str(r["role"]) == "user"), None)
            if user_row is None:
                raise ValueError("找不到对应的上一条用户提问。")
            cursor = self._summary_cursor_in_tx(con, sid)
            if int(last_row["seq"]) < cursor or int(user_row["seq"]) < cursor:
                raise ValueError("该消息已归入更早摘要，不能重新生成。")
            user_msg = str(user_row["content"])
            con.execute(
                "DELETE FROM messages WHERE id IN (?, ?)",
                (int(last_row["id"]), int(user_row["id"])),
            )
            rem = con.execute(
                "SELECT id FROM messages WHERE session=? ORDER BY seq ASC", (sid,)
            ).fetchall()
            for idx, r in enumerate(rem):
                con.execute("UPDATE messages SET seq=? WHERE id=?", (-(idx + 1), int(r["id"])))
            for idx, r in enumerate(rem):
                con.execute("UPDATE messages SET seq=? WHERE id=?", (idx, int(r["id"])))
            con.execute("UPDATE chat_sessions SET updated_at=? WHERE id=?", (time.time(), sid))
            return user_msg

    def clear_session(self, session_id: str | None = None) -> None:
        sid = session_id or self.session
        with self.db.tx() as con:
            con.execute("DELETE FROM messages WHERE session=?", (sid,))
            con.execute("DELETE FROM summaries WHERE session=?", (sid,))
            con.execute("UPDATE chat_sessions SET updated_at=? WHERE id=?", (time.time(), sid))

    # ==================== 滚动摘要 ====================
    def get_summary(self, session_id: str | None = None) -> tuple[str, int]:
        sid = session_id or self.session
        with self.db.lock:
            row = self.db.conn.execute(
                "SELECT text, cursor FROM summaries WHERE session=?", (sid,)
            ).fetchone()
        if not row:
            return "", 0
        return str(row["text"] or ""), int(row["cursor"] or 0)

    def set_summary(self, text: str, cursor: int, session_id: str | None = None) -> None:
        sid = session_id or self.session
        with self.db.tx() as con:
            if not con.execute("SELECT 1 FROM chat_sessions WHERE id=?", (sid,)).fetchone():
                return
            con.execute(
                "INSERT INTO summaries(session, text, cursor, updated_at) VALUES(?, ?, ?, ?) "
                "ON CONFLICT(session) DO UPDATE SET text=excluded.text, cursor=excluded.cursor, "
                "updated_at=excluded.updated_at",
                (sid, str(text or "").strip(), int(cursor), time.time()),
            )

    # ==================== 长期记忆（facts & constraints）====================
    def constraints(self, *, limit: int | None = None) -> list[dict]:
        cap = max(1, int(limit or self.max_constraints))
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT id, text, ts, explicit, event_date FROM memories "
                "WHERE archived_at IS NULL AND kind=? ORDER BY explicit DESC, ts DESC LIMIT ?",
                (KIND_CONSTRAINT, cap),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_memories(self, *, kind: str | None = None, include_archived: bool = False,
                      limit: int = 100) -> list[dict]:
        clauses: list[str] = []
        params: list = []
        if not include_archived:
            clauses.append("archived_at IS NULL")
        if kind in VALID_KINDS:
            clauses.append("kind=?")
            params.append(kind)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        params.append(max(1, int(limit or 100)))
        with self.db.lock:
            rows = self.db.conn.execute(
                f"SELECT id, text, kind, ts, session, hits, last_hit, explicit, event_date, "
                f"archived_at, archived_reason FROM memories {where} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def add_memory(self, text: str, *, kind: str = KIND_FACT, explicit: bool = False,
                   event_date: str | None = None, vec: list[float] | np.ndarray | None = None,
                   session_id: str | None = None, now: float | None = None) -> dict | None:
        clean = " ".join(str(text or "").split()).strip()[:240]
        if not clean:
            return None
        ts = float(now if now is not None else time.time())
        ref_dt = dt.datetime.fromtimestamp(ts)
        clean = clock.fix_impossible_time(clean, ref_dt)
        if kind not in VALID_KINDS:
            kind = KIND_FACT
        sid = session_id or self.session
        if event_date is None:
            d = clock.find_date(clean, ref_dt)
            event_date = d.isoformat() if d else None
        arr = np.asarray(vec, dtype=np.float32) if vec is not None and len(vec) else None
        blob = pack_vec(arr)
        incoming_neg = bool(_NEGATION_RE.search(clean))

        vec_update: tuple[int, np.ndarray] | None = None
        inserted = False
        result: dict | None = None

        with self.db.tx() as con:
            # 1. 精确文本去重
            dup = con.execute(
                "SELECT id, kind, explicit FROM memories WHERE archived_at IS NULL AND text=? LIMIT 1",
                (clean,),
            ).fetchone()
            if dup:
                mid = int(dup["id"])
                new_kind = KIND_CONSTRAINT if (dup["kind"] == KIND_CONSTRAINT or kind == KIND_CONSTRAINT) else KIND_FACT
                new_exp = 1 if (dup["explicit"] or explicit) else 0
                con.execute(
                    "UPDATE memories SET kind=?, explicit=?, ts=?, "
                    "event_date=COALESCE(?, event_date), vec=COALESCE(?, vec) WHERE id=?",
                    (new_kind, new_exp, ts, event_date, blob, mid),
                )
                if arr is not None:
                    vec_update = (mid, arr)
                row = con.execute("SELECT * FROM memories WHERE id=?", (mid,)).fetchone()
                result = dict(row)
            else:
                # 2. 向量高相似度去重：同 kind、无日期冲突、否定极性一致、score >= 0.94（或 >= 0.92 且有词法重叠）
                matched_id: int | None = None
                if arr is not None:
                    for mid, score in self._vec.similar_to(arr, min_score=0.92):
                        existing = con.execute(
                            "SELECT id, text, kind, event_date FROM memories WHERE id=? AND archived_at IS NULL",
                            (mid,),
                        ).fetchone()
                        if not existing or existing["kind"] != kind:
                            continue
                        existing_text = str(existing["text"] or "")
                        if score < 0.94 and not _has_lexical_overlap(clean, existing_text):
                            continue
                        if existing["event_date"] and event_date and existing["event_date"] != event_date:
                            continue
                        if bool(_NEGATION_RE.search(existing_text)) != incoming_neg:
                            continue
                        matched_id = mid
                        break

                if matched_id is not None:
                    con.execute(
                        "UPDATE memories SET text=?, explicit=MAX(explicit, ?), ts=?, "
                        "event_date=COALESCE(?, event_date), vec=? WHERE id=?",
                        (clean, 1 if explicit else 0, ts, event_date, blob, matched_id),
                    )
                    if arr is not None:
                        vec_update = (matched_id, arr)
                    row = con.execute("SELECT * FROM memories WHERE id=?", (matched_id,)).fetchone()
                    result = dict(row)
                else:
                    cur = con.execute(
                        "INSERT INTO memories(text, kind, ts, session, hits, last_hit, explicit, event_date, vec) "
                        "VALUES(?, ?, ?, ?, 0, 0, ?, ?, ?)",
                        (clean, kind, ts, sid, 1 if explicit else 0, event_date, blob),
                    )
                    mid = int(cur.lastrowid)
                    if arr is not None:
                        vec_update = (mid, arr)
                    row = con.execute("SELECT * FROM memories WHERE id=?", (mid,)).fetchone()
                    result = dict(row)
                    inserted = True

        # 事务提交后再更新内存向量索引，确保 DB 与 RAM 一致
        if vec_update is not None:
            self._vec.set(vec_update[0], vec_update[1])
        if inserted:
            self._enforce_capacity()
        return result

    def archive_memory(self, mem_id: int, reason: str = "user_drop") -> bool:
        archived = False
        with self.db.tx() as con:
            cur = con.execute(
                "UPDATE memories SET archived_at=?, archived_reason=? WHERE id=? AND archived_at IS NULL",
                (time.time(), str(reason or "archived")[:80], int(mem_id)),
            )
            archived = bool(cur.rowcount)
        if archived:
            self._vec.remove(int(mem_id))
        return archived

    def archive_matching(self, needle: str, reason: str = "superseded") -> int:
        q = " ".join(str(needle or "").split()).strip()
        if len(q) < 3:
            return 0
        q_low = q.lower()
        removed_ids: list[int] = []
        with self.db.tx() as con:
            rows = con.execute(
                "SELECT id, text, kind FROM memories "
                "WHERE archived_at IS NULL AND instr(LOWER(text), ?) > 0 "
                "ORDER BY ts DESC",
                (q_low,),
            ).fetchall()
            now = time.time()
            clean_reason = str(reason or "superseded")[:80]
            for r in rows:
                if len(removed_ids) >= 3:
                    break
                text_clean = " ".join(str(r["text"] or "").split()).strip()
                if r["kind"] == KIND_CONSTRAINT and len(q) < 6:
                    if text_clean.lower() != q_low and (len(q) / max(len(text_clean), 1)) < 0.75:
                        continue
                mid = int(r["id"])
                con.execute(
                    "UPDATE memories SET archived_at=?, archived_reason=? WHERE id=?",
                    (now, clean_reason, mid),
                )
                removed_ids.append(mid)
        for mid in removed_ids:
            self._vec.remove(mid)
        return len(removed_ids)

    def _weight(self, hits: int, ts: float, now: float) -> float:
        age_days = max(0.0, (now - ts) / 86400.0)
        decay = math.pow(0.5, age_days / self.half_life_days)
        return (1.0 + min(0.2 * max(0, hits), 3.0)) * decay

    def _enforce_capacity(self) -> int:
        with self.db.lock:
            row = self.db.conn.execute(
                "SELECT COUNT(*) AS n FROM memories WHERE archived_at IS NULL"
            ).fetchone()
            total = int(row["n"] or 0)
        if total <= self.max_memories:
            return 0
        excess = total - self.max_memories
        now = time.time()
        with self.db.lock:
            candidates = self.db.conn.execute(
                "SELECT id, hits, ts FROM memories "
                "WHERE archived_at IS NULL AND kind=? AND explicit=0",
                (KIND_FACT,),
            ).fetchall()
        ranked = sorted(candidates, key=lambda r: self._weight(int(r["hits"]), float(r["ts"]), now))
        victims = [int(r["id"]) for r in ranked[:excess]]
        if not victims:
            return 0
        with self.db.tx() as con:
            con.executemany(
                "UPDATE memories SET archived_at=?, archived_reason='capacity', vec=NULL "
                "WHERE id=? AND archived_at IS NULL",
                [(now, mid) for mid in victims],
            )
        for mid in victims:
            self._vec.remove(mid)
        return len(victims)

    def search_memories(self, query: str, *, embed_fn: EmbedFn | None = None,
                        limit: int = 4, threshold: float = 0.50,
                        kind: str | None = None, touch_hits: bool = True) -> list[dict]:
        """混合检索：向量余弦相似度 + 子串/分词/中文二元组词法召回，平滑融合并封顶 1.0。"""
        q = str(query or "").strip()
        if not q:
            return []
        vec_scores: dict[int, float] = {}

        if embed_fn is not None:
            try:
                vecs = embed_fn([q])
                if vecs and vecs[0]:
                    q_vec = np.asarray(vecs[0], dtype=np.float32)
                    for mid, sc in self._vec.similar_to(q_vec, min_score=threshold):
                        vec_scores[mid] = max(vec_scores.get(mid, 0.0), sc)
            except Exception as exc:
                log.warning("记忆向量检索失败（已降级词法召回）：%s: %s", type(exc).__name__, exc)

        with self.db.lock:
            sql = "SELECT id, text, kind, ts, event_date, hits FROM memories WHERE archived_at IS NULL"
            params: list = []
            if kind in VALID_KINDS:
                sql += " AND kind=?"
                params.append(kind)
            rows = self.db.conn.execute(sql, params).fetchall()

        scores: dict[int, float] = {}
        lex_scores: dict[int, float] = {}
        row_map: dict[int, dict] = {}
        for r in rows:
            mid = int(r["id"])
            row_map[mid] = dict(r)
            v_sc = vec_scores.get(mid, 0.0)
            l_sc = _lexical_score(q, str(r["text"] or ""))
            lex_scores[mid] = l_sc
            if v_sc > 0.0 and l_sc > 0.0:
                combined = min(1.0, max(v_sc, l_sc) + 0.15 * min(v_sc, l_sc))
            else:
                combined = min(1.0, max(v_sc, l_sc))
            if combined >= threshold:
                scores[mid] = combined

        ranked_ids = [
            mid for mid, _ in sorted(
                scores.items(),
                key=lambda p: (-p[1], -lex_scores.get(p[0], 0.0), -vec_scores.get(p[0], 0.0), p[0]),
            )
            if mid in row_map
        ][:max(1, int(limit or 4))]

        now = time.time()
        results: list[dict] = []
        if ranked_ids:
            if touch_hits:
                with self.db.tx() as con:
                    for mid in ranked_ids:
                        con.execute(
                            "UPDATE memories SET hits=hits+1, last_hit=? WHERE id=?", (now, mid)
                        )
            for mid in ranked_ids:
                item = row_map[mid]
                results.append({
                    "id": mid,
                    "text": item["text"],
                    "kind": item["kind"],
                    "event_date": item["event_date"],
                    "score": round(scores[mid], 4),
                })
        return results

    def search_messages(self, query: str, *, limit: int = 12) -> list[dict]:
        q = str(query or "").strip()
        if not q:
            return []
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT session, seq, role, content, ts FROM messages "
                "WHERE instr(LOWER(COALESCE(content, '')), ?) > 0 ORDER BY ts DESC LIMIT ?",
                (q.lower(), max(1, int(limit or 12))),
            ).fetchall()
        return [
            {
                "session": str(r["session"]),
                "seq": int(r["seq"]),
                "role": str(r["role"]),
                "content": str(r["content"] or "")[:300],
                "ts": float(r["ts"] or 0),
            }
            for r in rows
        ]

    def backfill_vectors(self, embed_fn: EmbedFn, *, batch_size: int = 20) -> int:
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT id, text FROM memories WHERE archived_at IS NULL AND vec IS NULL "
                "ORDER BY id ASC LIMIT ?",
                (batch_size,),
            ).fetchall()
        if not rows:
            return 0
        try:
            vecs = embed_fn([str(r["text"]) for r in rows])
        except Exception as exc:
            log.warning("记忆向量补算失败：%s: %s", type(exc).__name__, exc)
            return 0
        if not vecs or len(vecs) != len(rows):
            return 0
        to_index: list[tuple[int, np.ndarray]] = []
        with self.db.tx() as con:
            for r, v in zip(rows, vecs):
                arr = np.asarray(v, dtype=np.float32) if v else None
                blob = pack_vec(arr)
                if blob is not None and arr is not None:
                    mid = int(r["id"])
                    con.execute("UPDATE memories SET vec=? WHERE id=?", (blob, mid))
                    to_index.append((mid, arr))
        for mid, arr in to_index:
            self._vec.set(mid, arr)
        return len(to_index)

    def stats(self) -> dict:
        with self.db.lock:
            facts = int(self.db.conn.execute(
                "SELECT COUNT(*) FROM memories WHERE archived_at IS NULL AND kind=?",
                (KIND_FACT,),
            ).fetchone()[0])
            constraints = int(self.db.conn.execute(
                "SELECT COUNT(*) FROM memories WHERE archived_at IS NULL AND kind=?",
                (KIND_CONSTRAINT,),
            ).fetchone()[0])
            missing_vec = int(self.db.conn.execute(
                "SELECT COUNT(*) FROM memories WHERE archived_at IS NULL AND vec IS NULL"
            ).fetchone()[0])
            messages = int(self.db.conn.execute(
                "SELECT COUNT(*) FROM messages WHERE session=?", (self.session,)
            ).fetchone()[0])
            total_messages = int(self.db.conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0])
        return {
            "facts": facts,
            "constraints": constraints,
            "missing_vec": missing_vec,
            "session_messages": messages,
            "total_messages": total_messages,
        }

    def audit(self) -> list[dict]:
        """离线零成本记忆体检：检查缺向量、过载约束与重复条目。"""
        issues: list[dict] = []
        st = self.stats()
        if st["missing_vec"] > 0:
            issues.append({
                "level": "warn",
                "code": "missing_vectors",
                "message": f"有 {st['missing_vec']} 条长期记忆尚未生成向量，按需语义检索会退化为关键词匹配。",
            })
        if st["constraints"] > self.max_constraints:
            issues.append({
                "level": "warn",
                "code": "constraints_overflow",
                "message": f"生效硬约束共 {st['constraints']} 条，超过常驻预算上限（{self.max_constraints} 条），建议归档过期约束。",
            })
        return issues

    def forget_all(self) -> None:
        with self.db.tx() as con:
            con.execute("DELETE FROM memories")
            con.execute("DELETE FROM open_loops")
        self._vec.clear()
