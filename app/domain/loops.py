# -*- coding: utf-8 -*-
"""未完话头（Open Loops）：常驻脑区的轻量跨轮挂起事项。

职责单一：
- 只装当下尚未了结的话题、近期明确约定或未恢复的变故；
- 常驻读取严格限量（默认 ≤5 条），带默认 TTL 自动退场，支持一键结案退租预算。
"""

from __future__ import annotations

import datetime as dt
import re
import time

from app.storage.db import Database
from app.utils import textsim

_DUE_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_due_date(raw: str | None) -> tuple[str | None, dt.date | None]:
    s = str(raw or "").strip()
    if not _DUE_DATE_RE.match(s):
        return None, None
    try:
        d = dt.date.fromisoformat(s)
    except ValueError:
        return None, None
    return d.isoformat(), d


class OpenLoopStore:
    def __init__(self, db: Database, *, default_ttl_days: float = 7.0, max_active: int = 5):
        self.db = db
        self.default_ttl_days = max(1.0, float(default_ttl_days or 7.0))
        self.max_active = max(1, int(max_active or 5))

    def list_active(self, *, limit: int | None = None, now: float | None = None) -> list[dict]:
        """返回未过期且 status='open' 的话头，按更新时间倒序。"""
        ts = float(now if now is not None else time.time())
        self.prune_expired(now=ts)
        cap = max(1, int(limit or self.max_active))
        with self.db.lock:
            rows = self.db.conn.execute(
                "SELECT id, topic, summary, due_date, status, created_at, updated_at, expires_at "
                "FROM open_loops "
                "WHERE status='open' AND (expires_at IS NULL OR expires_at > ?) "
                "ORDER BY updated_at DESC LIMIT ?",
                (ts, cap),
            ).fetchall()
        return [dict(row) for row in rows]

    def list_all(self, *, include_closed: bool = False, limit: int = 30) -> list[dict]:
        now = time.time()
        if not include_closed:
            self.prune_expired(now=now)
        with self.db.lock:
            if include_closed:
                rows = self.db.conn.execute(
                    "SELECT id, topic, summary, due_date, status, created_at, updated_at, expires_at "
                    "FROM open_loops ORDER BY status DESC, updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = self.db.conn.execute(
                    "SELECT id, topic, summary, due_date, status, created_at, updated_at, expires_at "
                    "FROM open_loops WHERE status='open' AND (expires_at IS NULL OR expires_at > ?) "
                    "ORDER BY updated_at DESC LIMIT ?",
                    (now, limit),
                ).fetchall()
        return [dict(row) for row in rows]

    def upsert(self, topic: str, summary: str, *, due_date: str | None = None,
               ttl_days: float | None = None, now: float | None = None) -> dict:
        clean_topic = " ".join(str(topic or "").split()).strip()[:40]
        clean_summary = " ".join(str(summary or "").split()).strip()[:160]
        if not clean_topic:
            raise ValueError("话头主题不能为空")
        if not clean_summary:
            clean_summary = clean_topic
        ts = float(now if now is not None else time.time())
        ttl = max(1.0, float(ttl_days if ttl_days is not None else self.default_ttl_days))
        clean_due, due_obj = _parse_due_date(due_date)
        expires_at = ts + ttl * 86400.0
        if due_obj is not None:
            due_ts = dt.datetime.combine(due_obj, dt.time(23, 59, 59)).timestamp()
            if due_ts > ts:
                expires_at = max(expires_at, due_ts + 2 * 86400.0)

        self.prune_expired(now=ts)
        q_norm = textsim.normalize(clean_topic).lower()

        with self.db.tx() as con:
            active_rows = con.execute(
                "SELECT id, topic, due_date, updated_at, expires_at FROM open_loops "
                "WHERE status='open' AND (expires_at IS NULL OR expires_at > ?) "
                "ORDER BY updated_at DESC",
                (ts,),
            ).fetchall()

            matched_id: int | None = None
            for r in active_rows:
                t_raw = str(r["topic"] or "")
                t_norm = textsim.normalize(t_raw).lower()
                if q_norm and t_norm == q_norm:
                    matched_id = int(r["id"])
                    break
            if matched_id is None and len(q_norm) >= 2:
                for r in active_rows:
                    t_raw = str(r["topic"] or "")
                    t_norm = textsim.normalize(t_raw).lower()
                    if len(t_norm) < 2:
                        continue
                    if (
                        q_norm in t_norm
                        or t_norm in q_norm
                        or textsim.similar(t_raw.lower(), clean_topic.lower()) >= 0.65
                    ):
                        matched_id = int(r["id"])
                        break

            if matched_id is not None:
                loop_id = matched_id
                con.execute(
                    "UPDATE open_loops SET topic=?, summary=?, due_date=COALESCE(?, due_date), "
                    "updated_at=?, expires_at=MAX(COALESCE(expires_at, 0), ?) WHERE id=?",
                    (clean_topic, clean_summary, clean_due, ts, expires_at, loop_id),
                )
            else:
                cur = con.execute(
                    "INSERT INTO open_loops(topic, summary, due_date, status, created_at, updated_at, expires_at) "
                    "VALUES(?, ?, ?, 'open', ?, ?, ?)",
                    (clean_topic, clean_summary, clean_due, ts, ts, expires_at),
                )
                loop_id = int(cur.lastrowid)

            # 保持活跃话头数不超出 max_active，自动淘汰最老的非紧急溢出项
            open_rows = con.execute(
                "SELECT id, due_date, updated_at FROM open_loops "
                "WHERE status='open' AND (expires_at IS NULL OR expires_at > ?) "
                "ORDER BY updated_at ASC",
                (ts,),
            ).fetchall()
            if len(open_rows) > self.max_active:
                excess = len(open_rows) - self.max_active
                today = dt.datetime.fromtimestamp(ts).date()

                def _evict_key(r) -> tuple[int, int, float, int]:
                    is_current = 1 if int(r["id"]) == loop_id else 0
                    urgent = 0
                    _, d_obj = _parse_due_date(r["due_date"])
                    if d_obj is not None and 0 <= (d_obj - today).days <= 3:
                        urgent = 1
                    return (is_current, urgent, float(r["updated_at"] or 0.0), int(r["id"]))

                for victim in sorted(open_rows, key=_evict_key)[:excess]:
                    con.execute(
                        "UPDATE open_loops SET status='expired', updated_at=? WHERE id=?",
                        (ts, int(victim["id"])),
                    )

            row = con.execute("SELECT * FROM open_loops WHERE id=?", (loop_id,)).fetchone()
        return dict(row)

    def close(self, loop_id: int) -> bool:
        with self.db.tx() as con:
            cur = con.execute(
                "UPDATE open_loops SET status='done', updated_at=? WHERE id=? AND status='open'",
                (time.time(), int(loop_id)),
            )
            return cur.rowcount > 0

    def close_by_topic(self, topic: str) -> int:
        clean = " ".join(str(topic or "").split()).strip()
        if not clean:
            return 0
        q_norm = textsim.normalize(clean).lower()
        if not q_norm:
            return 0
        now = time.time()
        with self.db.tx() as con:
            rows = con.execute(
                "SELECT id, topic FROM open_loops WHERE status='open'"
            ).fetchall()
            exact_ids: list[int] = []
            sub_ids: list[int] = []
            for r in rows:
                t_norm = textsim.normalize(str(r["topic"] or "")).lower()
                if not t_norm:
                    continue
                if t_norm == q_norm:
                    exact_ids.append(int(r["id"]))
                elif (
                    len(q_norm) >= 2
                    and len(t_norm) >= 2
                    and (q_norm in t_norm or t_norm in q_norm)
                    and (min(len(q_norm), len(t_norm)) / max(len(q_norm), len(t_norm))) >= 0.5
                ):
                    sub_ids.append(int(r["id"]))
            target_ids = exact_ids or sub_ids
            for lid in target_ids:
                con.execute(
                    "UPDATE open_loops SET status='done', updated_at=? WHERE id=? AND status='open'",
                    (now, lid),
                )
            return len(target_ids)

    def delete(self, loop_id: int) -> bool:
        with self.db.tx() as con:
            cur = con.execute("DELETE FROM open_loops WHERE id=?", (int(loop_id),))
            return cur.rowcount > 0

    def prune_expired(self, now: float | None = None) -> int:
        ts = float(now if now is not None else time.time())
        with self.db.tx() as con:
            cur = con.execute(
                "UPDATE open_loops SET status='expired', updated_at=? "
                "WHERE status='open' AND expires_at IS NOT NULL AND expires_at <= ?",
                (ts, ts),
            )
            return int(cur.rowcount or 0)
