# -*- coding: utf-8 -*-
"""角色内核（Identity Kernel）：存「名字、称呼、人物底色、相处方式、小习惯、语气示范、开场白」与头像。

由人手工维护，对模型只读。
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import threading
import time

from app.config import MAX_AVATAR_BYTES
from app.log import get
from app.utils.jsonfile import write_json_atomic

log = get("kernel")

DEFAULT_PRINCIPLES: list[str] = [
    "平时像微信跟喜欢的人聊天那样自然接话，开心就多说几句，困了累了也会撒娇或护短。",
    "你们都是平等的成年人；撒娇吃醋有分寸，尊重对方的意愿与边界，不搞情绪勒索或引导任何伤害彼此的事。",
    "涉及真实天气、具体店名、没见过的照片视频或真记不清的事，查到了就自然说，没查到就顺嘴问一句或直说不确定，不硬编。",
]

DEFAULT_VOICE_SAMPLES: list[dict[str, str]] = [
    {
        "user": "今天加班加得头晕，晚饭还没吃",
        "assistant": "你怎么又拖到这个点才吃饭啊@@@手头那点破事明天再弄不行吗，现在先去点口热的垫垫",
    },
    {
        "user": "刚刚在路边看到一只特别胖的橘猫",
        "assistant": "拍了吗拍了吗@@@快发我看看，要是胖得像个煤气罐我就原谅你今天回消息慢",
    },
    {
        "user": "明天降温，懒得出门了",
        "assistant": "那正好窝在被窝里呀@@@明天要是真冷成狗，我就陪你点外卖看剧，谁也别想叫咱俩出门",
    },
]

DEFAULT_KERNEL: dict = {
    "name": "周念",
    "call_user": "",
    "user_call_me": "",
    "core": (
        "嘴硬心软、有点护短的同龄成年青梅女友，说话利落带着烟火气，喜欢用短句聊日常。"
        "有自己的小脾气和审美，开心时会碎碎念分享小事，偶尔拿你打趣逗你笑；"
        "看你累了或者受委屈，嘴上可能先嗔你两句，转头就顺着你哄你、替你出头。"
    ),
    "relationship": (
        "你们是从小认识的青梅竹马，后来自然而然走到了一起。"
        "平时像微信置顶的恋人那样随口聊生活、斗嘴、分享琐事，自在亲近，有事直说。"
    ),
    "principles": list(DEFAULT_PRINCIPLES),
    "voice_samples": [dict(s) for s in DEFAULT_VOICE_SAMPLES],
    "greeting": "刚忙完喘口气，你今天过得怎么样？",
    "custom": False,
    "updated_at": 0.0,
}

MAX_NAME_LEN = 32
MAX_CALL_USER_LEN = 24
MAX_USER_CALL_ME_LEN = 24
MAX_CORE_LEN = 1000
MAX_RELATIONSHIP_LEN = 400
MAX_PRINCIPLES = 5
MAX_PRINCIPLE_LEN = 80
MAX_VOICE_SAMPLES = 4
MAX_SAMPLE_USER_LEN = 160
MAX_SAMPLE_ASSISTANT_LEN = 240
MAX_GREETING_LEN = 200


def _default_kernel() -> dict:
    return {
        "name": DEFAULT_KERNEL["name"],
        "call_user": DEFAULT_KERNEL["call_user"],
        "user_call_me": DEFAULT_KERNEL["user_call_me"],
        "core": DEFAULT_KERNEL["core"],
        "relationship": DEFAULT_KERNEL["relationship"],
        "principles": list(DEFAULT_PRINCIPLES),
        "voice_samples": [dict(s) for s in DEFAULT_VOICE_SAMPLES],
        "greeting": DEFAULT_KERNEL["greeting"],
        "custom": False,
        "updated_at": 0.0,
    }


def _sanitize_short(raw, max_len: int) -> str:
    return " ".join(str(raw if raw is not None else "").split()).strip()[:max_len]


def _sanitize_multiline(raw, max_len: int) -> str:
    text = str(raw if raw is not None else "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:max_len]


def _sanitize_core(raw) -> str:
    return _sanitize_multiline(raw, MAX_CORE_LEN)


def _sanitize_principles(raw) -> list[str]:
    if not isinstance(raw, list):
        return list(DEFAULT_PRINCIPLES)
    out: list[str] = []
    for item in raw:
        text = " ".join(str(item or "").split()).strip()[:MAX_PRINCIPLE_LEN]
        if text and text not in out:
            out.append(text)
        if len(out) >= MAX_PRINCIPLES:
            break
    return out


def _sanitize_voice_samples(raw) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        user_text = _sanitize_multiline(item.get("user"), MAX_SAMPLE_USER_LEN)
        assistant_text = _sanitize_multiline(item.get("assistant"), MAX_SAMPLE_ASSISTANT_LEN)
        if not assistant_text:
            continue
        out.append({"user": user_text, "assistant": assistant_text})
        if len(out) >= MAX_VOICE_SAMPLES:
            break
    return out


class KernelStore:
    """单用户角色内核存储（`kernel.json`）。"""

    def __init__(self, data_dir: str):
        self.data_dir = os.path.abspath(data_dir)
        self.path = os.path.join(self.data_dir, "kernel.json")
        self.avatar_path = os.path.join(self.data_dir, "avatar.bin")
        self._lock = threading.RLock()
        self.data = self._load()

    def _quarantine(self) -> None:
        if not os.path.exists(self.path):
            return
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = f"{self.path}.corrupt.{stamp}"
        try:
            shutil.move(self.path, backup)
            log.warning("损坏的 kernel.json 已隔离至 %s", backup)
        except OSError as exc:
            log.warning("隔离损坏 kernel.json 失败：%s", exc)

    def _load(self) -> dict:
        if not os.path.exists(self.path):
            return _default_kernel()
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("kernel.json 必须是 JSON 对象")
        except (OSError, ValueError) as exc:
            log.warning("读取 kernel.json 失败，已恢复默认内核：%s", exc)
            self._quarantine()
            return _default_kernel()

        raw_name = raw.get("name")
        name = (
            _sanitize_short(
                raw_name if isinstance(raw_name, str) else DEFAULT_KERNEL["name"],
                MAX_NAME_LEN,
            )
            or DEFAULT_KERNEL["name"]
        )
        call_user = (
            _sanitize_short(raw["call_user"], MAX_CALL_USER_LEN)
            if isinstance(raw.get("call_user"), str)
            else ""
        )
        user_call_me = (
            _sanitize_short(raw["user_call_me"], MAX_USER_CALL_ME_LEN)
            if isinstance(raw.get("user_call_me"), str)
            else ""
        )
        if "core" in raw and isinstance(raw["core"], str):
            core = _sanitize_core(raw["core"])
        else:
            core = _sanitize_core(DEFAULT_KERNEL["core"])
        relationship = (
            _sanitize_multiline(raw["relationship"], MAX_RELATIONSHIP_LEN)
            if isinstance(raw.get("relationship"), str)
            else ""
        )
        principles = _sanitize_principles(raw.get("principles"))
        voice_samples = (
            _sanitize_voice_samples(raw.get("voice_samples"))
            if "voice_samples" in raw
            else []
        )
        greeting = (
            _sanitize_multiline(raw["greeting"], MAX_GREETING_LEN)
            if isinstance(raw.get("greeting"), str)
            else ""
        )
        return {
            "name": name,
            "call_user": call_user,
            "user_call_me": user_call_me,
            "core": core,
            "relationship": relationship,
            "principles": principles,
            "voice_samples": voice_samples,
            "greeting": greeting,
            "custom": bool(raw.get("custom", True)),
            "updated_at": float(raw.get("updated_at") or 0.0),
        }

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "name": self.data["name"],
                "call_user": self.data["call_user"],
                "user_call_me": self.data["user_call_me"],
                "core": self.data["core"],
                "relationship": self.data["relationship"],
                "principles": list(self.data["principles"]),
                "voice_samples": [dict(s) for s in self.data["voice_samples"]],
                "greeting": self.data["greeting"],
                "has_avatar": os.path.isfile(self.avatar_path),
                "updated_at": self.data["updated_at"],
            }

    @property
    def name(self) -> str:
        with self._lock:
            return self.data["name"]

    @property
    def call_user(self) -> str:
        with self._lock:
            return self.data["call_user"]

    @property
    def user_call_me(self) -> str:
        with self._lock:
            return self.data["user_call_me"]

    @property
    def core(self) -> str:
        with self._lock:
            return self.data["core"]

    @property
    def relationship(self) -> str:
        with self._lock:
            return self.data["relationship"]

    @property
    def principles(self) -> list[str]:
        with self._lock:
            return list(self.data["principles"])

    @property
    def voice_samples(self) -> list[dict[str, str]]:
        with self._lock:
            return [dict(s) for s in self.data["voice_samples"]]

    @property
    def greeting(self) -> str:
        with self._lock:
            return self.data["greeting"]

    def update(
        self,
        *,
        name: str | None = None,
        call_user: str | None = None,
        user_call_me: str | None = None,
        core: str | None = None,
        relationship: str | None = None,
        principles: list[str] | None = None,
        voice_samples: list[dict[str, str]] | None = None,
        greeting: str | None = None,
    ) -> dict:
        with self._lock:
            candidate = {
                **self.data,
                "principles": list(self.data["principles"]),
                "voice_samples": [dict(s) for s in self.data["voice_samples"]],
            }
            if name is not None:
                clean_name = _sanitize_short(name, MAX_NAME_LEN)
                if not clean_name:
                    raise ValueError("名字不能为空")
                candidate["name"] = clean_name
            if call_user is not None:
                candidate["call_user"] = _sanitize_short(call_user, MAX_CALL_USER_LEN)
            if user_call_me is not None:
                candidate["user_call_me"] = _sanitize_short(user_call_me, MAX_USER_CALL_ME_LEN)
            if core is not None:
                candidate["core"] = _sanitize_core(core)
            if relationship is not None:
                candidate["relationship"] = _sanitize_multiline(relationship, MAX_RELATIONSHIP_LEN)
            if principles is not None:
                candidate["principles"] = _sanitize_principles(principles)
            if voice_samples is not None:
                candidate["voice_samples"] = _sanitize_voice_samples(voice_samples)
            if greeting is not None:
                candidate["greeting"] = _sanitize_multiline(greeting, MAX_GREETING_LEN)
            candidate["custom"] = True
            candidate["updated_at"] = time.time()
            os.makedirs(self.data_dir, exist_ok=True)
            write_json_atomic(self.path, candidate)
            self.data = candidate
            return self.snapshot()

    def save_avatar(self, raw_bytes: bytes) -> None:
        if not raw_bytes or len(raw_bytes) > MAX_AVATAR_BYTES:
            raise ValueError(f"头像文件需小于 {MAX_AVATAR_BYTES // (1024 * 1024)}MB 且不能为空")
        with self._lock:
            os.makedirs(self.data_dir, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".avatar.bin.", suffix=".tmp", dir=self.data_dir)
            try:
                with os.fdopen(fd, "wb") as f:
                    fd = -1
                    f.write(raw_bytes)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self.avatar_path)
            except Exception:
                if fd >= 0:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise

    def read_avatar(self) -> bytes | None:
        with self._lock:
            if not os.path.isfile(self.avatar_path):
                return None
            try:
                with open(self.avatar_path, "rb") as f:
                    return f.read()
            except OSError:
                return None
