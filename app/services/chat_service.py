# -*- coding: utf-8 -*-
"""旧识 V2 极薄对话编排服务（ChatService）。

职责收口为纯编排：
- 装配单用户的 storage / domain / tools / llm；
- 不含任何演人剧本、生活推演、关系打分、情绪打分或自动演化；
- `store.session` 持有用户当前活跃会话，但每轮请求在入口显式锁定 `session_id`
  并贯穿 `prepare`、`commit_delivered_turn` 与 `extract_turn_background`，其余按轮上下文全部局部传递。
"""

from __future__ import annotations

import inspect
import json
import os
import threading
import time
from typing import Any, Iterator

from app import config
from app.domain.extractor import MemoryExtractor
from app.domain.kernel import KernelStore
from app.domain.loops import OpenLoopStore
from app.domain.memory import MemoryStore
from app.domain.prompt import build_chat_messages, build_system_prompt
from app.domain.world import WorldStore
from app.log import get
from app.services import layer_health
from app.services.llm import LLMRuntime
from app.services.media_store import MediaStore
from app.storage.db import Database
from app.storage.migrate_v1 import migrate_if_needed
from app.tools.base import ToolContext, ToolRegistry
from app.tools.location_tool import make_location_tool
from app.tools.media_tool import make_view_image_tool, make_watch_video_tool
from app.tools.memory_tool import make_memory_tool
from app.tools.places_tool import make_places_tool
from app.tools.weather_tool import make_weather_tool
from app.utils import bubbles, tts

log = get("chat_service")


class EmptyReply(RuntimeError):
    """模型返回空回复时抛出，阻止把空轮次写入记忆与扣减配额。"""


