# -*- coding: utf-8 -*-
"""多消息气泡切分器：后端与前端 `bubble.js` 严格对齐的单一规则真源。

三条硬规则：
1. 任意位置出现完整标记 `@@@` 均表示分条（普通 `@` / `@@` 保留）；
2. 空行丢弃，不产生空气泡；
3. 超过条数上限时并进最后一条，不丢字。

同时提供 `clean_reply()` 剥离内部分隔符，供记忆落库与 TTS 使用，杜绝 `@@@` 泄漏。
"""

from __future__ import annotations

MARK = "@@@"
MAX_MESSAGES = 3


def split_messages(text: str, max_messages: int = MAX_MESSAGES,
                   mark: str = MARK) -> list[str]:
    """把完整回复切成 1~`max_messages` 条干净气泡，行为与 `bubble.js` 完全一致。"""
    limit = max(1, int(max_messages or 1))
    segments: list[str] = []
    slot = -1
    buf = str(text or "")

    def commit(raw: str) -> None:
        nonlocal slot
        line = raw.strip()
        if not line:
            return
        at = slot if slot >= 0 else min(len(segments), limit - 1)
        if at < len(segments):
            segments[at] = f"{segments[at]}\n{line}"
        else:
            segments.append(line)
        slot = at

    while buf:
        newline = buf.find("\n")
        marker = buf.find(mark) if mark else -1
        if marker >= 0 and (newline < 0 or marker < newline):
            commit(buf[:marker])
            buf = buf[marker + len(mark):]
            slot = -1
        elif newline >= 0:
            commit(buf[:newline])
            buf = buf[newline + 1:].lstrip()
        else:
            commit(buf)
            break
    return segments


def clean_reply(text: str, max_messages: int = MAX_MESSAGES,
                mark: str = MARK) -> str:
    """返回不含内部 `@@@` 标记的干净文本（供历史存储与 TTS 使用）。"""
    parts = split_messages(text, max_messages=max_messages, mark=mark)
    return "\n".join(parts)
