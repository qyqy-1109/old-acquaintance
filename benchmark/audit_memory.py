# -*- coding: utf-8 -*-
"""离线记忆口径审计：不调模型，只读 memory.db。

回答三个问题：
1. 写入：总轮次、有写入的轮次、写入原因分布、记忆种类/命中情况；
2. 摘要：当前消息数离触发线还差多少，摘要表是否真的有内容；
3. 约束：用户消息里有多少句看起来像硬约束，而库里实际有多少条 constraint。

用法：
    python benchmark/audit_memory.py
    python benchmark/audit_memory.py --db path/to/memory.db --json report.json
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

CONSTRAINT_HINT = re.compile(
    r"(不要|别|不能|不准|必须|一定|记得|忌口|过敏|禁止|不允许|别再|不许)")


def _rows(db: sqlite3.Connection, sql: str, params=()):
    try:
        return [dict(row) for row in db.execute(sql, params).fetchall()]
    except sqlite3.Error:
        return []


def _one(db: sqlite3.Connection, sql: str, params=()):
    rows = _rows(db, sql, params)
    return rows[0] if rows else {}


def _events(db: sqlite3.Connection) -> list[dict]:
    out = []
    for row in _rows(db, "SELECT kind, payload FROM events ORDER BY id"):
        try:
            payload = json.loads(row.get("payload") or "{}")
        except Exception:
            payload = {}
        out.append({"kind": row.get("kind"), **payload})
    return out


def _write_outcomes(events: list[dict]) -> dict:
    current = [e for e in events if e.get("kind") == "write_outcome"]
    if current:
        reasons = Counter(str(e.get("reason") or "unknown") for e in current)
        statuses = Counter(str(e.get("status") or "unknown") for e in current)
        return {"source": "write_outcome", "count": len(current),
                "reasons": dict(reasons), "statuses": dict(statuses)}
    turns = [e for e in events if e.get("kind") == "turn"]
    wrote = sum(1 for e in turns
                if any(int(e.get(key) or 0) for key in ("facts", "world", "cons", "selfs", "slots")))
    return {"source": "turn_fallback", "count": len(turns),
            "wrote": wrote, "no_write": len(turns) - wrote}


def _summary_state(db: sqlite3.Connection, cfg: dict) -> list[dict]:
    every = int(cfg.get("summarize_every") or 0)
    window = int(cfg.get("window") or 0)
    trigger = 2 * (window + every)
    sessions = _rows(db, "SELECT session, COUNT(*) AS n FROM messages GROUP BY session")
    summaries = {row.get("session"): row for row in _rows(db, "SELECT * FROM summaries")}
    out = []
    for row in sessions:
        sid = row.get("session") or "default"
        n = int(row.get("n") or 0)
        summary = summaries.get(sid) or {}
        out.append({
            "session": sid,
            "messages": n,
            "trigger_messages": trigger,
            "next_in": max(0, trigger - n) if every > 0 else 0,
            "would_trigger": bool(every > 0 and n >= trigger),
            "summary_rows": 1 if summary else 0,
            "summary_cursor": int(summary.get("cursor") or 0),
            "summary_chars": len(str(summary.get("text") or "")),
        })
    return out


def _log_stats(log_root: str) -> dict:
    """按 source 统计日志；旧日志没有 [source/instance] 前缀，归到 legacy。"""
    root = Path(log_root)
    if not root.exists():
        return {}
    seen: set[Path] = set()
    stats: dict[str, dict] = {}
    for pattern in ("app.log*", "*/app.log*", "*/*/app.log*"):
        for path in root.glob(pattern):
            if path in seen or not path.is_file():
                continue
            seen.add(path)
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for line in lines:
                match = re.search(r"\[(real|bench|snapshot|test)/", line)
                source = match.group(1) if match else "legacy"
                item = stats.setdefault(source, {
                    "files": 0, "rounds": 0, "no_write": 0,
                    "extract_fail": 0, "embed_fail": 0,
                })
                if "对话一轮" in line:
                    item["rounds"] += 1
                if "无新记忆" in line:
                    item["no_write"] += 1
                if "提炼失败" in line:
                    item["extract_fail"] += 1
                if "embedding" in line and ("失败" in line or "unavailable" in line):
                    item["embed_fail"] += 1
            stats[source]["files"] += 1
    return dict(sorted(stats.items()))


def audit(db_path: str, cfg: dict, log_root: str = "") -> dict:
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    try:
        events = _events(db)
        memory_rows = _rows(
            db,
            "SELECT kind, actor, hits, explicit, archived_at FROM memories")
        active = [m for m in memory_rows if not m.get("archived_at")]
        by_kind = Counter(str(m.get("kind") or "unknown") for m in active)
        by_actor = Counter(str(m.get("actor") or "user") for m in active)
        zero_hits = sum(1 for m in active if int(m.get("hits") or 0) == 0)
        explicit = sum(1 for m in active if int(m.get("explicit") or 0))

        messages = _one(db, "SELECT COUNT(*) AS n FROM messages").get("n", 0)
        user_messages = _one(
            db, "SELECT COUNT(*) AS n FROM messages WHERE role='user'").get("n", 0)
        user_texts = [str(r.get("content") or "") for r in _rows(
            db, "SELECT content FROM messages WHERE role='user' ORDER BY ts, seq")]
        constraint_hits = [text for text in user_texts if CONSTRAINT_HINT.search(text)]

        return {
            "db": str(Path(db_path).resolve()),
            "messages": int(messages),
            "user_messages": int(user_messages),
            "turns_approx": int(user_messages),
            "memories": {
                "active": len(active),
                "by_kind": dict(by_kind),
                "by_actor": dict(by_actor),
                "never_recalled": zero_hits,
                "explicit": explicit,
            },
            "write_outcomes": _write_outcomes(events),
            "logs": _log_stats(log_root) if log_root else {},
            "summary": _summary_state(db, cfg),
            "constraints": {
                "actual_rows": int(by_kind.get("constraint", 0)),
                "hint_messages": len(constraint_hits),
                "examples": constraint_hits[:8],
            },
            "events": dict(Counter(str(e.get("kind") or "unknown") for e in events)),
        }
    finally:
        db.close()


def _print(report: dict) -> None:
    print(f"DB: {report['db']}")
    print(f"消息 {report['messages']} 条 / 用户发言 {report['user_messages']} 条"
          f"（约 {report['turns_approx']} 轮）")
    mem = report["memories"]
    print(f"活跃记忆 {mem['active']} 条；从未被召回 {mem['never_recalled']} 条；"
          f"显式记忆 {mem['explicit']} 条")
    print(f"  按 kind：{mem['by_kind']}")
    print(f"  按 actor：{mem['by_actor']}")
    print(f"写入结果：{report['write_outcomes']}")
    if report.get("logs"):
        print("日志（按 source）：")
        for source, item in report["logs"].items():
            print(f"  {source}: {item}")
    print("摘要：")
    for item in report["summary"]:
        print(f"  {item['session']}: messages {item['messages']}/{item['trigger_messages']}，"
              f"距触发 {item['next_in']} 条，would_trigger={item['would_trigger']}，"
              f"摘要 {item['summary_rows']} 行/{item['summary_chars']} 字")
    c = report["constraints"]
    print(f"约束：实际 {c['actual_rows']} 条；用户消息中疑似硬约束 {c['hint_messages']} 句")
    for text in c["examples"]:
        print(f"  - {text[:100]}")
    print(f"事件：{report['events']}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "memory.db"))
    ap.add_argument("--logs", default=str(ROOT / "logs"))
    ap.add_argument("--no-logs", action="store_true")
    ap.add_argument("--json", default="")
    args = ap.parse_args()

    try:
        from app import config
        cfg = dict(config.MEMORY_CFG)
    except Exception:
        cfg = {"window": 10, "summarize_every": 6}

    if not Path(args.db).exists():
        print(f"找不到数据库：{args.db}")
        return 2
    report = audit(args.db, cfg, "" if args.no_logs else args.logs)
    _print(report)
    if args.json:
        Path(args.json).write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"JSON 已写入 {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
