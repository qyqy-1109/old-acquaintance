# -*- coding: utf-8 -*-
"""按需记忆与世界书召回工具（recall_memory）。

平时闲聊零存在感；只有模型需要核对共同设定、过往事实或历史对话原话时才调用。
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from app.domain.memory import MemoryStore
from app.domain.world import WorldStore
from app.tools.base import ToolContext, ToolSpec


def _safe_int(val: object, default: int) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        return int(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _recorded_date(mem: dict[str, Any], store: MemoryStore) -> str | None:
    ts = mem.get("ts")
    if ts is None and mem.get("id") is not None and hasattr(store, "db"):
        try:
            with store.db.lock:
                row = store.db.conn.execute(
                    "SELECT ts FROM memories WHERE id=?", (int(mem["id"]),)
                ).fetchone()
            if row:
                ts = row["ts"]
        except Exception:
            ts = None
    if ts:
        try:
            return dt.datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d")
        except (TypeError, ValueError, OSError):
            return None
    return None


def make_memory_tool(store: MemoryStore, world: WorldStore, *, threshold: float = 0.50) -> ToolSpec:
    def _handle(args: dict, ctx: ToolContext) -> dict:
        query = str(args.get("query") or "").strip()
        if not query:
            return {"ok": False, "error": "缺少检索关键词 query"}
        scope = str(args.get("scope") or "all").strip().lower()
        limit = max(1, min(8, _safe_int(args.get("limit"), 4)))

        out: dict = {"ok": True, "query": query}
        if scope in ("all", "world"):
            out["world"] = [
                {"subject": w["subject"], "content": w["content"]}
                for w in world.search(query, embed_fn=ctx.embed_fn, limit=min(limit, 4), threshold=threshold)
            ]
        if scope in ("all", "memory", "fact"):
            recalled_mems: list[dict[str, Any]] = []
            for m in store.search_memories(query, embed_fn=ctx.embed_fn, limit=limit, threshold=threshold):
                entry: dict[str, Any] = {
                    "text": m["text"],
                    "kind": m["kind"],
                    "event_date": m.get("event_date"),
                }
                if not entry["event_date"]:
                    rec_date = _recorded_date(m, store)
                    if rec_date:
                        entry["recorded_date"] = rec_date
                recalled_mems.append(entry)
            out["memories"] = recalled_mems
        if scope in ("all", "history"):
            out["history"] = [
                {"role": m["role"], "content": m["content"][:200]}
                for m in store.search_messages(query, limit=min(limit, 5))
            ]
        found = any(out.get(k) for k in ("world", "memories", "history"))
        out["found"] = found
        if not found:
            out["note"] = "未查到相关记录，请如实说明不要编造。"
        return out

    return ToolSpec(
        name="recall_memory",
        description="按需查阅世界书设定、长期记忆事实或历史对话原话。普通日常闲聊无需调用。",
        status_label="想一下…",
        timeout=6.0,
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "要查找的具体实体名、事件或关键词"},
                "scope": {
                    "type": "string",
                    "enum": ["all", "world", "memory", "history"],
                    "description": "检索范围，默认 all",
                },
                "limit": {"type": "integer", "description": "返回条数上限（1~8）"},
            },
            "required": ["query"],
        },
        handler=_handle,
    )
