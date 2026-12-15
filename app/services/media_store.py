# -*- coding: utf-8 -*-
"""单用户临时媒体附件存储（图片 / 短视频），带大小上限与 TTL 自动清理。

隐私边界：上传的图片与视频只存放在独立临时目录，绝不写入 memory_v2.db 或 feedback.jsonl。
"""

from __future__ import annotations

import os
import threading
import time
import uuid

from app import config
from app.log import get

log = get("media_store")

IMAGE_MIMES = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}

VIDEO_MIMES = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
    "video/x-matroska": ".mkv",
}

EXT_TO_KIND_MIME: dict[str, tuple[str, str]] = {
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".png": ("image", "image/png"),
    ".webp": ("image", "image/webp"),
    ".gif": ("image", "image/gif"),
    ".mp4": ("video", "video/mp4"),
    ".webm": ("video", "video/webm"),
    ".mov": ("video", "video/quicktime"),
    ".mkv": ("video", "video/x-matroska"),
}


def _sanitize_filename(filename: str) -> str:
    raw = os.path.basename(str(filename or "upload"))
    cleaned = "".join(
        ch for ch in raw
        if ord(ch) >= 32 and ord(ch) != 127 and ch not in ("\r", "\n", "[", "]")
    )
    cleaned = " ".join(cleaned.split()).strip()[:120]
    return cleaned or "upload"


def _matches_magic(mime: str, data: bytes) -> bool:
    if mime in ("image/jpeg", "image/jpg"):
        return data.startswith(b"\xff\xd8\xff")
    if mime == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if mime == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if mime == "image/gif":
        return data.startswith((b"GIF87a", b"GIF89a"))
    if mime in ("video/mp4", "video/quicktime"):
        return b"ftyp" in data[:16]
    if mime in ("video/webm", "video/x-matroska"):
        return data.startswith(b"\x1a\x45\xdf\xa3")
    return False


def _try_unlink(path: str) -> bool:
    try:
        os.unlink(path)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


class MediaStore:
    def __init__(
        self,
        data_dir: str,
        *,
        ttl_sec: int | None = None,
        max_mb: int | None = None,
        max_items: int = 20,
        max_total_bytes: int | None = None,
    ):
        self.root = os.path.join(os.path.abspath(data_dir), "_tmp_media")
        self.ttl_sec = max(60, int(ttl_sec or config.MEDIA_TTL_SEC))
        self.max_bytes = max(1, int(max_mb or config.MEDIA_MAX_MB)) * 1024 * 1024
        self.image_max_bytes = min(self.max_bytes, int(getattr(config, "MAX_IMAGE_BYTES", 10 * 1024 * 1024)))
        self.max_items = max(1, int(max_items or 20))
        self.max_total_bytes = max(self.max_bytes, int(max_total_bytes or (self.max_bytes * 4)))
        self._lock = threading.RLock()
        self._items: dict[str, dict] = {}
        self.cleanup_expired()

    def _evict_for_capacity(self, incoming_bytes: int) -> None:
        with self._lock:
            ordered = sorted(
                list(self._items.items()),
                key=lambda kv: float(kv[1].get("created_at") or 0),
            )
            total_bytes = sum(int(it.get("size") or 0) for it in self._items.values())
            for mid, item in ordered:
                if len(self._items) < self.max_items and (total_bytes + incoming_bytes) <= self.max_total_bytes:
                    break
                if _try_unlink(item["path"]):
                    self._items.pop(mid, None)
                    total_bytes -= int(item.get("size") or 0)

    def save(self, filename: str, content_type: str, data: bytes) -> dict:
        if not data:
            raise ValueError("上传文件为空")

        clean_name = _sanitize_filename(filename)
        ext = os.path.splitext(clean_name)[1].lower()
        ct = str(content_type or "").split(";", 1)[0].strip().lower()

        if ct in IMAGE_MIMES:
            kind, mime, suffix = "image", ct, IMAGE_MIMES[ct]
        elif ct in VIDEO_MIMES:
            kind, mime, suffix = "video", ct, VIDEO_MIMES[ct]
        elif ext in EXT_TO_KIND_MIME:
            kind, mime = EXT_TO_KIND_MIME[ext]
            suffix = ext
        else:
            raise ValueError("仅支持常见图片（jpg/png/webp/gif）与短视频（mp4/webm/mov/mkv）格式")

        cap = self.image_max_bytes if kind == "image" else self.max_bytes
        if len(data) > cap:
            label = "图片" if kind == "image" else "视频"
            raise ValueError(f"{label}大小超过上限（{max(1, cap // (1024 * 1024))} MB）")

        if not _matches_magic(mime, data):
            raise ValueError("文件内容与声明的媒体格式不匹配或已损坏")

        self.cleanup_expired()
        self._evict_for_capacity(len(data))
        os.makedirs(self.root, exist_ok=True)
        media_id = f"{'img' if kind == 'image' else 'vid'}_{uuid.uuid4().hex[:12]}"
        path = os.path.join(self.root, f"{media_id}{suffix}")
        with open(path, "wb") as f:
            f.write(data)

        record = {
            "id": media_id,
            "kind": kind,
            "mime": mime,
            "filename": clean_name,
            "size": len(data),
            "path": path,
            "created_at": time.time(),
        }
        with self._lock:
            self._items[media_id] = record
        return {k: v for k, v in record.items() if k != "path"}

    def get(self, media_id: str) -> dict | None:
        self.cleanup_expired()
        with self._lock:
            item = self._items.get(str(media_id or "").strip())
            if not item:
                return None
            if not os.path.isfile(item["path"]):
                self._items.pop(item["id"], None)
                return None
            return dict(item)

    def format_attachment_note(self, media_ids: list[str]) -> str:
        """为本次用户消息生成极简附件索引，供模型按需调用 view_image / watch_video。"""
        lines: list[str] = []
        for mid in media_ids or ():
            item = self.get(mid)
            if not item:
                continue
            label = "图片" if item["kind"] == "image" else "短视频"
            size_kb = max(1, round(item["size"] / 1024))
            lines.append(f"[附件{label} media_id={item['id']} 文件名={item['filename']} 大小={size_kb}KB]")
        return "\n".join(lines)

    def cleanup_expired(self) -> int:
        now = time.time()
        removed = 0
        with self._lock:
            expired_ids = [
                mid for mid, item in self._items.items()
                if now - float(item.get("created_at") or 0) > self.ttl_sec
            ]
            for mid in expired_ids:
                item = self._items.get(mid)
                if item and _try_unlink(item["path"]):
                    self._items.pop(mid, None)
                    removed += 1

            if os.path.isdir(self.root):
                tracked_paths = {os.path.abspath(it["path"]) for it in self._items.values()}
                try:
                    entries = list(os.scandir(self.root))
                except OSError:
                    entries = []
                for entry in entries:
                    try:
                        if not entry.is_file():
                            continue
                        abs_path = os.path.abspath(entry.path)
                        if abs_path in tracked_paths:
                            continue
                        if now - entry.stat().st_mtime > self.ttl_sec:
                            if _try_unlink(abs_path):
                                removed += 1
                    except OSError:
                        continue
        return removed

    def close(self) -> None:
        with self._lock:
            for mid, item in list(self._items.items()):
                if _try_unlink(item["path"]):
                    self._items.pop(mid, None)