class ChatService:
    def __init__(self, user_id: str = "", *, llm: LLMRuntime | None = None):
        self.user_id = (user_id or "").strip()
        self.data_dir = config.user_data_dir(self.user_id) if self.user_id else config.DATA_DIR
        os.makedirs(self.data_dir, exist_ok=True)

        self.db_path = os.path.join(self.data_dir, config.MEMORY_DB_NAME)
        self.db = Database(self.db_path)
        self.migration = migrate_if_needed(self.data_dir, self.db)
        self.sync_note = (
            f"已从旧库只读迁移 {self.migration.get('messages', 0)} 条对话、"
            f"{self.migration.get('memories', 0)} 条记忆、{self.migration.get('world_entries', 0)} 条世界书"
            if self.migration.get("migrated") else ""
        )

        self.kernel = KernelStore(self.data_dir)
        self.store = MemoryStore(
            self.db,
            window=config.WINDOW,
            max_memories=config.MAX_MEMORIES,
            half_life_days=config.HALF_LIFE_DAYS,
            max_constraints=config.MAX_CONSTRAINTS,
        )
        self.world = WorldStore(self.db)
        self.loops = OpenLoopStore(
            self.db,
            default_ttl_days=config.OPEN_LOOP_TTL_DAYS,
            max_active=config.MAX_OPEN_LOOPS,
        )
        self.media = MediaStore(self.data_dir)
        self.llm = llm or LLMRuntime()
        self.extractor = MemoryExtractor(
            self.store,
            self.loops,
            json_call=self.llm.json_call,
            text_call=self.llm.text_call,
            embed_fn=self.llm.embed,
            window=config.WINDOW,
            summarize_every=config.SUMMARIZE_EVERY,
        )
        self.tools = self._build_tools()
        self.memory_issues: list[dict] = self.store.audit()
        self.memory_check_error: str = ""
        self._turn_lock = threading.Lock()
        self._last_turn_snapshot: dict[str, Any] = {}
        self.layer_snapshot()

    def _build_tools(self) -> ToolRegistry:
        reg = ToolRegistry()
        reg.register(make_memory_tool(self.store, self.world, threshold=config.RECALL_THRESHOLD))
        reg.register(make_location_tool())
        if config.AMAP_KEY:
            reg.register(make_weather_tool())
            reg.register(make_places_tool())
        # 始终注册 view_image 与 watch_video：未配视觉模型时工具本身会返回清晰边界提示
        reg.register(make_view_image_tool())
        reg.register(make_watch_video_tool())
        return reg

    def _make_tool_context(self, *, client_location: dict | None = None) -> ToolContext:
        vision_fn = self.llm.vision_ask if (self.llm.vision_client is not None) else None
        return ToolContext(
            user_id=self.user_id,
            client_location=client_location,
            default_city=config.AMAP_CITY,
            amap_key=config.AMAP_KEY,
            weather_ttl=config.WEATHER_TTL,
            geo_local_enabled=config.GEO_LOCAL_ENABLED,
            media_store=self.media,
            vision_call=vision_fn,
            embed_fn=self.llm.embed,
        )

    # ==================== 对话准备与流式生成 ====================
    def prepare(
        self,
        user_message: str,
        *,
        multi_message: bool = False,
        attachments: list[str] | None = None,
        session_id: str | None = None,
        recent_override: list[dict] | None = None,
    ) -> tuple[list[dict], list[dict]]:
        """装配极简常驻脑区 + 精确实体轻触发世界书（平时闲聊 0 世界书注入）。"""
        self.media.cleanup_expired()
        sid = session_id or self.store.session
        constraints = [c["text"] for c in self.store.constraints(limit=config.MAX_CONSTRAINTS)]
        active_loops = self.loops.list_active(limit=config.MAX_OPEN_LOOPS)
        matched_world = self.world.match_entities(user_message, limit=2)
        summary_text, _ = self.store.get_summary(sid)
        recent = (
            list(recent_override)
            if recent_override is not None
            else self.store.recent_messages(window=config.WINDOW, session_id=sid)
        )

        system = build_system_prompt(
            name=self.kernel.name,
            core=self.kernel.core,
            principles=self.kernel.principles,
            constraints=constraints,
            open_loops=active_loops,
            matched_world=matched_world,
            summary=summary_text,
            inject_time=config.INJECT_TIME,
            multi_message=multi_message,
        )
        attach_note = self.media.format_attachment_note(attachments or [])
        messages = build_chat_messages(
            system_prompt=system,
            recent_messages=recent,
            user_message=user_message,
            attachments_note=attach_note,
        )
        recalled = [
            {"kind": "world", "subject": w["subject"], "text": w["content"]}
            for w in matched_world
        ]
        layer_health.mark(self.user_id, "recall", "ok" if recalled else "empty",
                          f"精确命中世界书 {len(recalled)} 条" if recalled else "按需待命")
        return messages, recalled

    def stream_turn(
        self,
        messages: list[dict],
        *,
        client_location: dict | None = None,
    ) -> Iterator[dict[str, Any]]:
        ctx = self._make_tool_context(client_location=client_location)
        used_tools: list[dict] = []
        for event in self.llm.stream_turn(messages, registry=self.tools, tool_ctx=ctx):
            if event.get("type") == "tool_trace":
                used_tools.extend(event.get("items") or [])
            yield event
        if used_tools:
            failed = [t for t in used_tools if not t.get("ok")]
            layer_health.mark(
                self.user_id, "tools",
                "degraded" if failed else "ok",
                f"本轮调用 {len(used_tools)} 次工具" + (f"（{len(failed)} 次失败）" if failed else ""),
            )

    def _collect_turn(
        self,
        messages: list[dict],
        *,
        multi_message: bool = False,
        client_location: dict | None = None,
    ) -> tuple[str, list[str], list[dict]]:
        chunks: list[str] = []
        tool_trace: list[dict] = []
        for ev in self.stream_turn(messages, client_location=client_location):
            ev_type = ev.get("type")
            if ev_type == "delta":
                chunks.append(str(ev.get("text") or ""))
            elif ev_type == "bubble_break":
                chunks.append("\n@@@\n")
            elif ev_type == "tool_trace":
                tool_trace.extend(ev.get("items") or [])
        raw = "".join(chunks)
        if multi_message:
            parts = bubbles.split_messages(raw)
        else:
            single = bubbles.clean_reply(raw)
            parts = [single] if single else []
        clean = "\n".join(parts).strip()
        if not clean:
            raise EmptyReply("模型返回空回复")
        return clean, parts or [clean], tool_trace

    def chat(
        self,
        user_message: str,
        *,
        multi_message: bool = False,
        attachments: list[str] | None = None,
        client_location: dict | None = None,
        session_id: str | None = None,
        run_background: bool = True,
    ) -> dict[str, Any]:
        sid = session_id or self.store.session
        messages, recalled = self.prepare(
            user_message,
            multi_message=multi_message,
            attachments=attachments,
            session_id=sid,
        )
        clean, parts, tool_trace = self._collect_turn(
            messages, multi_message=multi_message, client_location=client_location,
        )
        if run_background:
            note = self.finish_turn(user_message, clean, attachments=attachments, session_id=sid)
        else:
            clean = self.commit_delivered_turn(user_message, clean, session_id=sid)
            note = "对话已保存，记忆在后台整理"
        return {
            "reply": clean,
            "messages": parts,
            "recalled": recalled,
            "tools": tool_trace,
            "memory_note": note,
        }

    def commit_delivered_turn(
        self,
        user_message: str,
        raw_reply: str,
        *,
        session_id: str | None = None,
    ) -> str:
        """流式正文完成后立即落库干净对话（已剥离 @@@），避免关页丢消息。"""
        clean = bubbles.clean_reply(raw_reply)
        if not clean:
            raise EmptyReply("回复为空")
        sid = session_id or self.store.session
        self.store.append_turn(user_message, clean, session_id=sid)
        with self._turn_lock:
            self._last_turn_snapshot = {
                "ts": time.time(),
                "session": sid,
                "user": user_message,
                "assistant": clean,
            }
        return clean

    def extract_turn_background(
        self,
        user_message: str,
        clean_reply: str,
        *,
        session_id: str | None = None,
    ) -> str:
        """后台异步队列执行：提炼事实/约束/未完话头 + 滚动摘要 + 懒补算缺向量。"""
        if not config.AUTO_EXTRACT:
            layer_health.mark(self.user_id, "memory_write", "disabled", "自动提炼已关闭")
            return ""
        try:
            if "session_id" in inspect.signature(self.extractor.process_turn).parameters:
                report = self.extractor.process_turn(user_message, clean_reply, session_id=session_id)
            else:
                report = self.extractor.process_turn(user_message, clean_reply)
            # 顺手补算少量缺向量条目，保证召回健康
            if self.llm.embed is not None:
                self.store.backfill_vectors(self.llm.embed, batch_size=10)
                self.world.backfill_vectors(self.llm.embed, batch_size=10)
            layer_health.mark(
                self.user_id, "memory_write", "ok",
                f"事实+{report['facts']} 约束+{report['constraints']} 话头+{report['loops_opened']}/-{report['loops_closed']}",
            )
            if report["summarized"]:
                layer_health.mark(self.user_id, "summary", "ok", "已更新滚动摘要")
            self.memory_issues = self.store.audit()
            return (f"记忆已更新（事实+{report['facts']}、约束+{report['constraints']}、"
                    f"话头+{report['loops_opened']}）")
        except Exception as exc:
            log.warning("后台记忆提炼失败：%s: %s", type(exc).__name__, exc)
            layer_health.mark(self.user_id, "memory_write", "degraded", f"{type(exc).__name__}: {exc}")
            return ""

    def finish_turn(
        self,
        user_message: str,
        raw_reply: str,
        *,
        attachments: list[str] | None = None,
        session_id: str | None = None,
    ) -> str:
        sid = session_id or self.store.session
        clean = self.commit_delivered_turn(user_message, raw_reply, session_id=sid)
        return self.extract_turn_background(user_message, clean, session_id=sid)

    def speak_stream(self, reply_text: str) -> Iterator[bytes]:
        clean = bubbles.clean_reply(reply_text)
        return tts.speak_stream(clean)

    # ==================== 会话与消息管理 ====================
    def sessions(self) -> dict:
        return self.store.sessions()

    def new_session(self, title: str = "") -> dict:
        return self.store.new_session(title)

    def select_session(self, session_id: str) -> dict:
        return self.store.select_session(session_id)

    def rename_session(self, session_id: str, title: str) -> dict:
        return self.store.rename_session(session_id, title)

    def delete_session(self, session_id: str) -> dict:
        return self.store.delete_session(session_id)

    def session_messages(self, session_id: str | None = None) -> list[dict]:
        return self.store.session_messages(session_id)

    def edit_message(self, session_id: str, seq: int, content: str) -> None:
        self.store.edit_message(session_id, seq, content)

    def delete_message(self, session_id: str, seq: int) -> None:
        self.store.delete_message(session_id, seq)

    def regenerate_last(self, *, client_location: dict | None = None) -> dict:
        sid = self.store.session
        msgs = self.store.session_messages(sid)
        if len(msgs) < 2 or msgs[-1]["role"] != "assistant":
            raise ValueError("当前会话最后一条不是助手回复。")
        expected_seq = int(msgs[-1]["seq"])
        _, cursor = self.store.get_summary(sid)
        if expected_seq < cursor:
            raise ValueError("该消息已归入更早摘要，不能重新生成。")

        user_idx = -1
        for i in range(len(msgs) - 2, -1, -1):
            if msgs[i]["role"] == "user":
                user_idx = i
                break
        if user_idx < 0 or not str(msgs[user_idx].get("content") or "").strip():
            raise ValueError("找不到对应的上一条用户提问。")

        user_msg = str(msgs[user_idx]["content"])
        history_before = msgs[:user_idx][-(config.WINDOW * 2):]
        messages, _ = self.prepare(
            user_msg,
            multi_message=True,
            session_id=sid,
            recent_override=history_before,
        )
        clean, _, _ = self._collect_turn(
            messages, multi_message=True, client_location=client_location,
        )

        # 生成成功后再原子替换最后一条助手回复，绝不在调用模型前删除旧回复
        if hasattr(self.store, "replace_last_assistant"):
            sig = inspect.signature(self.store.replace_last_assistant)
            if "session_id" in sig.parameters:
                replaced = self.store.replace_last_assistant(expected_seq, clean, session_id=sid)
            else:
                replaced = self.store.replace_last_assistant(expected_seq, clean)
            if replaced is False:
                raise ValueError("会话在重新生成期间发生变化或已被归档，未能替换最后一条回复。")
        else:
            self.store.edit_message(sid, expected_seq, clean)

        with self._turn_lock:
            self._last_turn_snapshot = {
                "ts": time.time(),
                "session": sid,
                "user": user_msg,
                "assistant": clean,
            }
        return {"reply": clean, "messages": self.session_messages(sid)}

    # ==================== 反馈留证与精简命令 ====================
    def mark_wrong(self, note: str = "") -> str:
        """仅纯粹留证到 feedback.jsonl，不再自动生产演人说话剧本。"""
        path = os.path.join(self.data_dir, "feedback.jsonl")
        with self._turn_lock:
            entry = {
                "ts": time.time(),
                "note": str(note or "").strip()[:500],
                "turn": dict(self._last_turn_snapshot),
            }
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return "已记下这条反馈，供你后续复盘排查。"

    def run_command(self, raw_cmd: str) -> str:
        parts = str(raw_cmd or "").strip().split(None, 1)
        if not parts:
            return "请输入有效命令（如 /mem /mem check /world /loops /clear /forget）。"
        head = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""

        if head in ("/clear", "/清空"):
            self.store.clear_session()
            return "当前会话消息已清空（长期记忆与世界书保留）。"

        if head in ("/forget", "/遗忘"):
            self.store.forget_all()
            self.memory_issues = self.store.audit()
            return "已清空全部长期记忆与未完话头（世界书保留）。"

        if head in ("/mem", "/记忆"):
            if arg.lower() in ("check", "对账"):
                self.memory_issues = self.store.audit()
                self.memory_check_error = ""
                if not self.memory_issues:
                    return "记忆体检通过：未发现异常。"
                return "\n".join(f"- [{i['level']}] {i['message']}" for i in self.memory_issues)
            st = self.store.stats()
            items = self.store.list_memories(limit=15)
            lines = [f"长期事实 {st['facts']} 条 · 硬约束 {st['constraints']} 条 · 当前会话 {st['session_messages']} 条消息"]
            for m in items:
                tag = "[约束]" if m["kind"] == "constraint" else "[事实]"
                lines.append(f"#{m['id']} {tag} {m['text']}")
            return "\n".join(lines)

        if head in ("/world", "/世界书"):
            if arg.startswith("add "):
                added = self.world.add(arg[4:].strip(), embed_fn=self.llm.embed)
                return f"已添加世界书条目 #{added['id']}（{added['subject']}）"
            entries = self.world.list_entries()
            if not entries:
                return "世界书为空（平时零存在感，聊到相关实体或需要时才按需召回）。"
            return "\n".join(f"#{e['id']} [{e['subject']}] {e['content']}" for e in entries)

        if head in ("/loops", "/话头"):
            active = self.loops.list_active(limit=10)
            if not active:
                return "当前没有挂起的未完话头。"
            return "\n".join(
                f"#{l['id']} {l['topic']}：{l['summary']}" + (f"（{l['due_date']}）" if l.get("due_date") else "")
                for l in active
            )

        return f"不支持的命令：{head}。可用：/mem、/mem check、/world、/loops、/clear、/forget"

    # ==================== 状态快照与关闭 ====================
    def layer_snapshot(self) -> dict:
        if layer_health.snapshot(self.user_id)["tools"]["status"] == "unknown":
            layer_health.mark(self.user_id, "tools", "empty", f"已就绪 {len(self.tools.names())} 个按需工具")
        return layer_health.snapshot(self.user_id)

    def state(self) -> dict:
        st = self.store.stats()
        active_loops = self.loops.list_active(limit=config.MAX_OPEN_LOOPS)
        return {
            "model": config.MODEL,
            "vision_model": config.VISION_MODEL if config.vision_ready() else "",
            "kernel": self.kernel.snapshot(),
            "stats": st,
            "constraints": self.store.constraints(limit=config.MAX_CONSTRAINTS),
            "open_loops": active_loops,
            "world": self.world.list_entries(),
            "tools": {
                "enabled": self.tools.names(),
                "amap_ready": bool(config.AMAP_KEY),
                "amap_city": config.AMAP_CITY,
                "vision_ready": config.vision_ready(),
                "tts_enabled": config.TTS_ENABLED,
                "tts_ready": bool(config.TTS_ENABLED and config.TTS_API_KEY),
                "geo_local_enabled": config.GEO_LOCAL_ENABLED,
            },
            "memory_issues": self.memory_issues,
            "layers": self.layer_snapshot(),
            "sessions": self.sessions(),
        }

    def close(self) -> None:
        self.media.close()
        close_llm = getattr(self.llm, "close", None)
        if callable(close_llm):
            try:
                close_llm()
            except Exception:
                pass
        self.db.close()
