# -*- coding: utf-8 -*-
"""对话、内核、世界书、记忆与未完话头的 HTTP / SSE 路由（V2 极简薄适配层）。"""

from __future__ import annotations

import base64
import inspect
import json
import os
import shutil
import time

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse

from app import config
from app.controllers.deps import (
    admin_ok as _admin_ok,
    quota_gate as _quota_gate,
    read_upload_limited,
    require_keys as _require_keys,
    same_origin as _same_origin,
    svc,
    uid_of as uid_of,
)
from app.controllers.schema import (
    ChatIn,
    CommandIn,
    KernelIn,
    KernelParseIn,
    LoopIn,
    MemoryIn,
    WorldIn,
)
from app.log import get
from app.services import layer_health
from app.services.chat_service import EmptyReply, try_parse_character_card_json
from app.utils.bubbles import MARK

router = APIRouter(prefix="/api", tags=["chat"])
log = get("chat")
_DEFAULT_ATTACH_PROMPT = "帮我看看这个附件"


def _open_stream_turn(
    service: object,
    messages: list[dict],
    *,
    client_location: dict | None,
    allowed_tools: set[str] | None,
    session_id: str | None,
):
    stream_fn = getattr(service, "stream_turn")
    stream_kw: dict[str, object] = {"client_location": client_location}
    try:
        params = inspect.signature(stream_fn).parameters
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    except (TypeError, ValueError):
        params, has_var_kw = {}, True
    if allowed_tools is not None and (has_var_kw or "allowed_tools" in params):
        stream_kw["allowed_tools"] = allowed_tools
    if session_id is not None and (has_var_kw or "session_id" in params):
        stream_kw["session_id"] = session_id
    return stream_fn(messages, **stream_kw)


# ==================== 健康检查与用户管理 ====================
@router.get("/healthz")
def healthz(request: Request) -> dict:
    from app.services import auth, registry

    try:
        service = getattr(getattr(request, "app", None), "state", None)
        service = getattr(service, "service", None)
        if service is not None:
            service.layer_snapshot()
    except Exception:
        pass

    return {
        "ok": True,
        "service": "旧识",
        "version": "2.1",
        "data_dir_writable": os.access(config.DATA_DIR, os.W_OK),
        "user_instances": registry.count(),
        "auth_required": auth.required(),
        "password_login": True,
        "account_setup_required": not auth.has_accounts(),
        "legacy_data_available": auth.data_available(config.DATA_DIR),
        "nickname_encoding": "percent-encoded",
        "keys_ready": config.keys_ready(),
        "keys": config.keys_status(),
        "first_run": (not config.keys_ready()) or (not auth.has_accounts()),
        "layers": layer_health.aggregate(),
    }


@router.get("/users")
def list_users(request: Request) -> dict:
    _admin_ok(request)
    from app.services import auth, registry

    return {"users": auth.list_uids(), "cached_instances": registry.count(), "data_dir": config.DATA_DIR}


@router.post("/users")
def create_user(request: Request) -> dict:
    _same_origin(request)
    _admin_ok(request)
    from app.services import auth

    uid = (request.query_params.get("uid") or "").strip()
    if not uid:
        raise HTTPException(status_code=400, detail="用法：POST /api/users?uid=<名字>")
    try:
        token = auth.issue(uid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"uid": uid, "token": token,
            "note": "令牌只显示这一次；之后请求带 Authorization: Bearer <token>"}


@router.delete("/users/{uid}")
def delete_user(uid: str, request: Request) -> dict:
    _same_origin(request)
    _admin_ok(request)
    from app.services import auth, registry

    uid = (uid or "").strip()
    if not uid:
        raise HTTPException(status_code=400, detail="缺少 uid")
    try:
        with registry.exclusive(uid) as storage_uid:
            if not storage_uid:
                raise HTTPException(status_code=409, detail="此账号关联原有记忆，不能通过普通删号删除。")
            if not registry.drop(uid):
                raise HTTPException(status_code=409, detail="此账号正在使用，请稍后重试。")
            revoked = auth.revoke_all(uid)
            d = config.user_data_dir(storage_uid)
            shutil.rmtree(d, ignore_errors=True)
            left = os.listdir(d) if os.path.isdir(d) else []
            if left:
                raise HTTPException(
                    status_code=500,
                    detail=f"用户数据没删干净（残留 {len(left)} 项）：{d}；令牌已吊销",
                )
            auth.delete_account(uid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except registry.ServiceBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"uid": uid, "revoked_tokens": revoked, "data_dir_removed": True}


# ==================== 状态与对话 ====================
@router.get("/state")
def state(request: Request) -> dict:
    return svc(request).state()


