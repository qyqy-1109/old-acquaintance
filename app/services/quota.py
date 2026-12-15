# -*- coding: utf-8 -*-
"""每用户用量配额（成本护栏）。

**为什么需要**：LLM 调用是这个项目的主要成本，而每个用户每轮要跑 1~3 次后台调用。
没有配额时，一个脚本就能把额度刷光 —— 界面上"多试几句"和脚本"每秒一轮"看起来一样。

**为什么用内存计数**：配额是软护栏、不是计费依据。重启清零可以接受，而且不落盘就
不会引入"配额文件写坏 → 所有人被锁"这类新故障。真要精确计费时再换成表存储。

**为什么拒绝时必须说清恢复时间**：她"突然不说话了"和"今天说够了"是两种完全不同的
体验。只回一句"不行"，用户只会觉得她坏了 —— 与"失败要可见"是同一条道理。
"""

from __future__ import annotations

import datetime as dt
import threading

from app import config
from app.log import get

log = get("quota")

# 每用户每天允许的**轮数**（一轮 ≈ 1~3 次后台调用）。0 = 不限。
_DEFAULT_DAILY_TURNS = config.daily_turns()
DAILY_TURNS = _DEFAULT_DAILY_TURNS
_QUOTA_EXCEEDED_MSG = "今天的对话轮数已达上限（{limit} 轮），请明天再试，或调大 WB_DAILY_TURNS。"

_lock = threading.Lock()
_used: dict[str, tuple[str, int]] = {}          # uid -> (日期, 已用轮数)


def _today() -> str:
    return dt.date.today().isoformat()


def _key(uid: str) -> str:
    return (uid or "").strip() or "（默认）"


def _daily_limit() -> int:
    return DAILY_TURNS if DAILY_TURNS != _DEFAULT_DAILY_TURNS else config.daily_turns()


def check(uid: str = "") -> tuple[bool, str]:
    """能不能再来一轮。返回 (是否放行, 拒绝理由)。"""
    limit = _daily_limit()
    if limit <= 0:
        return True, ""
    key = _key(uid)
    today = _today()
    with _lock:
        day, n = _used.get(key, (today, 0))
        if day != today:                        # 跨天自动重置
            n = 0
    if n >= limit:
        return False, _QUOTA_EXCEEDED_MSG.format(limit=limit)
    return True, ""


def try_reserve(uid: str = "", n: int = 1) -> tuple[bool, str]:
    """原子检查并预扣配额，防止并发请求穿透每日上限。返回 (是否放行, 拒绝理由)。"""
    limit = _daily_limit()
    if limit <= 0 or n <= 0:
        return True, ""
    key = _key(uid)
    today = _today()
    with _lock:
        day, cur = _used.get(key, (today, 0))
        if day != today:
            cur = 0
        if cur + n > limit:
            return False, _QUOTA_EXCEEDED_MSG.format(limit=limit)
        _used[key] = (today, cur + n)
        return True, ""


def refund(uid: str = "", n: int = 1) -> None:
    """退还预扣但未实际交付的配额（如模型空回复或连接失败）。"""
    if n <= 0:
        return
    key = _key(uid)
    today = _today()
    with _lock:
        day, cur = _used.get(key, (today, 0))
        if day != today:
            return
        _used[key] = (today, max(0, cur - n))


def spend(uid: str = "", n: int = 1) -> int:
    """记一笔用量，返回今日累计。"""
    if n <= 0:
        return used(uid)
    key = _key(uid)
    today = _today()
    with _lock:
        day, cur = _used.get(key, (today, 0))
        if day != today:
            cur = 0
        cur += n
        _used[key] = (today, cur)
        return cur


def used(uid: str = "") -> int:
    key = _key(uid)
    with _lock:
        day, n = _used.get(key, (_today(), 0))
        return n if day == _today() else 0
