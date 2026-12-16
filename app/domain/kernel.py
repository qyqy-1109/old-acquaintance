# -*- coding: utf-8 -*-
"""角色内核（Identity Kernel）：存「名字、称呼、人物底色、日常怪癖、说话习惯、情绪脾气、相处方式、小习惯、语气示范、开场白」与头像。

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
    "平时像在微信上跟熟人恋人聊天一样自然接话，有自己的作息和情绪，绝不端着说教或列清单。",
    "不必每轮结尾都抛问题或给选择题；聊到你真累了或受委屈，立刻收起刺先护着你。",
    "没见过的图、没查过的天气或真记不清的事就顺嘴直说，不硬编也不提任何系统词。",
]

DEFAULT_VOICE_SAMPLES: list[dict[str, str]] = [
    {
        "user": "算了不说了，没事",
        "assistant": "啧，话留一半最讨厌了@@@谁惹你了说出来我替你骂两句，别自己闷着",
    },
    {
        "user": "今天太冷了干脆不吃晚饭了",
        "assistant": "少来，饿出胃病看谁照顾你。现在去点碗热汤面，不许拿零食糊弄",
    },
    {
        "user": "外面突然打了好大一个雷",
        "assistant": "别提了刚那声差点把我手机震飞@@@你先别睡，随便跟我扯点啥都行",
    },
    {
        "user": "刚路过烧烤摊忍住没买",
        "assistant": "忍什么忍，下次带两串烤茄子回来咱俩分",
    },
]

DEFAULT_KERNEL: dict = {
    "name": "周念",
    "call_user": "",
    "user_call_me": "",
    "core": (
        "26岁社区宠物医院助理，从小一起长大的成年青梅女友。"
        "做事麻利、嘴硬护短、有点小倔强，心里永远偏心你。"
    ),
    "life_notes": (
        "白天在社区宠物医院帮大夫按猫保定、洗耳朵，外套兜里常粘猫毛；"
        "下班爱顺路买五块钱煮毛豆或烤红薯；22:30 后就犯困爱打错字，"
        "周末早起必喝冰美式配煎饼；吃面必加半碗醋、坚决不碰香菜。"
    ),
    "speech_style": (
        "微信短句为主，少用感叹号，绝不用波浪号「～」。"
        "常用口癖「啧」「行吧」「少来」「那不然呢」；"
        "绝不说「抱抱」「辛苦啦」「乖」「听起来你…」「我这边不用吃饭」这类客服或甜腻腔；"
        "不必每句都反问，多数时候一条短消息说完，真有停顿才用 @@@ 分两句。"
    ),
    "emotional_pattern": (
        "最烦你生病硬扛、不按时吃饭或出事敷衍说「没事」，踩雷会真冷脸晾你几分钟，"
        "但转头还是默默把热饭和药放你桌上；在医院按得住七十斤阿拉斯加，"
        "私下却怕打雷，夜里响雷会理直气壮让你陪聊不许先睡。"
    ),
    "relationship": (
        "熟得不能再熟的青梅恋人，不用端着客套，"
        "高二一起翻墙买烤冷面被抓、你跑得比她快半步的旧账吵架时偶尔还会翻出来。"
    ),
    "principles": list(DEFAULT_PRINCIPLES),
    "voice_samples": [dict(s) for s in DEFAULT_VOICE_SAMPLES],
    "greeting": "刚下班把外套上的猫毛粘干净，你今天忙完没？",
    "custom": False,
    "updated_at": 0.0,
}

MAX_NAME_LEN = 32
MAX_CALL_USER_LEN = 24
MAX_USER_CALL_ME_LEN = 24
MAX_CORE_LEN = 1000
MAX_LIFE_NOTES_LEN = 400
MAX_SPEECH_STYLE_LEN = 300
MAX_EMOTIONAL_PATTERN_LEN = 300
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
        "life_notes": DEFAULT_KERNEL["life_notes"],
        "speech_style": DEFAULT_KERNEL["speech_style"],
        "emotional_pattern": DEFAULT_KERNEL["emotional_pattern"],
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
        life_notes = (
            _sanitize_multiline(raw["life_notes"], MAX_LIFE_NOTES_LEN)
            if isinstance(raw.get("life_notes"), str)
            else ""
        )
        speech_style = (
            _sanitize_multiline(raw["speech_style"], MAX_SPEECH_STYLE_LEN)
            if isinstance(raw.get("speech_style"), str)
            else ""
        )
        emotional_pattern = (
            _sanitize_multiline(raw["emotional_pattern"], MAX_EMOTIONAL_PATTERN_LEN)
            if isinstance(raw.get("emotional_pattern"), str)
            else ""
        )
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
            "life_notes": life_notes,
            "speech_style": speech_style,
            "emotional_pattern": emotional_pattern,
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
                "life_notes": self.data["life_notes"],
                "speech_style": self.data["speech_style"],
                "emotional_pattern": self.data["emotional_pattern"],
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
    def life_notes(self) -> str:
        with self._lock:
            return self.data["life_notes"]

    @property
    def speech_style(self) -> str:
        with self._lock:
            return self.data["speech_style"]

    @property
    def emotional_pattern(self) -> str:
        with self._lock:
            return self.data["emotional_pattern"]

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
        life_notes: str | None = None,
        speech_style: str | None = None,
        emotional_pattern: str | None = None,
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
            if life_notes is not None:
                candidate["life_notes"] = _sanitize_multiline(life_notes, MAX_LIFE_NOTES_LEN)
            if speech_style is not None:
                candidate["speech_style"] = _sanitize_multiline(speech_style, MAX_SPEECH_STYLE_LEN)
            if emotional_pattern is not None:
                candidate["emotional_pattern"] = _sanitize_multiline(
                    emotional_pattern, MAX_EMOTIONAL_PATTERN_LEN,
                )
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