@router.post("/chat")
def chat(body: ChatIn, request: Request) -> dict:
    from app.services import quota, worker

    _same_origin(request)
    service = svc(request)
    _require_keys()
    if not body.message and not body.attachments:
        raise HTTPException(status_code=400, detail="消息内容和附件不能同时为空")
    uid = _quota_gate(request)
    user_text = body.message or _DEFAULT_ATTACH_PROMPT
    loc = body.location.model_dump() if body.location else None
    sid = getattr(getattr(service, "store", None), "session", None)
    try:
        out = service.chat(
            user_text,
            multi_message=True,
            attachments=body.attachments,
            client_location=loc,
            session_id=sid,
            run_background=False,
        )
    except EmptyReply as exc:
        quota.refund(uid)
        raise HTTPException(status_code=502, detail="回复生成失败，请稍后重试；本轮未保存。") from exc
    except Exception:
        quota.refund(uid)
        raise
    req_uid = getattr(getattr(request, "state", None), "uid", "") or uid
    try:
        if sid is not None:
            worker.submit(
                req_uid, service.extract_turn_background,
                user_text, out["reply"], session_id=sid,
            )
        else:
            worker.submit(req_uid, service.extract_turn_background, user_text, out["reply"])
    except Exception as exc:
        log.warning("后台记忆提炼任务提交失败：%s", exc)
    quota.spend(uid, 0)
    return {
        "reply": out["reply"],
        "messages": out.get("messages", [out["reply"]]),
        "recalled": out["recalled"],
        "tools": out.get("tools", []),
        "memory_note": out["memory_note"],
    }


@router.post("/chat/stream")
def chat_stream(body: ChatIn, request: Request) -> StreamingResponse:
    """流式一轮对话：支持按需 Tool Calling（status / tool_trace / bubble_break）、多气泡与语音。"""
    from app.services import quota, worker

    _same_origin(request)
    service = svc(request)
    _require_keys()
    if not body.message and not body.attachments:
        raise HTTPException(status_code=400, detail="消息内容和附件不能同时为空")
    uid = _quota_gate(request)
    user_text = body.message or _DEFAULT_ATTACH_PROMPT
    loc = body.location.model_dump() if body.location else None

    t0 = time.perf_counter()
    try:
        sid = getattr(getattr(service, "store", None), "session", None)
        if sid is not None:
            messages, recalled = service.prepare(
                user_text, multi_message=True, attachments=body.attachments, session_id=sid,
            )
        else:
            messages, recalled = service.prepare(
                user_text, multi_message=True, attachments=body.attachments,
            )
    except Exception:
        quota.refund(uid)
        raise
    prepare_ms = round((time.perf_counter() - t0) * 1000)

    select_fn = getattr(service, "select_tools_for_turn", None)
    allowed_tools = select_fn(user_text, body.attachments) if callable(select_fn) else None

    def events():
        committed = False
        refunded = False

        def _refund_once() -> None:
            nonlocal refunded
            if not refunded:
                refunded = True
                quota.refund(uid)

        try:
            yield f"data: {json.dumps({'type': 'meta', 'recalled': recalled, 'prepare_ms': prepare_ms}, ensure_ascii=False)}\n\n"
            chunks: list[str] = []
            tool_trace: list[dict] = []
            t_start = time.perf_counter()
            first_ms: int | None = None
            try:
                stream_iter = _open_stream_turn(
                    service,
                    messages,
                    client_location=loc,
                    allowed_tools=allowed_tools,
                    session_id=sid,
                )
                for ev in stream_iter:
                    ev_type = ev.get("type")
                    if ev_type == "delta":
                        text = str(ev.get("text") or "")
                        if first_ms is None and text:
                            first_ms = round((time.perf_counter() - t_start) * 1000)
                        chunks.append(text)
                        yield f"data: {json.dumps({'type': 'delta', 'text': text}, ensure_ascii=False)}\n\n"
                    elif ev_type == "status":
                        status_payload: dict[str, object] = {
                            "type": "status",
                            "label": ev.get("label", "查询中…"),
                        }
                        if ev.get("tool"):
                            status_payload["tool"] = ev["tool"]
                        yield f"data: {json.dumps(status_payload, ensure_ascii=False)}\n\n"
                    elif ev_type == "bubble_break":
                        chunks.append(f"\n{MARK}\n")
                        yield f"data: {json.dumps({'type': 'bubble_break'}, ensure_ascii=False)}\n\n"
                    elif ev_type == "tool_trace":
                        items = ev.get("items") or []
                        tool_trace.extend(items)
                        yield f"data: {json.dumps({'type': 'tool_trace', 'items': items}, ensure_ascii=False)}\n\n"
            except Exception as exc:
                from openai import APIConnectionError, APITimeoutError

                _refund_once()
                elapsed_ms = round((time.perf_counter() - t_start) * 1000)
                log.exception("phase=generate elapsed_ms=%d error_type=%s", elapsed_ms, type(exc).__name__)
                conn_err = isinstance(exc, (ConnectionError, APIConnectionError, APITimeoutError))
                msg = "模型连接失败，请稍后重试；本轮未保存。" if conn_err else "回复生成失败，请稍后重试；本轮未保存。"
                yield f"data: {json.dumps({'type': 'error', 'message': msg}, ensure_ascii=False)}\n\n"
                return

            stream_ms = round((time.perf_counter() - t_start) * 1000)
            raw_answer = "".join(chunks)
            try:
                if sid is not None:
                    clean_answer = service.commit_delivered_turn(user_text, raw_answer, session_id=sid)
                else:
                    clean_answer = service.commit_delivered_turn(user_text, raw_answer)
            except EmptyReply:
                _refund_once()
                log.error("phase=generate elapsed_ms=%d error_type=EmptyReply", stream_ms)
                yield f"data: {json.dumps({'type': 'error', 'message': '回复生成失败，请稍后重试；本轮未保存。'}, ensure_ascii=False)}\n\n"
                return
            except Exception as exc:
                _refund_once()
                log.exception("phase=commit elapsed_ms=%d error_type=%s", stream_ms, type(exc).__name__)
                yield f"data: {json.dumps({'type': 'error', 'message': '对话保存失败，请稍后重试。'}, ensure_ascii=False)}\n\n"
                return

            committed = True
            req_uid = getattr(getattr(request, "state", None), "uid", "") or uid
            try:
                if sid is not None:
                    worker.submit(
                        req_uid, service.extract_turn_background,
                        user_text, clean_answer, session_id=sid,
                    )
                else:
                    worker.submit(req_uid, service.extract_turn_background, user_text, clean_answer)
            except Exception as exc:
                log.warning("后台记忆提炼任务提交失败：%s", exc)

            # 配额已在入口经 try_reserve 原子预扣；n=0 保持幂等且兼容既有测试桩
            quota.spend(uid, 0)
            done_payload = {
                "type": "done",
                "memory_note": "对话已保存，记忆在后台整理",
                "memory_async": True,
                "tools": tool_trace,
                "timing": {
                    "prepare_ms": prepare_ms,
                    "first_token_ms": first_ms,
                    "stream_ms": stream_ms,
                },
            }
            yield f"data: {json.dumps(done_payload, ensure_ascii=False)}\n\n"

            if config.TTS_ENABLED and config.TTS_API_KEY:
                try:
                    for chunk in service.speak_stream(clean_answer):
                        yield f"data: {json.dumps({'type': 'audio', 'wav_b64': base64.b64encode(chunk).decode()}, ensure_ascii=False)}\n\n"
                    yield f"data: {json.dumps({'type': 'audio_end'}, ensure_ascii=False)}\n\n"
                except Exception as exc:
                    log.warning("audio 推送跳过：%s", exc)
        finally:
            if not committed:
                _refund_once()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ==================== 她的设定与头像 ====================
