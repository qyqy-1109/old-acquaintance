# -*- coding: utf-8 -*-
"""语音合成（TTS）：DashScope WS duplex 流式协议，纯文本直出、零情绪篡改。

设计原则：
- 忠实朗读原话：只剥离 Markdown/URL/emoji/代码块与气泡标记 `@@@`，绝不擅自塞口头禅或改写句尾；
- 零情绪耦合：不依赖外部情绪打分模型，不加翻倍计费的冗余 SSML 标签；
- 失败静默：加 WS 连接超时，任何异常只打 WARNING，绝不阻断文字对话。
"""

from __future__ import annotations

import json
import re
import time
import uuid
from typing import Iterator

from websockets.sync.client import connect as ws_connect

from app import config
from app.log import get
from app.utils.bubbles import MARK

log = get("tts")

_CODE_BLOCK = re.compile(r"```.*?```", re.S)
_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F900-\U0001F9FF"
    "\U00002B00-\U00002BFF\U0000FE00-\U0000FE0F\u200d\u20e3]"
)
_MARKDOWN = re.compile(r"(^#+\s*)|(\*{1,3})|(`{1,3})|(^>\s*)", re.M)
_URL = re.compile(r"https?://\S+")
_BLANK = re.compile(r"\n{2,}")
_SSML_TAG = re.compile(r"</?[a-zA-Z][^>]*>")


def clean_for_speech(text: str) -> str:
    """把给眼睛看的回复清洗成给耳朵听的纯文本。"""
    out = str(text or "").replace(MARK, "。")
    out = _CODE_BLOCK.sub("，这段我打出来给你看。", out)
    out = _URL.sub("", out)
    out = _EMOJI.sub("", out)
    out = _MARKDOWN.sub("", out)
    out = _SSML_TAG.sub("", out)
    out = out.replace("——", "，").replace("……", "。")
    out = _BLANK.sub("。", out)
    out = re.sub(r"[ \t]+", " ", out).strip()
    return out


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?…])", text)
    out: list[str] = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if out and len(p) <= 2:
            out[-1] += p
        else:
            out.append(p)
    return out or ([text.strip()] if text.strip() else [])


def trim_for_speech(text: str, limit: int) -> str:
    """按句子截断到 limit 字以内，避免超长回复合成过慢。"""
    text = text or ""
    limit = int(limit or 0)
    if limit <= 0 or len(text) <= limit:
        return text
    out = ""
    for sentence in _split_sentences(text):
        if len(out) + len(sentence) > limit:
            break
        out += sentence
    return out or text[:limit]


def prepare(answer: str) -> dict | None:
    """准备要合成的干净台词与参数；未启用或空文本返回 None。"""
    if not config.TTS_ENABLED or not config.TTS_API_KEY or not answer:
        return None
    cleaned = clean_for_speech(answer)
    text = trim_for_speech(cleaned, config.TTS_MAX_CHARS)
    if not text:
        return None
    return {
        "text": text,
        "instruction": config.TTS_INSTRUCTION,
        "volume": 50,
        "rate": 1.0,
    }


def synth_stream(text: str, *, instruction: str = "", volume: int = 50,
                 rate: float = 1.0, stats: dict | None = None) -> Iterator[bytes]:
    """流式合成：收到一块 MP3 音频立刻 yield，失败静默结束并记 WARNING。"""
    st = stats if stats is not None else {}
    st.update({"conn": None, "started": None, "first_byte": None,
               "timeout": False, "chunks": 0, "bytes": 0})
    tid = uuid.uuid4().hex

    def hdr(action: str) -> dict:
        return {"action": action, "task_id": tid, "streaming": "duplex"}

    t0 = time.time()
    try:
        with ws_connect(
            config.TTS_WS_URL,
            additional_headers={"Authorization": f"Bearer {config.TTS_API_KEY}",
                                "X-DashScope-DataInspection": "enable"},
            max_size=16 * 1024 * 1024,
            open_timeout=5,
            close_timeout=3,
        ) as ws:
            st["conn"] = time.time() - t0
            ws.send(json.dumps({
                "header": hdr("run-task"),
                "payload": {
                    "task_group": "audio",
                    "task": "tts",
                    "function": "SpeechSynthesizer",
                    "model": config.TTS_MODEL,
                    "parameters": {
                        "text_type": "PlainText",
                        "voice": config.TTS_VOICE,
                        "format": "mp3",
                        "sample_rate": 22050,
                        "volume": volume,
                        "rate": rate,
                        "pitch": 1,
                        "enable_ssml": False,
                        "instruction": instruction,
                    },
                    "input": {},
                },
            }, ensure_ascii=False))
            sent = False
            deadline = time.time() + config.TTS_TIMEOUT
            while time.time() < deadline:
                remain = max(0.1, deadline - time.time())
                try:
                    raw = ws.recv(timeout=remain)
                except TimeoutError:
                    st["timeout"] = True
                    log.warning("TTS 合成超时（%.0fs），已产出音频继续播放", config.TTS_TIMEOUT)
                    break
                if isinstance(raw, bytes):
                    if st["first_byte"] is None:
                        st["first_byte"] = time.time() - t0
                    st["chunks"] += 1
                    st["bytes"] += len(raw)
                    yield raw
                    continue
                msg = json.loads(raw)
                ev = (msg.get("header") or {}).get("event")
                if ev == "task-started" and not sent:
                    sent = True
                    st["started"] = time.time() - t0
                    ws.send(json.dumps({"header": hdr("continue-task"),
                                        "payload": {"input": {"text": text}}},
                                       ensure_ascii=False))
                    ws.send(json.dumps({"header": hdr("finish-task"),
                                        "payload": {"input": {}}}, ensure_ascii=False))
                elif ev == "task-failed":
                    raise RuntimeError((msg.get("header") or {}).get("error_message", "task failed"))
                elif ev == "task-finished":
                    st["billed"] = (((msg.get("payload") or {}).get("usage") or {})
                                    .get("characters"))
                    break
            else:
                st["timeout"] = True
                log.warning("TTS 合成超过 %.0fs", config.TTS_TIMEOUT)
    except Exception as exc:
        st["error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
        log.warning("TTS 失败，本轮仅文字：%s: %s", type(exc).__name__, str(exc)[:120])
    finally:
        st["total"] = time.time() - t0


def speak_stream(answer: str, stats: dict | None = None) -> Iterator[bytes]:
    """流式合成入口。失败静默。"""
    p = prepare(answer)
    if not p:
        return
    st = stats if stats is not None else {}
    got = 0
    for chunk in synth_stream(p["text"], instruction=p["instruction"],
                              volume=p["volume"], rate=p["rate"], stats=st):
        got += 1
        yield chunk
    if got == 0:
        log.warning("TTS 未产出音频（error=%s，timeout=%s）", st.get("error"), st.get("timeout"))
        return
    log.info("TTS 流式：%d 字 → %d 块 / %d 字节（首字节 %s）",
             len(p["text"]), got, st.get("bytes") or 0,
             "-" if st.get("first_byte") is None else f"{st['first_byte']:.2f}s")


def speak(answer: str) -> bytes | None:
    audio = b"".join(speak_stream(answer))
    return audio or None
