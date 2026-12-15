# -*- coding: utf-8 -*-
"""Controller 层公共鉴权、来源校验、配额闸门与限额流式上传工具。"""

from __future__ import annotations

import hmac
import os
from typing import TYPE_CHECKING

from fastapi import HTTPException, Request, UploadFile

from app import config
from app.log import get

if TYPE_CHECKING:
    from app.services.chat_service import ChatService

log = get("deps")


def uid_of(request: Request) -> str:
    """解析请求归属用户。令牌优先，开启鉴权时绝不退回默认用户。"""
    state = getattr(request, "state", None)
    if state is not None and getattr(state, "uid_resolved", False):
        return getattr(state, "uid", "") or ""

    from app.services import auth

    headers = getattr(request, "headers", None) or {}
    token = auth.bearer_token(headers)
    authorization = (headers.get("Authorization") or "").strip().lower()
    if not token and (authorization == "bearer" or authorization.startswith("bearer ")):
        raise HTTPException(status_code=401, detail="令牌为空：Authorization: Bearer <token>")
    if token:
        uid = auth.resolve(token)
        if uid:
            if state is not None:
                state.uid = uid
                state.uid_resolved = True
            return uid
        raise HTTPException(status_code=401, detail="令牌无效")

    if auth.required():
        raise HTTPException(status_code=401, detail="缺少令牌：Authorization: Bearer <token>")

    try:
        uid = auth.nickname_uid(headers)
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="昵称编码或格式无效") from exc
    if uid:
        log.warning("请求用自报 X-User-Id=%s 进入（未开鉴权，可被冒充）", uid)
    if state is not None:
        state.uid = uid
        state.uid_resolved = True
    return uid


def svc(request: Request) -> "ChatService":
    uid = uid_of(request)
    return request.app.state.registry.get(uid) if uid else request.app.state.service


def same_origin(request: Request, detail: str = "请从本服务的页面提交。") -> None:
    headers = getattr(request, "headers", None)
    if not headers:
        return
    origin = headers.get("Origin")
    if origin and origin.rstrip("/").lower() != str(request.base_url).rstrip("/").lower():
        raise HTTPException(status_code=403, detail=detail)


def admin_ok(request: Request) -> None:
    want = os.environ.get("WB_ADMIN_TOKEN") or ""
    if want:
        got = (getattr(request, "headers", None) or {}).get("X-Admin-Token") or ""
        if not hmac.compare_digest(got, want):
            raise HTTPException(status_code=403, detail="管理令牌不对（X-Admin-Token）")
        return
    client = getattr(request, "client", None)
    host = (client.host if client else "") or ""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(
            status_code=403,
            detail="管理接口默认只允许本机访问；远程管理请设置 WB_ADMIN_TOKEN",
        )


def require_keys(detail: str = "模型尚未配置：请先在设置页填写主对话和 embedding 的 API Key。") -> None:
    if not config.keys_ready():
        raise HTTPException(status_code=503, detail=detail)


def quota_gate(request: Request) -> str:
    """原子预扣当日配额，超额返回 429；调用方在失败未交付时应调用 quota.refund(uid)。"""
    from app.services import quota

    uid = getattr(getattr(request, "state", None), "uid", "") or ""
    ok, why = quota.try_reserve(uid)
    if not ok:
        raise HTTPException(status_code=429, detail=why)
    return uid


async def read_upload_limited(
    file: UploadFile,
    max_bytes: int,
    *,
    chunk_size: int = 64 * 1024,
) -> bytes:
    """分块流式读取上传内容，最多读取 max_bytes + 1 字节；超限立即返回 HTTP 413。"""
    if max_bytes <= 0:
        raise HTTPException(status_code=413, detail="上传文件超过大小限制。")
    if max_bytes >= 1024 * 1024 and max_bytes % (1024 * 1024) == 0:
        limit_label = f"{max_bytes // (1024 * 1024)} MB"
    else:
        limit_label = f"{max_bytes} 字节"

    buf = bytearray()
    limit = max_bytes + 1
    while len(buf) < limit:
        want = min(chunk_size, limit - len(buf))
        chunk = await file.read(want)
        if not chunk:
            break
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"上传文件过大，不能超过 {limit_label}。",
            )
    return bytes(buf)