@router.get("/kernel")
def get_kernel(request: Request) -> dict:
    return svc(request).kernel.snapshot()


@router.put("/kernel")
def update_kernel(body: KernelIn, request: Request) -> dict:
    _same_origin(request)
    try:
        return svc(request).kernel.update(
            name=body.name,
            call_user=body.call_user,
            user_call_me=body.user_call_me,
            core=body.core,
            relationship=body.relationship,
            life_notes=body.life_notes,
            speech_style=body.speech_style,
            emotional_pattern=body.emotional_pattern,
            principles=body.principles,
            voice_samples=body.voice_samples,
            greeting=body.greeting,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/kernel/parse")
def parse_kernel_card(body: KernelParseIn, request: Request) -> dict:
    _same_origin(request)
    service = svc(request)
    if body.mode == "expand":
        _require_keys("根据几句话细化生成人格需要先在设置页配置模型 API Key。")
    elif try_parse_character_card_json(body.raw_text) is None:
        _require_keys("整理纯文本设定需要先在设置页配置模型 API Key；粘贴 JSON 角色卡则可直接本地导入。")
    try:
        return service.parse_character_card(body.raw_text, mode=body.mode)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/kernel/avatar")
def get_avatar(request: Request) -> Response:
    raw = svc(request).kernel.read_avatar()
    if not raw:
        raise HTTPException(status_code=404, detail="未设置头像")
    media_type = "image/png" if raw[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
    return Response(raw, media_type=media_type, headers={"Cache-Control": "no-cache"})


@router.post("/kernel/avatar")
async def upload_avatar(request: Request, file: UploadFile = File(...)) -> dict:
    _same_origin(request)
    service = svc(request)
    raw = await read_upload_limited(file, config.MAX_AVATAR_BYTES)
    try:
        service.kernel.save_avatar(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "has_avatar": True}


# ==================== 未完话头 ====================
@router.get("/loops")
def list_loops(request: Request, include_closed: bool = False) -> dict:
    return {"items": svc(request).loops.list_all(include_closed=include_closed)}


@router.post("/loops")
def create_loop(body: LoopIn, request: Request) -> dict:
    _same_origin(request)
    try:
        item = svc(request).loops.upsert(body.topic, body.summary or body.topic, due_date=body.due_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"item": item}


@router.post("/loops/{loop_id}/close")
def close_loop(loop_id: int, request: Request) -> dict:
    _same_origin(request)
    if not svc(request).loops.close(loop_id):
        raise HTTPException(status_code=404, detail="话头不存在或已结案")
    return {"ok": True}


@router.delete("/loops/{loop_id}")
def delete_loop(loop_id: int, request: Request) -> dict:
    _same_origin(request)
    if not svc(request).loops.delete(loop_id):
        raise HTTPException(status_code=404, detail="话头不存在")
    return {"ok": True}


# ==================== 记忆与硬约束 ====================
@router.get("/memories")
def list_memories(request: Request, kind: str | None = None, limit: int = 100) -> dict:
    service = svc(request)
    return {
        "items": service.store.list_memories(kind=kind, limit=limit),
        "stats": service.store.stats(),
        "issues": service.store.audit(),
    }


@router.post("/memories")
def add_memory(body: MemoryIn, request: Request) -> dict:
    _same_origin(request)
    service = svc(request)
    vecs = service.llm.embed([body.text]) if service.llm.embed else None
    item = service.store.add_memory(
        body.text,
        kind=body.kind,
        explicit=True,
        vec=vecs[0] if vecs else None,
    )
    if not item:
        raise HTTPException(status_code=400, detail="记忆内容无效")
    return {"item": item}


@router.delete("/memories/{mem_id}")
def archive_memory(mem_id: int, request: Request) -> dict:
    _same_origin(request)
    if not svc(request).store.archive_memory(mem_id, reason="user_delete"):
        raise HTTPException(status_code=404, detail="记忆条目不存在")
    return {"ok": True}


# ==================== 世界书（按需召回）====================
@router.get("/world")
def world_list(request: Request) -> dict:
    return {"entries": svc(request).world.list_entries()}


@router.post("/world")
def world_add(body: WorldIn, request: Request) -> dict:
    _same_origin(request)
    content = body.resolved_content()
    if not content:
        raise HTTPException(status_code=400, detail="世界书内容不能为空")
    service = svc(request)
    entry = service.world.add(
        content, subject=body.subject, aliases=body.aliases, embed_fn=service.llm.embed,
    )
    return {"entry": entry, "output": f"已添加世界书条目：{entry['subject']}"}


@router.post("/world/seed")
def seed_world(request: Request) -> dict:
    _same_origin(request)
    return svc(request).seed_default_world(embed_vectors=False)


@router.put("/world/{entry_id}")
def world_update(entry_id: int, body: WorldIn, request: Request) -> dict:
    _same_origin(request)
    service = svc(request)
    try:
        entry = service.world.update(
            entry_id,
            content=body.resolved_content() or None,
            subject=body.subject or None,
            aliases=body.aliases,
            embed_fn=service.llm.embed,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc.args[0])) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"entry": entry}


