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
import re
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
from app.utils.bubbles import MARK

log = get("chat_service")

_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL | re.IGNORECASE)
_BASE_TOOLS = ("recall_memory", "get_location", "get_weather", "search_places")
_MAX_CARD_RAW_LEN = 12000

_CARD_PARSE_SYSTEM = """你是角色设定整理助手。请将下面这段人物设定、角色简介或聊天风格描述，整理为严格的 JSON 对象，不要附加任何解释或代码块：
{
  "name": "她的名字（<=32字，未提及填\"\"）",
  "call_user": "她怎么称呼对方（<=24字，未提及填\"\"）",
  "user_call_me": "对方怎么称呼她（<=24字，未提及填\"\"）",
  "core": "她的性格底色、说话风格与小脾气（<=1000字，自然口语描述，去客服腔）",
  "relationship": "两人的关系背景与相处模式（<=400字，未提及填\"\"）",
  "life_notes": "她的日常切片：职业、作息、常做的事或生活小癖好（<=400字，未提及填\"\"）",
  "speech_style": "她的说话方式：断句习惯、口癖、标点偏好与绝不使用的禁词（<=300字，未提及填\"\"）",
  "emotional_pattern": "她的情绪与反差：真实雷点、小脾气与软肋表现（<=300字，未提及填\"\"）",
  "principles": ["最多5条简短相处原则，每条<=80字"],
  "voice_samples": [{"user": "对方说的一句日常话", "assistant": "她会怎么自然回复"}],
  "greeting": "初次见面的自然开场白（<=200字，未提及填\"\"）"
}
要求：
- 忠实保留原文中的性格、生活细节、说话口癖、情绪反差、称呼和关系感，不要套用 AI 助手或客服口吻；
- voice_samples 最多 4 组，没有合适示例则填 []；
- 信息缺失的字段留空字符串或空数组，不要杜撰。"""

_CARD_EXPAND_SYSTEM = """你是擅长写「活生生普通人」的人物设定编剧。用户只给了几句话或几个关键词，请你据此立体扩写出一份真实、鲜活、有烟火气的成年人伴侣设定，严格返回以下 JSON 对象，不要附加任何解释或代码块：
{
  "name": "自然有生活感的中文名字（<=32字，若原文已指定则严格沿用）",
  "call_user": "她怎么称呼对方（<=24字，原文未提可留\"\"或给自然称呼）",
  "user_call_me": "对方怎么称呼她（<=24字，原文未提可给顺口小名或留\"\"）",
  "core": "她的性格底色与人味细节（<=1000字，用具体做事与相处细节立住人设，拒绝空洞形容词堆砌与客服腔）",
  "relationship": "两人的关系由来与平时怎么相处（<=400字，像真实恋人/老熟人一样平等自在）",
  "life_notes": "具体职业/专业、作息节律、日常常做的事、饮食偏好与生活小癖好（<=400字，有真实在过自己日子的生活感）",
  "speech_style": "明确的断句节奏、常见口癖/语气词、标点偏好，以及她绝不使用的禁用词（<=300字）",
  "emotional_pattern": "真实的雷点、犯倔或生气时的具体表现，以及嘴硬心软的反差软肋（<=300字）",
  "principles": ["3到5条简短自然的相处原则，每条<=80字"],
  "voice_samples": [
    {"user": "对方发来的一句日常话", "assistant": "短回/随口接话"},
    {"user": "对方调侃或拿不定主意", "assistant": "唱反调/拌嘴打趣"},
    {"user": "对方累了或受委屈", "assistant": "不讲大道理的安慰与护短"},
    {"user": "对方随口问在干嘛或回个早晚安", "assistant": "她自己示弱或主动聊自己的生活琐事"}
  ],
  "greeting": "像微信刚切出来随口发的第一句自然开场白（<=200字）"
}
硬性要求：
- 严格遵守成年人平等相处底线：双方均为平等独立的成年人，尊重彼此意愿与边界，绝不涉及未成年人亲密扮演、强迫控制或任何伤害行为；
- 拒绝「温柔体贴、善解人意、活泼开朗」等空洞形容词，拒绝客服腔、播音腔、工业甜宠模板与端着讲道理；
- life_notes 必须写清具体职业/作息/生活小癖好；speech_style 必须点明断句、口癖、标点偏好与「绝不使用的禁用词」；emotional_pattern 必须写出真实雷点、小脾气与反差软肋；
- voice_samples 必须给足 4 组异构的微信口吻示范（分别覆盖：短回、唱反调/拌嘴、安慰护短、自己示弱/聊琐事），自然混用单句与 `@@@` 连发，不要每条都刻意拆句；
- 用户原话中已给出的名字、称呼、职业、性格或关系必须完整尊重并顺着展开，不得推翻。"""


