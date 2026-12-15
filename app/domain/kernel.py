# -*- coding: utf-8 -*-
"""极简内核（Identity Kernel）：只存「名字、短底色、极少原理」与头像路径。

彻底清零五维剧本、自动演化、候选池与角色卡导入。内核由人手工维护，对模型只读。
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
    "以当前物理时间为准，不编造未查证的实时信息或过去事实。",
    "需要查天气、地点、视频或共同记忆时按需调用工具，没查到就直说。",
    "自然对话、保留留白，不汇报记忆机制，不刻意表演关心。",
]

DEFAULT_KERNEL: dict = {
    "name": "旧识",
    "core": "自然、真诚、克制地聊天。有自己的判断，不端着也不套模板。",
    "principles": list(DEFAULT_PRINCIPLES),
    "custom": False,
    "updated_at": 0.0,
}

MAX_NAME_LEN = 32
MAX_CORE_LEN = 300
MAX_PRINCIPLES = 5
MAX_PRINCIPLE_LEN = 80


def _sanitize_core(raw) -> str:
    text = str(raw if raw is not None else "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:MAX_CORE_LEN]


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


class KernelStore:
    """单用户极简内核存储（`kernel.json`）。"""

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
            return dict(DEFAULT_KERNEL, principles=list(DEFAULT_PRINCIPLES))
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("kernel.json 必须是 JSON 对象")
        except (OSError, ValueError) as exc:
            log.warning("读取 kernel.json 失败，已恢复默认内核：%s", exc)
            self._quarantine()
            return dict(DEFAULT_KERNEL, principles=list(DEFAULT_PRINCIPLES))

        raw_name = raw.get("name")
        name = (
            " ".join(str(raw_name if isinstance(raw_name, str) else DEFAULT_KERNEL["name"]).split()).strip()[:MAX_NAME_LEN]
            or DEFAULT_KERNEL["name"]
        )
        if "core" in raw and isinstance(raw["core"], str):
            core = _sanitize_core(raw["core"])
        else:
            core = _sanitize_core(DEFAULT_KERNEL["core"])
        principles = _sanitize_principles(raw.get("principles"))
        return {
            "name": name,
            "core": core,
            "principles": principles,
            "custom": bool(raw.get("custom", True)),
            "updated_at": float(raw.get("updated_at") or 0.0),
        }

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "name": self.data["name"],
                "core": self.data["core"],
                "principles": list(self.data["principles"]),
                "has_avatar": os.path.isfile(self.avatar_path),
                "updated_at": self.data["updated_at"],
            }

    @property
    def name(self) -> str:
        with self._lock:
            return self.data["name"]

    @property
    def core(self) -> str:
        with self._lock:
            return self.data["core"]

    @property
    def principles(self) -> list[str]:
        with self._lock:
            return list(self.data["principles"])

    def update(self, *, name: str | None = None, core: str | None = None,
               principles: list[str] | None = None) -> dict:
        with self._lock:
            candidate = dict(self.data, principles=list(self.data["principles"]))
            if name is not None:
                clean_name = " ".join(str(name).split()).strip()[:MAX_NAME_LEN]
                if not clean_name:
                    raise ValueError("名字不能为空")
                candidate["name"] = clean_name
            if core is not None:
                candidate["core"] = _sanitize_core(core)
            if principles is not None:
                candidate["principles"] = _sanitize_principles(principles)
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
