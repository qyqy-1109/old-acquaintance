"""旧识 V2 应用装配根：极薄 FastAPI 入口，零业务逻辑、零主动心跳。"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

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


@app.get("/api/health", tags=["chat"])
def health() -> dict:
    return {"ok": True, "model": config.MODEL, "layers": layer_health.aggregate()}
