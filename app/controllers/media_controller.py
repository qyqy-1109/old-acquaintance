# -*- coding: utf-8 -*-
"""图片与短视频临时上传路由（供 view_image / watch_video 按需工具消费）。"""

from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from app import config
from app.controllers.deps import read_upload_limited, same_origin, svc

router = APIRouter(prefix="/api/media", tags=["media"])


@router.post("/upload")
async def upload_media(request: Request, file: UploadFile = File(...)) -> dict:
    same_origin(request)
    service = svc(request)
    raw = await read_upload_limited(file, config.MEDIA_MAX_MB * 1024 * 1024)
    try:
        item = service.media.save(file.filename or "upload", file.content_type or "", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"item": item}
