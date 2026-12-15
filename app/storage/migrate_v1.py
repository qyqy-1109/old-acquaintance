# -*- coding: utf-8 -*-
"""V1 -> V2 一次性只读无损迁移器。

原则：
- 严格只读旧 `memory.db` / `world.json` / `personality.json`，绝不修改或删除旧文件；
- 保留真实资产：完整聊天记录、会话列表、滚动摘要、有效事实/经历、硬约束、世界书（含既有向量）、未过期话头；
- 彻底抛弃演人垃圾：life_state / life_events / pending_say / proactive_* / opinions /
  feedback_corrections / continuity_revisions / slots / growth / emotion / relationship；
- 幂等：写完后在 `meta` 写入 `migrated_from_v1`，重复调用自动跳过。
"""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from app.log import get
from app.storage.db import Database
from app.utils.jsonfile import write_json_atomic

log = get("migrate_v1")


def _table_set(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _col_set(con: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def _subject_from_text(text: str) -> str:
    clean = " ".join(str(text or "").split()).strip()
    if not clean:
        return "设定"
    for sep in ("：", ":", "，", ",", "。", "、", " "):
        head, found, _ = clean.partition(sep)
        if found and 2 <= len(head) <= 14:
            return head
    return clean[:12]


def _migrate_kernel_draft(data_dir: Path) -> bool:
    """若 kernel.json 尚不存在，从旧 personality.json 仅提取 name 与极简身份摘要。"""
    kernel_path = data_dir / "kernel.json"
    old_path = data_dir / "personality.json"
    if kernel_path.exists() or not old_path.exists():
        return False
    try:
        raw = json.loads(old_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    current = raw.get("current") if isinstance(raw, dict) and isinstance(raw.get("current"), dict) else raw
    if not isinstance(current, dict):
        return False
    name = str(current.get("name") or "").strip()[:32]
    identity = str(current.get("identity") or "").strip()[:240]
    if not name and not identity:
        return False
    draft = {
        "name": name or "旧识",
        "core": identity or "自然、克制、真诚地聊天，不表演、不端着。",
        "principles": [
            "以当前物理时间为准，不编造未查证的事实或实时信息。",
            "需要查天气、地点、视频或共同记忆时按需调用工具，不靠猜。",
            "直接自然地回应，不汇报记忆机制、不刻意表演关心。",
        ],
        "migrated_from_v1": True,
        "updated_at": time.time(),
    }
    write_json_atomic(str(kernel_path), draft)
    return True


def migrate_if_needed(data_dir: str | Path, db: Database) -> dict:
    """若目录里存在旧版数据且 V2 库尚未迁移过，则只读迁移到 V2。"""
    root = Path(data_dir)
    if db.get_meta("migrated_from_v1"):
        return {"migrated": False, "reason": "already_migrated"}

    old_db_path = root / "memory.db"
    old_world_path = root / "world.json"
    old_persona_path = root / "personality.json"
    if not old_db_path.exists() and not old_world_path.exists() and not old_persona_path.exists():
        return {"migrated": False, "reason": "no_v1_data"}

    stats = {
        "migrated": True,
        "sessions": 0,
        "messages": 0,
        "summaries": 0,
        "memories": 0,
        "constraints": 0,
        "world_entries": 0,
        "open_loops": 0,
        "kernel_draft": False,
    }
    now = time.time()
    seen_world: set[str] = set()

    migrated_sessions: list[tuple[str, str, float, float]] = []
    migrated_messages: list[tuple[str, int, str, str, float]] = []
    migrated_summaries: list[tuple[str, str, int, float]] = []
    migrated_memories: list[tuple] = []
    migrated_world: list[tuple[str, str, bytes | None, float]] = []
    migrated_loops: list[tuple[str, str, float, float, float]] = []

    if old_db_path.exists():
        try:
            uri = old_db_path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as old_con:
                old_con.row_factory = sqlite3.Row
                tables = _table_set(old_con)

                # 1. chat_sessions
                if "chat_sessions" in tables:
                    cols = _col_set(old_con, "chat_sessions")
                    if "id" in cols:
                        sel_title = "title" if "title" in cols else "'' AS title"
                        sel_created = "created_at" if "created_at" in cols else "0 AS created_at"
                        sel_updated = (
                            "updated_at" if "updated_at" in cols
                            else ("created_at AS updated_at" if "created_at" in cols else "0 AS updated_at")
                        )
                        for row in old_con.execute(
                            f"SELECT id, {sel_title}, {sel_created}, {sel_updated} FROM chat_sessions"
                        ):
                            sid = str(row["id"] or "").strip()
                            if not sid:
                                continue
                            migrated_sessions.append((
                                sid,
                                str(row["title"] or ""),
                                float(row["created_at"] or 0),
                                float(row["updated_at"] or 0),
                            ))

                # 2. messages（跳过旧版自动生成的 greeting 占位，并记录每个会话的旧 seq 以重映射 summary cursor）
                old_seqs_by_session: dict[str, list[int]] = {}
                if "messages" in tables:
                    cols = _col_set(old_con, "messages")
                    if {"role", "content"}.issubset(cols):
                        sel_session = "session" if "session" in cols else "'default' AS session"
                        sel_seq = (
                            "seq" if "seq" in cols
                            else ("id AS seq" if "id" in cols else "rowid AS seq")
                        )
                        sel_ts = (
                            "ts" if "ts" in cols
                            else ("created_at AS ts" if "created_at" in cols else "0 AS ts")
                        )
                        where = "WHERE COALESCE(greeting, 0) = 0" if "greeting" in cols else ""
                        seq_map: dict[str, int] = {}
                        for row in old_con.execute(
                            f"SELECT {sel_session}, {sel_seq}, role, content, {sel_ts} "
                            f"FROM messages {where} ORDER BY session, seq"
                        ):
                            content = str(row["content"] or "")
                            if not content.strip():
                                continue
                            sess = str(row["session"] or "default")
                            old_seq = int(row["seq"] if row["seq"] is not None else 0)
                            old_seqs_by_session.setdefault(sess, []).append(old_seq)
                            next_seq = seq_map.get(sess, 0)
                            seq_map[sess] = next_seq + 1
                            migrated_messages.append((
                                sess,
                                next_seq,
                                str(row["role"] or "user"),
                                content,
                                float(row["ts"] or 0),
                            ))

                # 3. summaries（按迁移后旧 seq < old_cursor 的消息数重映射 cursor）
                if "summaries" in tables:
                    cols = _col_set(old_con, "summaries")
                    if {"session", "text"}.issubset(cols):
                        sel_cursor = "cursor" if "cursor" in cols else "0 AS cursor"
                        sel_upd = "updated_at" if "updated_at" in cols else "NULL AS updated_at"
                        for row in old_con.execute(
                            f"SELECT session, text, {sel_cursor}, {sel_upd} FROM summaries"
                        ):
                            text = str(row["text"] or "").strip()
                            if not text:
                                continue
                            sess = str(row["session"] or "default")
                            old_cursor = int(row["cursor"] or 0)
                            new_cursor = sum(
                                1 for old_seq in old_seqs_by_session.get(sess, ())
                                if old_seq < old_cursor
                            )
                            migrated_summaries.append((
                                sess,
                                text,
                                new_cursor,
                                float(row["updated_at"] or now),
                            ))

                # 4. memories -> memories(fact/constraint) + world_entries
                if "memories" in tables:
                    cols = _col_set(old_con, "memories")
                    if "text" in cols:
                        sel_kind = "kind" if "kind" in cols else "'fact' AS kind"
                        sel_ts = (
                            "ts" if "ts" in cols
                            else ("created_at AS ts" if "created_at" in cols else "NULL AS ts")
                        )
                        sel_session = "session" if "session" in cols else "'' AS session"
                        sel_hits = "hits" if "hits" in cols else "0 AS hits"
                        sel_last_hit = "last_hit" if "last_hit" in cols else "0 AS last_hit"
                        sel_explicit = "explicit" if "explicit" in cols else "0 AS explicit"
                        sel_event_date = "event_date" if "event_date" in cols else "NULL AS event_date"
                        sel_vec = "vec" if "vec" in cols else "NULL AS vec"
                        sel_relaxed = "relaxed_at" if "relaxed_at" in cols else "NULL AS relaxed_at"
                        sel_archived = "archived_at" if "archived_at" in cols else "NULL AS archived_at"
                        order_by = "ORDER BY id" if "id" in cols else ""
                        for row in old_con.execute(
                            f"SELECT text, {sel_kind}, {sel_ts}, {sel_session}, {sel_hits}, "
                            f"{sel_last_hit}, {sel_explicit}, {sel_event_date}, {sel_vec}, "
                            f"{sel_relaxed}, {sel_archived} FROM memories {order_by}"
                        ):
                            if row["archived_at"] is not None:
                                continue
                            text = str(row["text"] or "").strip()
                            if not text:
                                continue
                            kind = str(row["kind"] or "fact").strip().lower()
                            if kind == "world":
                                if text not in seen_world:
                                    seen_world.add(text)
                                    migrated_world.append((
                                        _subject_from_text(text),
                                        text,
                                        row["vec"],
                                        float(row["ts"] or now),
                                    ))
                            elif kind == "constraint":
                                if row["relaxed_at"] is None:
                                    migrated_memories.append((
                                        text, "constraint", float(row["ts"] or now),
                                        str(row["session"] or ""), int(row["hits"] or 0),
                                        float(row["last_hit"] or 0), int(row["explicit"] or 1),
                                        row["event_date"], row["vec"], None, None, "constraint",
                                    ))
                                else:
                                    migrated_memories.append((
                                        text, "fact", float(row["ts"] or now),
                                        str(row["session"] or ""), int(row["hits"] or 0),
                                        float(row["last_hit"] or 0), 0,
                                        row["event_date"], row["vec"],
                                        float(row["relaxed_at"] or now), "legacy_relaxed", "archived",
                                    ))
                            else:
                                # fact / turn / episode 均归并为普通按需召回事实，原样保留向量
                                migrated_memories.append((
                                    text, "fact", float(row["ts"] or now),
                                    str(row["session"] or ""), int(row["hits"] or 0),
                                    float(row["last_hit"] or 0), int(row["explicit"] or 0),
                                    row["event_date"], row["vec"], None, None, "fact",
                                ))

                # 5. continuity_topics -> open_loops（仅迁未结案且未过期的）
                if "continuity_topics" in tables:
                    cols = _col_set(old_con, "continuity_topics")
                    if {"topic", "status"}.issubset(cols):
                        sel_summary = "summary" if "summary" in cols else "topic AS summary"
                        sel_created = "created_at" if "created_at" in cols else "NULL AS created_at"
                        sel_exp = "expires_at" if "expires_at" in cols else "NULL AS expires_at"
                        sel_upd = (
                            "updated_at" if "updated_at" in cols
                            else ("created_at AS updated_at" if "created_at" in cols else "NULL AS updated_at")
                        )
                        for row in old_con.execute(
                            f"SELECT topic, {sel_summary}, status, {sel_created}, {sel_upd}, {sel_exp} "
                            "FROM continuity_topics WHERE status='open' ORDER BY updated_at DESC LIMIT 8"
                        ):
                            exp = row["expires_at"]
                            if exp is not None and float(exp) < now:
                                continue
                            topic = str(row["topic"] or "").strip()
                            summary = str(row["summary"] or topic).strip()
                            if not topic:
                                continue
                            migrated_loops.append((
                                topic[:40],
                                summary[:160],
                                float(row["created_at"] or now),
                                float(row["updated_at"] or now),
                                float(exp) if exp is not None else now + 7 * 86400,
                            ))
        except (sqlite3.DatabaseError, OSError) as exc:
            log.warning("读取旧 memory.db 失败，跳过旧库并继续迁移：%s", exc)
            migrated_sessions.clear()
            migrated_messages.clear()
            migrated_summaries.clear()
            migrated_memories.clear()
            migrated_world.clear()
            migrated_loops.clear()
            seen_world.clear()

    # 6. world.json 补充合并进 world_entries
    if old_world_path.exists():
        try:
            raw_world = json.loads(old_world_path.read_text(encoding="utf-8"))
            entries = raw_world.get("entries") if isinstance(raw_world, dict) else []
            if isinstance(entries, list):
                for item in entries:
                    text = str(
                        (item.get("text") or item.get("content") or "")
                        if isinstance(item, dict)
                        else (item or "")
                    ).strip()
                    if not text or text in seen_world:
                        continue
                    seen_world.add(text)
                    migrated_world.append((_subject_from_text(text), text, None, now))
        except (OSError, ValueError) as exc:
            log.warning("读取旧 world.json 失败（忽略）：%s", exc)

    # 全部 V2 写入与迁移完成标记放在同一个原子事务内，避免中途失败后重试产生重复数据
    with db.tx() as con:
        for sid, title, created_at, updated_at in migrated_sessions:
            cur = con.execute(
                "INSERT OR IGNORE INTO chat_sessions(id, title, created_at, updated_at) "
                "VALUES(?, ?, ?, ?)",
                (sid, title, created_at, updated_at),
            )
            if cur.rowcount > 0:
                stats["sessions"] += 1

        for sess, seq, role, content, ts in migrated_messages:
            cur = con.execute(
                "INSERT OR IGNORE INTO messages(session, seq, role, content, ts) "
                "VALUES(?, ?, ?, ?, ?)",
                (sess, seq, role, content, ts),
            )
            if cur.rowcount > 0:
                stats["messages"] += 1

        for sess, text, cursor, updated_at in migrated_summaries:
            cur = con.execute(
                "INSERT OR REPLACE INTO summaries(session, text, cursor, updated_at) "
                "VALUES(?, ?, ?, ?)",
                (sess, text, cursor, updated_at),
            )
            if cur.rowcount > 0:
                stats["summaries"] += 1

        for (text, kind, ts, sess, hits, last_hit, explicit,
             event_date, vec, archived_at, archived_reason, stat_bucket) in migrated_memories:
            cur = con.execute(
                "INSERT OR IGNORE INTO memories(text, kind, ts, session, hits, last_hit, "
                "explicit, event_date, vec, archived_at, archived_reason) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (text, kind, ts, sess, hits, last_hit, explicit,
                 event_date, vec, archived_at, archived_reason),
            )
            if cur.rowcount > 0:
                if stat_bucket == "constraint":
                    stats["constraints"] += 1
                elif stat_bucket == "fact":
                    stats["memories"] += 1

        for subject, content, vec, updated_at in migrated_world:
            cur = con.execute(
                "INSERT OR IGNORE INTO world_entries(subject, aliases, content, vec, updated_at) "
                "VALUES(?, '[]', ?, ?, ?)",
                (subject, content, vec, updated_at),
            )
            if cur.rowcount > 0:
                stats["world_entries"] += 1

        for topic, summary, created_at, updated_at, expires_at in migrated_loops:
            cur = con.execute(
                "INSERT OR IGNORE INTO open_loops(topic, summary, status, created_at, updated_at, expires_at) "
                "VALUES(?, ?, 'open', ?, ?, ?)",
                (topic, summary, created_at, updated_at, expires_at),
            )
            if cur.rowcount > 0:
                stats["open_loops"] += 1

        con.execute(
            "INSERT INTO meta(key, value) VALUES('migrated_from_v1', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (str(int(now)),),
        )

    # 7. kernel.json 草案
    stats["kernel_draft"] = _migrate_kernel_draft(root)

    log.info(
        "已完成 V1→V2 只读无损迁移：sessions=%d messages=%d memories=%d constraints=%d world=%d loops=%d",
        stats["sessions"], stats["messages"], stats["memories"],
        stats["constraints"], stats["world_entries"], stats["open_loops"],
    )
    return stats
