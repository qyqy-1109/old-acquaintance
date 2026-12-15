# -*- coding: utf-8 -*-
"""Download a consistent V2 backup of the current user's data."""

from __future__ import annotations

import io
import os
import tempfile
import time
import zipfile

from fastapi import APIRouter, Request
from fastapi.responses import Response

from app import config
from app.controllers.deps import svc

router = APIRouter(prefix="/api/export", tags=["export"])

_FILES = (
    "kernel.json",
    "avatar.bin",
    "feedback.jsonl",
)


@router.get("")
def export_all(request: Request) -> Response:
    service = svc(request)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        tmp.close()
        try:
            service.db.backup_to(tmp.name)
            archive.write(tmp.name, config.MEMORY_DB_NAME)
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass

        for name in _FILES:
            path = os.path.join(service.data_dir, name)
            if os.path.isfile(path):
                archive.write(path, name)

        archive.writestr(
            "README.txt",
            "旧识 V2 用户数据导出\n"
            f"用户：{service.user_id or '(默认用户)'}\n"
            f"导出时间：{time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"包含：{config.MEMORY_DB_NAME}（会话/记忆/世界书/未完话头）、kernel.json、头像、反馈留证。\n"
            "不包含：账号密码库、API Key 设置、临时上传媒体。\n",
        )

    return Response(
        buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="old-acquaintance-export.zip"',
            "Cache-Control": "no-store",
        },
    )