def _clean_single_line(value: Any, max_len: int) -> str:
    return " ".join(str(value or "").split()).strip()[:max_len]


def _clean_multiline(value: Any, max_len: int) -> str:
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:max_len]


def _replace_card_placeholders(text: str, *, char_name: str = "", user_name: str = "") -> str:
    if not text:
        return ""
    out = re.sub(r"\{\{\s*char\s*\}\}", char_name or "她", text, flags=re.IGNORECASE)
    out = re.sub(r"\{\{\s*user\s*\}\}", user_name or "你", out, flags=re.IGNORECASE)
    return out


def _parse_mes_example(raw_example: str, *, char_name: str = "", user_name: str = "") -> list[dict[str, str]]:
    """将 SillyTavern 的 mes_example 解析为最多 4 组 {user, assistant} 语感样本。"""
    text = str(raw_example or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []

    user_labels = {"{{user}}", "user", "用户", "你"}
    char_labels = {"{{char}}", "char", "assistant", "助手", "她"}
    if user_name:
        user_labels.add(user_name.lower())
    if char_name:
        char_labels.add(char_name.lower())

    def _match_speaker(line: str) -> tuple[str | None, str]:
        m = re.match(r"^\s*([^:：\n]{1,32}?)\s*[:：]\s*(.*)$", line)
        if not m:
            return None, line
        speaker = m.group(1).strip().lower()
        body = m.group(2).strip()
        if speaker in user_labels:
            return "user", body
        if speaker in char_labels:
            return "assistant", body
        return None, line

    samples: list[dict[str, str]] = []
    blocks = re.split(r"<START>", text, flags=re.IGNORECASE)
    for block in blocks:
        if len(samples) >= 4:
            break
        turns: list[tuple[str, str]] = []
        for raw_line in block.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            role, body = _match_speaker(line)
            if role is not None:
                turns.append((role, body))
            elif turns:
                prev_role, prev_body = turns[-1]
                turns[-1] = (prev_role, f"{prev_body} {line}".strip())

        pending_user = ""
        for role, body in turns:
            cleaned = _replace_card_placeholders(body, char_name=char_name, user_name=user_name)
            limit = 160 if role == "user" else 240
            cleaned = " ".join(cleaned.split()).strip()[:limit]
            if not cleaned:
                continue
            if role == "user":
                pending_user = cleaned
            elif role == "assistant" and pending_user:
                samples.append({"user": pending_user, "assistant": cleaned})
                pending_user = ""
                if len(samples) >= 4:
                    break
    return samples


def _normalize_voice_samples(raw: Any, *, char_name: str = "", user_name: str = "") -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        u = item.get("user") if item.get("user") is not None else item.get("u")
        a = (
            item.get("assistant")
            if item.get("assistant") is not None
            else (item.get("char") if item.get("char") is not None else item.get("a"))
        )
        u_clean = _clean_single_line(_replace_card_placeholders(str(u or ""), char_name=char_name, user_name=user_name), 160)
        a_clean = _clean_single_line(_replace_card_placeholders(str(a or ""), char_name=char_name, user_name=user_name), 240)
        if u_clean and a_clean:
            out.append({"user": u_clean, "assistant": a_clean})
        if len(out) >= 4:
            break
    return out


def _normalize_kernel_draft(raw: dict[str, Any]) -> dict[str, Any]:
    """清洗并截断角色卡解析草案，确保严格符合 KernelIn 字段约束。"""
    card = raw.get("data") if isinstance(raw.get("data"), dict) else raw

    name = _clean_single_line(card.get("name") or raw.get("name") or "", 32)
    call_user = _clean_single_line(card.get("call_user") or raw.get("call_user") or "", 24)
    user_call_me = _clean_single_line(card.get("user_call_me") or raw.get("user_call_me") or "", 24)

    raw_core = card.get("core")
    if not isinstance(raw_core, str) or not raw_core.strip():
        parts = [
            str(card.get(k) or "").strip()
            for k in ("description", "personality")
            if isinstance(card.get(k), str) and str(card.get(k) or "").strip()
        ]
        raw_core = "\n\n".join(parts)
    core = _clean_multiline(
        _replace_card_placeholders(str(raw_core or ""), char_name=name, user_name=call_user),
        1000,
    )

    raw_rel = card.get("relationship")
    if not isinstance(raw_rel, str) or not raw_rel.strip():
        raw_rel = card.get("scenario") if isinstance(card.get("scenario"), str) else ""
    relationship = _clean_multiline(
        _replace_card_placeholders(str(raw_rel or ""), char_name=name, user_name=call_user),
        400,
    )

    raw_life_notes = card.get("life_notes")
    life_notes = _clean_multiline(
        _replace_card_placeholders(
            raw_life_notes if isinstance(raw_life_notes, str) else "",
            char_name=name,
            user_name=call_user,
        ),
        400,
    )

    raw_speech_style = card.get("speech_style")
    speech_style = _clean_multiline(
        _replace_card_placeholders(
            raw_speech_style if isinstance(raw_speech_style, str) else "",
            char_name=name,
            user_name=call_user,
        ),
        300,
    )

    raw_emotional_pattern = card.get("emotional_pattern")
    emotional_pattern = _clean_multiline(
        _replace_card_placeholders(
            raw_emotional_pattern if isinstance(raw_emotional_pattern, str) else "",
            char_name=name,
            user_name=call_user,
        ),
        300,
    )

    principles: list[str] = []
    raw_principles = card.get("principles")
    if isinstance(raw_principles, list):
        for item in raw_principles:
            p = _clean_single_line(
                _replace_card_placeholders(str(item or ""), char_name=name, user_name=call_user),
                80,
            )
            if p and p not in principles:
                principles.append(p)
            if len(principles) >= 5:
                break

    voice_samples = _normalize_voice_samples(
        card.get("voice_samples"), char_name=name, user_name=call_user,
    )
    if not voice_samples and isinstance(card.get("mes_example"), str):
        voice_samples = _parse_mes_example(
            card.get("mes_example") or "", char_name=name, user_name=call_user,
        )

    raw_greeting = card.get("greeting")
    if not isinstance(raw_greeting, str) or not raw_greeting.strip():
        raw_greeting = card.get("first_mes") if isinstance(card.get("first_mes"), str) else ""
    greeting = _clean_multiline(
        _replace_card_placeholders(str(raw_greeting or ""), char_name=name, user_name=call_user),
        200,
    )

    return {
        "name": name,
        "call_user": call_user,
        "user_call_me": user_call_me,
        "core": core,
        "relationship": relationship,
        "life_notes": life_notes,
        "speech_style": speech_style,
        "emotional_pattern": emotional_pattern,
        "principles": principles,
        "voice_samples": voice_samples,
        "greeting": greeting,
    }


def try_parse_character_card_json(raw_text: str) -> dict[str, Any] | None:
    """纯本地零延迟解析扁平 JSON 或 SillyTavern Character Card V2；非合法 JSON dict 返回 None。"""
    text = str(raw_text or "").strip()
    if not text:
        return None
    m = _CODE_FENCE_RE.match(text)
    if m:
        text = m.group(1).strip()
    if not text.startswith("{"):
        return None
    try:
        parsed = json.loads(text)
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    return _normalize_kernel_draft(parsed)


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

    def _make_tool_context(
        self,
        *,
        client_location: dict | None = None,
        session_id: str | None = None,
    ) -> ToolContext:
        vision_fn = self.llm.vision_ask if (self.llm.vision_client is not None) else None
        return ToolContext(
            user_id=self.user_id,
            session_id=session_id or self.store.session,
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
    def select_tools_for_turn(
        self,
        user_message: str,
        attachments: list[str] | None = None,
    ) -> set[str]:
        """按本轮实际需要挂载工具：闲聊不挂视觉工具，含图才挂 view_image，含视频或链接才挂 watch_video。"""
        registered = set(self.tools.names())
        selected = {name for name in _BASE_TOOLS if name in registered}
        has_image = False
        has_video = False
        for raw_mid in (attachments or ()):
            mid = str(raw_mid or "").strip()
            if not mid:
                continue
            item = self.media.get(mid)
            if item:
                kind = str(item.get("kind") or "").lower()
                if kind == "image":
                    has_image = True
                elif kind == "video":
                    has_video = True
            elif mid.startswith("img_"):
                has_image = True
            elif mid.startswith("vid_"):
                has_video = True
        if has_image and "view_image" in registered:
            selected.add("view_image")
        if (has_video or bool(_URL_RE.search(str(user_message or "")))) and "watch_video" in registered:
            selected.add("watch_video")
        return selected

    def parse_character_card(self, raw_text: str, *, mode: str = "parse") -> dict[str, Any]:
        """轻量导入或一键细化角色设定：
        - mode == "parse"（默认）：JSON 零延迟本地解析，纯文本调现有 LLM 一键整理；
        - mode == "expand"：跳过 JSON 直解通道，调现有 LLM 根据简短描述立体扩写完整设定；
        仅返回预览草案，不覆盖内核。
        """
        cleaned = str(raw_text or "").replace("\r\n", "\n").replace("\r", "\n").strip()[:_MAX_CARD_RAW_LEN]
        if not cleaned:
            raise ValueError("角色设定内容不能为空")

        resolved_mode = str(mode or "parse").strip().lower()
        if resolved_mode not in ("parse", "expand"):
            raise ValueError(f"不支持的模式：{mode}")

        if resolved_mode == "parse":
            local_draft = try_parse_character_card_json(cleaned)
            if local_draft is not None:
                return {"draft": local_draft, "source": "json"}

        json_call = getattr(self.llm, "json_call", None)
        if not callable(json_call):
            action = "细化生成角色设定" if resolved_mode == "expand" else "整理纯文本角色设定"
            raise RuntimeError(f"当前模型未就绪，暂时无法{action}")
        system_prompt = _CARD_EXPAND_SYSTEM if resolved_mode == "expand" else _CARD_PARSE_SYSTEM
        data, err = json_call([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": cleaned},
        ])
        if not isinstance(data, dict):
            action = "细化生成" if resolved_mode == "expand" else "整理出"
            raise RuntimeError(f"未能{action}有效角色设定：{err or '模型返回格式异常'}")
        return {"draft": _normalize_kernel_draft(data), "source": "llm"}

    def seed_default_world(self, *, embed_vectors: bool = False) -> dict:
        """显式补齐默认主角的生活世界书（幂等，不覆盖已有条目）。"""
        res = self.world.seed_defaults(embed_fn=self.llm.embed if embed_vectors else None)
        return {**res, "entries": self.world.list_entries()}

    def _maybe_lazy_seed_world(self) -> None:
        """首次真实开聊时为默认未自定义内核惰性补齐世界书，零延迟、不污染空状态。"""
        if (
            not self.world.is_seeded()
            and not self.kernel.data.get("custom")
            and not self.world.list_entries()
        ):
            self.world.seed_defaults(embed_fn=None, mark_seeded=True)

    def prepare(
        self,
        user_message: str,
        *,
        multi_message: bool = False,
        attachments: list[str] | None = None,
        session_id: str | None = None,
        recent_override: list[dict] | None = None,
    ) -> tuple[list[dict], list[dict]]:
        """装配极简常驻脑区 + 精确实体轻触发共同小本本（平时闲聊 0 注入）。"""
        self.media.cleanup_expired()
        self._maybe_lazy_seed_world()
        sid = session_id or self.store.session
        constraints = [c["text"] for c in self.store.constraints(limit=config.MAX_CONSTRAINTS)]
        active_loops = self.loops.list_active(limit=config.MAX_OPEN_LOOPS)
        summary_text, _ = self.store.get_summary(sid)
        recent = (
            list(recent_override)
            if recent_override is not None
            else self.store.recent_messages(window=config.WINDOW, session_id=sid)
        )
        matched_world = self.world.match_entities(user_message, limit=2)
        if not matched_world:
            for prev_msg in reversed(recent):
                if prev_msg.get("role") == "user" and str(prev_msg.get("content") or "").strip():
                    matched_world = self.world.match_entities(str(prev_msg.get("content") or ""), limit=1)
                    break
        last_msg_ts = float(recent[-1]["ts"]) if recent and recent[-1].get("ts") else None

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
            call_user=self.kernel.call_user,
            user_call_me=self.kernel.user_call_me,
            relationship=self.kernel.relationship,
            life_notes=self.kernel.life_notes,
            speech_style=self.kernel.speech_style,
            emotional_pattern=self.kernel.emotional_pattern,
            voice_samples=self.kernel.voice_samples,
            last_msg_ts=last_msg_ts,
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
                          f"精确命中共同小本本 {len(recalled)} 条" if recalled else "按需待命")
        return messages, recalled

    def stream_turn(
        self,
        messages: list[dict],
        *,
        client_location: dict | None = None,
        allowed_tools: set[str] | None = None,
        session_id: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        ctx = self._make_tool_context(client_location=client_location, session_id=session_id)
        used_tools: list[dict] = []
        call_kw: dict[str, Any] = {"registry": self.tools, "tool_ctx": ctx}
        if allowed_tools is not None:
            try:
                params = inspect.signature(self.llm.stream_turn).parameters
                if "allowed_tools" in params or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
                ):
                    call_kw["allowed_tools"] = allowed_tools
            except (TypeError, ValueError):
                call_kw["allowed_tools"] = allowed_tools
        for event in self.llm.stream_turn(messages, **call_kw):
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
        allowed_tools: set[str] | None = None,
        session_id: str | None = None,
    ) -> tuple[str, list[str], list[dict]]:
        chunks: list[str] = []
        tool_trace: list[dict] = []
        for ev in self.stream_turn(
            messages,
            client_location=client_location,
            allowed_tools=allowed_tools,
            session_id=session_id,
        ):
            ev_type = ev.get("type")
            if ev_type == "delta":
                chunks.append(str(ev.get("text") or ""))
            elif ev_type == "bubble_break":
                chunks.append(f"\n{MARK}\n")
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
        allowed_tools = self.select_tools_for_turn(user_message, attachments)
        clean, parts, tool_trace = self._collect_turn(
            messages,
            multi_message=multi_message,
            client_location=client_location,
            allowed_tools=allowed_tools,
            session_id=sid,
        )
        if run_background:
            note = self.finish_turn(user_message, clean, session_id=sid)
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
            params = inspect.signature(self.extractor.process_turn).parameters
            accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
            ext_kw: dict[str, Any] = {}
            if session_id is not None and ("session_id" in params or accepts_var_kw):
                ext_kw["session_id"] = session_id
            if "assistant_name" in params or accepts_var_kw:
                ext_kw["assistant_name"] = self.kernel.name
            if "call_user" in params or accepts_var_kw:
                ext_kw["call_user"] = self.kernel.call_user
            report = self.extractor.process_turn(user_message, clean_reply, **ext_kw)
            # 顺手补算少量缺向量条目，保证召回健康
            if self.llm.embed is not None:
                self.store.backfill_vectors(self.llm.embed, batch_size=10)
                self.world.backfill_vectors(self.llm.embed, batch_size=10)
            layer_health.mark(
                self.user_id, "memory_write", "ok",
                f"事实+{report['facts']} 相处默契+{report['constraints']} 惦记+{report['loops_opened']}/-{report['loops_closed']}",
            )
            if report["summarized"]:
                layer_health.mark(self.user_id, "summary", "ok", "已更新滚动回忆")
            self.memory_issues = self.store.audit()
            return (f"记忆已更新（事实+{report['facts']}、相处默契+{report['constraints']}、"
                    f"惦记+{report['loops_opened']}）")
        except Exception as exc:
            log.warning("后台记忆提炼失败：%s: %s", type(exc).__name__, exc)
            layer_health.mark(self.user_id, "memory_write", "degraded", f"{type(exc).__name__}: {exc}")
            return ""

    def finish_turn(
        self,
        user_message: str,
        raw_reply: str,
        *,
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
        allowed_tools = self.select_tools_for_turn(user_msg, None)
        clean, _, _ = self._collect_turn(
            messages,
            multi_message=True,
            client_location=client_location,
            allowed_tools=allowed_tools,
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
                if not self.memory_issues:
                    return "记忆体检通过：未发现异常。"
                return "\n".join(f"- [{i['level']}] {i['message']}" for i in self.memory_issues)
            st = self.store.stats()
            items = self.store.list_memories(limit=15)
            lines = [f"长期事实 {st['facts']} 条 · 硬约束 {st['constraints']} 条 · 当前会话 {st['session_messages']} 条消息"]
            for m in items:
                tag = "[相处默契]" if m["kind"] == "constraint" else "[记忆]"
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
                f"#{item['id']} {item['topic']}：{item['summary']}"
                + (f"（{item['due_date']}）" if item.get("due_date") else "")
                for item in active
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
