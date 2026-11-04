# -*- coding: utf-8 -*-
"""进程内的层状态：让每一层能回答“没触发 / 正常 / 坏了”。

为什么单独做注册表：过去的日志只有 WARNING，没有“这一层现在是什么状态”。
summary 没触发、continuity 被 try/except 跳过、growth 没有文件，在日志里都只是
不同形状的安静。health 需要的是固定词表：

    ok        最近一次执行成功
    empty     正常运行，但还没到触发条件 / 还没有内容
    degraded  执行失败，但主流程继续
    disabled  功能被关闭或尚未实现
    unknown   还没有运行记录

按 user_id 隔离；`/api/state` 返回当前用户的快照，`/api/healthz` 只返回聚合计数，
不暴露用户 id。状态是进程内的“当前值”，历史仍以 events 表为准。
"""

from __future__ import annotations

import copy
import threading
import time
from typing import Any

LAYERS = ("memory_write", "summary", "recall", "continuity", "growth", "episode")
STATUSES = ("ok", "empty", "degraded", "disabled", "unknown")

# 单层严重度：degraded 最差；disabled 是设计状态，不应把整体拖成 unhealthy。
_SEVERITY = {"ok": 0, "disabled": 1, "unknown": 2, "empty": 3, "degraded": 4}
# 聚合整机的严重度：disabled 和 ok 一样算健康。
_OVERALL_SEVERITY = {"ok": 0, "disabled": 0, "unknown": 1, "empty": 2, "degraded": 3}

_LOCK = threading.RLock()
_STATE: dict[str, dict[str, dict[str, Any]]] = {}


def _uid(user_id: str | None) -> str:
    return str(user_id or "default")


def entry(layer: str, status: str, detail: str = "",
          now: float | None = None) -> dict[str, Any]:
    """构造一条层状态；未知层名交给调用方判断，这里只做词表兜底。"""
    if status not in STATUSES:
        status = "unknown"
    stamp = float(now if now is not None else time.time())
    return {
        "layer": str(layer),
        "status": status,
        "detail": str(detail or ""),
        "last_run": stamp,
        "updated_at": stamp,
    }


def mark(user_id: str | None, layer: str, status: str, detail: str = "",
         *, now: float | None = None) -> dict[str, Any] | None:
    """记录某一层的当前状态；未知层名直接忽略，避免拼写错误污染快照。"""
    if layer not in LAYERS:
        return None
    item = entry(layer, status, detail, now=now)
    with _LOCK:
        _STATE.setdefault(_uid(user_id), {})[layer] = item
    return copy.deepcopy(item)


def snapshot(user_id: str | None) -> dict[str, dict[str, Any]]:
    """当前用户的六层状态；没跑过的层返回 unknown，而不是缺席。"""
    uid = _uid(user_id)
    with _LOCK:
        stored = _STATE.get(uid, {})
        return {
            layer: copy.deepcopy(stored.get(layer) or entry(
                layer, "unknown", "还没有运行记录", now=0))
            for layer in LAYERS
        }


def aggregate() -> dict[str, Any]:
    """给 /healthz 的聚合视图：只报状态和数量，不暴露用户 id。"""
    with _LOCK:
        users = list(_STATE)
        snapshot_users = {uid: dict(items) for uid, items in _STATE.items()}

    layers: dict[str, dict[str, Any]] = {}
    for layer in LAYERS:
        entries = [items[layer] for items in snapshot_users.values() if layer in items]
        if not entries:
            layers[layer] = {"status": "unknown", "detail": "还没有实例上报", "users": 0}
            continue
        worst = max(entries, key=lambda item: _SEVERITY.get(item.get("status"), 2))
        counts: dict[str, int] = {}
        for item in entries:
            status = str(item.get("status") or "unknown")
            counts[status] = counts.get(status, 0) + 1
        detail = "、".join(f"{status} {n}" for status, n in sorted(counts.items()))
        layers[layer] = {
            "status": worst.get("status", "unknown"),
            "detail": f"{len(entries)} 个实例：{detail}",
            "users": len(entries),
        }

    if not layers:
        overall = "unknown"
    else:
        overall = max(
            (item["status"] for item in layers.values()),
            key=lambda status: _OVERALL_SEVERITY.get(status, 1),
        )
    return {"status": overall, "users": len(users), "layers": layers}


def clear() -> None:
    """测试隔离用：清空进程内的状态，不影响数据库 events。"""
    with _LOCK:
        _STATE.clear()