@router.delete("/world/{entry_id}")
def world_remove(entry_id: int, request: Request) -> dict:
    _same_origin(request)
    world = svc(request).world
    if world.remove(entry_id):
        return {"ok": True, "output": f"已删除世界书条目 #{entry_id}"}
    raise HTTPException(status_code=404, detail=f"找不到世界书条目 {entry_id}")


# ==================== 反馈、命令、清空与遗忘 ====================
@router.post("/feedback")
def feedback(body: dict, request: Request) -> dict:
    _same_origin(request)
    return {"output": svc(request).mark_wrong(str(body.get("note", "")))}


@router.post("/command")
def command(body: CommandIn, request: Request) -> dict:
    _same_origin(request)
    service = svc(request)
    output = service.run_command(body.command)
    result: dict = {"output": output}
    normalized = " ".join(body.command.strip().lower().split())
    if normalized in ("/mem check", "/mem 对账", "/记忆 check", "/记忆 对账"):
        result["memory_issues"] = service.memory_issues
    return result


@router.post("/clear")
def clear(request: Request) -> dict:
    _same_origin(request)
    return {"output": svc(request).run_command("/clear")}


@router.post("/forget")
def forget(request: Request) -> dict:
    _same_origin(request)
    return {"output": svc(request).run_command("/forget")}
