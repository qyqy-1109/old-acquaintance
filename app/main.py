"""旧识 V2 应用装配根：极薄 FastAPI 入口，零业务逻辑、零主动心跳。"""

from __future__ import annotations

import json
import math
import os
import struct
import zlib
from contextlib import asynccontextmanager
from functools import lru_cache

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app import config
from app.controllers.auth_controller import router as auth_router
from app.controllers.chat_controller import router as chat_router
from app.controllers.export_controller import router as export_router
from app.controllers.media_controller import router as media_router
from app.controllers.search_controller import router as search_router
from app.controllers.session_controller import router as session_router
from app.controllers.settings_controller import router as settings_router
from app.log import get
from app.services import layer_health

log = get("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.services import registry, worker

    app.state.registry = registry
    app.state.service = registry.get("")
    if app.state.service.sync_note:
        log.info(app.state.service.sync_note)
    yield
    if not worker.flush(timeout=60):
        log.warning("后台队列 60s 内未清空，仍有 %d 件未完成", worker.pending())
    registry.close_all()


app = FastAPI(title="旧识", description="极简内核 + 按需感官工具的本地对话助手", lifespan=lifespan)


class HoldUserServiceMiddleware:
    """Retain the user's service through the response body and background tasks."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        from app.services import auth, registry

        path = scope.get("path", "")
        if (scope["type"] != "http"
                or not path.startswith("/api/")
                or path in ("/api/healthz", "/api/health", "/api/users")
                or path.startswith("/api/users/")
                or path.startswith("/api/auth/")
                or path.startswith("/api/settings")):
            return await self.app(scope, receive, send)
        request = Request(scope)
        token = auth.bearer_token(request.headers)
        authorization = (request.headers.get("Authorization") or "").strip().lower()
        if not token and (authorization == "bearer" or authorization.startswith("bearer ")):
            return await self.app(scope, receive, send)

        uid = ""
        if token:
            uid = auth.resolve(token) or ""
            if not uid:
                return await self.app(scope, receive, send)
        elif not auth.required():
            try:
                uid = auth.nickname_uid(request.headers)
            except (UnicodeDecodeError, ValueError):
                return await self.app(scope, receive, send)
        else:
            return await self.app(scope, receive, send)

        held_uid = registry.acquire(uid)
        try:
            request.state.uid = uid
            request.state.uid_resolved = True
            await self.app(scope, receive, send)
        finally:
            registry.release(held_uid)


app.add_middleware(HoldUserServiceMiddleware)


@app.middleware("http")
async def _revalidate_static(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


app.include_router(chat_router)
app.include_router(auth_router)
app.include_router(settings_router)
app.include_router(session_router)
app.include_router(export_router)
app.include_router(search_router)
app.include_router(media_router)
app.mount("/static", StaticFiles(directory=config.VIEW_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(
        os.path.join(config.VIEW_DIR, "index.html"),
        headers={"Cache-Control": "no-store, must-revalidate"},
    )


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<defs>'
        '<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#3a8c7a"/>'
        '<stop offset="100%" stop-color="#58ac96"/>'
        '</linearGradient>'
        '<radialGradient id="sun" cx="50%" cy="42%" r="48%">'
        '<stop offset="0%" stop-color="#fff4d6"/>'
        '<stop offset="55%" stop-color="#f7c87e"/>'
        '<stop offset="100%" stop-color="#e5954a" stop-opacity="0"/>'
        '</radialGradient>'
        '</defs>'
        '<rect x="3" y="3" width="58" height="58" rx="16" fill="url(#bg)"/>'
        '<rect x="4" y="4" width="56" height="56" rx="15" fill="none" stroke="#ffffff" stroke-opacity="0.28" stroke-width="1.5"/>'
        '<circle cx="32" cy="30" r="18" fill="url(#sun)"/>'
        '<circle cx="32" cy="27" r="6.5" fill="#fff7e2"/>'
        '<path d="M15 17.5 L26.5 22 L26.5 44.5 L15 48.5 Z" fill="#fffcf5" fill-opacity="0.94"/>'
        '<path d="M49 17.5 L37.5 22 L37.5 44.5 L49 48.5 Z" fill="#fffcf5" fill-opacity="0.94"/>'
        '</svg>'
    )
    return Response(svg, media_type="image/svg+xml", headers={"Cache-Control": "no-cache"})


_PWA_MANIFEST_BYTES = json.dumps(
    {
        "name": "旧识",
        "short_name": "旧识",
        "description": "晴日青釉 · 温暖亲密的日常陪伴",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait-primary",
        "background_color": "#faf7f0",
        "theme_color": "#faf7f0",
        "icons": [
            {"src": "/apple-touch-icon.png", "sizes": "180x180", "type": "image/png", "purpose": "any"},
            {"src": "/favicon.ico?v=2", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
        ],
    },
    ensure_ascii=False,
).encode("utf-8")


@lru_cache(maxsize=1)
def _build_apple_touch_icon_png(size: int = 180) -> bytes:
    """纯标准库生成 180x180 Plan E 晴日青釉开窗 PNG 图标（全铺底适配 iOS 圆角裁切）。"""
    px = 64.0 / size
    cos_top = 11.5 / math.hypot(11.5, 4.5)
    cos_bot = 11.5 / math.hypot(11.5, 4.0)
    raw = bytearray()

    for y in range(size):
        raw.append(0)  # PNG filter type 0 (None)
        v = (y + 0.5) / size
        sy = v * 64.0
        dy_glow = sy - 27.5
        dy_core = sy - 27.0
        for x in range(size):
            u = (x + 0.5) / size
            sx = u * 64.0

            # 1. 青釉对角渐变底 (#3a8c7a -> #58ac96)
            t_bg = 0.5 * (u + v)
            r = 58.0 + 30.0 * t_bg
            g = 140.0 + 32.0 * t_bg
            b = 122.0 + 28.0 * t_bg

            # 2. 中心暖阳径向光晕 (#fff4d6 -> #f7c87e -> #e5954a 透明)
            dx_sun = sx - 32.0
            d_glow = math.hypot(dx_sun, dy_glow) / 18.0
            if d_glow < 1.0:
                if d_glow <= 0.55:
                    k = d_glow / 0.55
                    sr = 255.0 + (247.0 - 255.0) * k
                    sg = 244.0 + (200.0 - 244.0) * k
                    sb = 214.0 + (126.0 - 214.0) * k
                    sa = 1.0
                else:
                    k = (d_glow - 0.55) / 0.45
                    sr = 247.0 + (229.0 - 247.0) * k
                    sg = 200.0 + (149.0 - 200.0) * k
                    sb = 126.0 + (74.0 - 126.0) * k
                    sa = 1.0 - k
                inv = 1.0 - sa
                r = sr * sa + r * inv
                g = sg * sa + g * inv
                b = sb * sa + b * inv

            # 3. 暖阳内核 (#fff7e2, r=6.5)
            d_core = math.hypot(dx_sun, dy_core)
            if d_core < 6.5 + px:
                ca = max(0.0, min(1.0, (6.5 + 0.5 * px - d_core) / px))
                inv = 1.0 - ca
                r = 255.0 * ca + r * inv
                g = 247.0 * ca + g * inv
                b = 226.0 * ca + b * inv

            # 4. 左右白色微开窗扇 (#fffcf5, opacity=0.94, 抗锯齿)
            mx = abs(dx_sun)
            if 5.5 - px <= mx <= 17.0 + px and 17.5 - px <= sy <= 48.5 + px:
                t_m = (17.0 - mx) / 11.5
                y_top = 17.5 + 4.5 * t_m
                y_bot = 48.5 - 4.0 * t_m
                dist = min(
                    mx - 5.5,
                    17.0 - mx,
                    (sy - y_top) * cos_top,
                    (y_bot - sy) * cos_bot,
                )
                if dist > -0.5 * px:
                    cov = max(0.0, min(1.0, (dist + 0.5 * px) / px))
                    wa = 0.94 * cov
                    inv = 1.0 - wa
                    r = 255.0 * wa + r * inv
                    g = 252.0 * wa + g * inv
                    b = 245.0 * wa + b * inv

            raw.append(int(max(0.0, min(255.0, round(r)))))
            raw.append(int(max(0.0, min(255.0, round(g)))))
            raw.append(int(max(0.0, min(255.0, round(b)))))

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=9)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest_webmanifest():
    return Response(
        _PWA_MANIFEST_BYTES,
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/apple-touch-icon.png", include_in_schema=False)
def apple_touch_icon():
    return Response(
        _build_apple_touch_icon_png(),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/health", tags=["chat"])
def health() -> dict:
    return {"ok": True, "model": config.MODEL, "layers": layer_health.aggregate()}
