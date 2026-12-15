# -*- coding: utf-8 -*-
"""短句字符级相似度工具（零网络、零 embedding 依赖）。"""

from __future__ import annotations

import difflib
import re

_PUNCT = re.compile(r"[\s，。！？；：、,.!?;:()\[\]{}「」『』\"'…~～—－-]+")


def normalize(text: str) -> str:
    """去掉标点与空白，只留正文字符。"""
    return _PUNCT.sub("", str(text or ""))


def similar(a: str, b: str) -> float:
    """两句的字符级相似度（0~1）。任一句为空给 0；包含关系算 1.0。"""
    x, y = normalize(a), normalize(b)
    if not x or not y:
        return 0.0
    if x == y:
        return 1.0
    if x in y or y in x:
        return 1.0
    return difflib.SequenceMatcher(None, x, y).ratio()
