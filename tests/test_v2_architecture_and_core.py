"""V2 架构分层单向依赖守卫 + 核心领域、迁移、按需感官工具与流式 Tool Loop 全量单测。"""

from __future__ import annotations

import ast
import io
import json
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

from app.domain.extractor import MemoryExtractor
from app.domain.kernel import KernelStore
from app.domain.loops import OpenLoopStore
from app.domain.memory import KIND_CONSTRAINT, KIND_FACT, MemoryStore
from app.domain.prompt import build_chat_messages, build_system_prompt
from app.domain.world import WorldStore
from app.services.llm import LLMRuntime
from app.services.media_store import MediaStore
from app.storage.db import Database
from app.storage.migrate_v1 import migrate_if_needed
from app.tools.base import ToolContext, ToolRegistry, ToolSpec
from app.tools.location_tool import make_location_tool
from app.tools.media_tool import is_safe_public_url, make_view_image_tool, make_watch_video_tool
from app.tools.memory_tool import make_memory_tool
from app.tools.places_tool import make_places_tool
from app.tools.weather_tool import make_weather_tool
from app.utils import bubbles, places, tts, weather


class ArchitectureLayerGuardTests(unittest.TestCase):
    """AST 静态依赖守卫：用代码写死单向分层边界，防止高耦合回潮。"""

    LAYER_ORDER = {
        "config": 0,
        "utils": 0,
        "storage": 1,
        "domain": 2,
        "tools": 3,
        "services": 4,
        "controllers": 5,
    }
    FORBIDDEN_LEGACY = {
        "app.models", "app.services.speak", "app.controllers.persona_controller",
        "app.utils.agency", "app.utils.location", "app.utils.persona_card",
        "app.utils.answers",
    }

    def _layer_of(self, rel: Path) -> str | None:
        parts = rel.parts
        if parts == ("config.py",):
            return "config"
        if len(parts) > 1 and parts[0] in self.LAYER_ORDER:
            return parts[0]
        return None

    def _imports_of(self, path: Path) -> set[str]:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        mods: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    mods.add(alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.add(node.module)
                if node.module == "app":
                    for alias in node.names:
                        if alias.name != "*":
                            mods.add(f"app.{alias.name}")
        return mods

    def test_strict_unidirectional_layering_and_zero_legacy_refs(self):
        app_dir = ROOT / "app"
        violations: list[str] = []
        self.assertEqual(self._layer_of(Path("config.py")), "config")
        self.assertEqual(self.LAYER_ORDER["config"], self.LAYER_ORDER["utils"])
        for py in sorted(app_dir.rglob("*.py")):
            rel = py.relative_to(app_dir)
            layer = self._layer_of(rel)
            imports = self._imports_of(py)

            for mod in imports:
                for bad in self.FORBIDDEN_LEGACY:
                    if mod == bad or mod.startswith(bad + "."):
                        violations.append(f"{rel}: forbidden legacy import `{mod}`")

                if layer is None or not mod.startswith("app."):
                    continue
                target_parts = mod.split(".")
                if len(target_parts) < 2:
                    continue
                target_layer = target_parts[1]
                if target_layer not in self.LAYER_ORDER:
                    continue
                if self.LAYER_ORDER[target_layer] > self.LAYER_ORDER[layer]:
                    violations.append(
                        f"{rel} ({layer}) -> `{mod}` ({target_layer}) violates unidirectional layering"
                    )

        self.assertEqual(violations, [], "架构依赖违规:\n" + "\n".join(violations))

    def test_domain_modules_have_minimal_cross_coupling(self):
        """领域层内部 kernel / loops / world / memory / prompt 彼此零互引。"""
        domain_dir = ROOT / "app" / "domain"
        isolated = ("kernel.py", "loops.py", "world.py", "memory.py", "prompt.py")
        for filename in isolated:
            imports = self._imports_of(domain_dir / filename)
            cross = [m for m in imports if m.startswith("app.domain.")]
            self.assertEqual(cross, [], f"{filename} 不应交叉依赖其他 domain 模块：{cross}")


class MigrationV1ToV2Tests(unittest.TestCase):
    def test_readonly_lossless_migration_drops_scripted_tables_and_preserves_real_data(self):
        with tempfile.TemporaryDirectory() as d:
            old_db = Path(d) / "memory.db"
            vec = np.array([1.0, 0.0, 0.0], dtype=np.float32).tobytes()
            con = sqlite3.connect(old_db)
            con.executescript("""
                CREATE TABLE chat_sessions(id TEXT PRIMARY KEY, title TEXT, created_at REAL, updated_at REAL);
                CREATE TABLE messages(id INTEGER PRIMARY KEY, session TEXT, seq INTEGER, role TEXT, content TEXT, ts REAL, greeting INTEGER DEFAULT 0);
                CREATE TABLE summaries(session TEXT PRIMARY KEY, text TEXT, cursor INTEGER, updated_at REAL);
                CREATE TABLE memories(id INTEGER PRIMARY KEY, text TEXT, kind TEXT, ts REAL, session TEXT, hits INTEGER, last_hit REAL, explicit INTEGER, event_date TEXT, vec BLOB, relaxed_at REAL, archived_at REAL);
                CREATE TABLE continuity_topics(id INTEGER PRIMARY KEY, topic TEXT, summary TEXT, status TEXT, created_at REAL, updated_at REAL, expires_at REAL);
                CREATE TABLE life_state(id INTEGER PRIMARY KEY, activity TEXT);
                CREATE TABLE opinions(id INTEGER PRIMARY KEY, text TEXT);
            """)
            now = time.time()
            con.execute("INSERT INTO chat_sessions VALUES('default', '老会话', ?, ?)", (now, now))
            con.execute("INSERT INTO messages(session,seq,role,content,ts,greeting) VALUES('default',0,'assistant','演人开场白',?,1)", (now,))
            con.execute("INSERT INTO messages(session,seq,role,content,ts,greeting) VALUES('default',1,'user','你好',?,0)", (now,))
            con.execute("INSERT INTO messages(session,seq,role,content,ts,greeting) VALUES('default',2,'assistant','在呢',?,0)", (now,))
            con.execute("INSERT INTO summaries VALUES('default', '之前聊过猫', 0, ?)", (now,))
            con.execute("INSERT INTO memories VALUES(1,'用户养了一只橘猫年糕','fact',?,'default',2,?,1,NULL,?,NULL,NULL)", (now, now, vec))
            con.execute("INSERT INTO memories VALUES(2,'对花生严重过敏','constraint',?,'default',0,0,1,NULL,?,NULL,NULL)", (now, vec))
            con.execute("INSERT INTO memories VALUES(3,'老禁忌已解除','constraint',?,'default',0,0,1,NULL,?, ?,NULL)", (now, vec, now))
            con.execute("INSERT INTO memories VALUES(4,'年糕：一只胖橘猫','world',?,'default',0,0,1,NULL,?,NULL,NULL)", (now, vec))
            con.execute("INSERT INTO continuity_topics VALUES(1,'体检','周五早上体检','open',?,?,?)", (now, now, now + 86400))
            con.execute("INSERT INTO continuity_topics VALUES(2,'已过期','旧事','open',?,?,?)", (now, now, now - 10))
            con.execute("INSERT INTO life_state VALUES(1,'假装在阳台浇花')")
            con.execute("INSERT INTO opinions VALUES(1,'不要太啰嗦')")
            con.commit()
            con.close()

            (Path(d) / "world.json").write_text(
                json.dumps({"entries": [{"text": "成都老家在城西"}]}, ensure_ascii=False), encoding="utf-8"
            )
            (Path(d) / "personality.json").write_text(
                json.dumps({"current": {"name": "知夏", "identity": "温和真诚的朋友", "behavior": ["演人规则"]}}, ensure_ascii=False),
                encoding="utf-8",
            )
            old_mtime = old_db.stat().st_mtime_ns

            v2 = Database(os.path.join(d, "memory_v2.db"))
            try:
                res = migrate_if_needed(d, v2)
                self.assertTrue(res["migrated"])
                self.assertEqual(old_db.stat().st_mtime_ns, old_mtime, "老 memory.db 必须只读不改")
                self.assertEqual(res["messages"], 2, "旧 greeting 应被过滤，只迁真实对话")
                self.assertEqual(res["memories"], 1)
                self.assertEqual(res["constraints"], 1)
                self.assertEqual(res["world_entries"], 2)
                self.assertEqual(res["open_loops"], 1, "已过期话头不应迁入")

                # 重复调用幂等
                again = migrate_if_needed(d, v2)
                self.assertFalse(again["migrated"])

                # 检查内核草案未继承 behavior 剧本
                kernel = KernelStore(d)
                self.assertEqual(kernel.name, "知夏")
                self.assertNotIn("演人规则", kernel.core)
            finally:
                v2.close()


class PromptAndWorldMinimalismTests(unittest.TestCase):
    def test_idle_chat_has_zero_world_injection_and_compact_budget(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(os.path.join(d, "memory_v2.db"))
            try:
                world = WorldStore(db)
                world.add("年糕是一只爱晒太阳的橘猫。", subject="年糕", aliases=["橘猫"])
                loops = OpenLoopStore(db)
                loops.upsert("体检", "周五早上空腹去医院体检", due_date="2026-12-18")

                # 闲聊：零世界书命中
                matched_idle = world.match_entities("今天好累啊，晚饭随便吃点")
                self.assertEqual(matched_idle, [])
                sys_prompt = build_system_prompt(
                    name="旧识",
                    core="自然、真诚、克制地聊天。",
                    principles=["不编造事实", "需要时调工具"],
                    constraints=["对花生过敏"],
                    open_loops=loops.list_active(),
                    matched_world=matched_idle,
                    multi_message=True,
                )
                self.assertLess(len(sys_prompt), 600, "常驻脑区必须极度克制")
                self.assertNotIn("【相关设定】", sys_prompt)
                self.assertIn("对花生过敏", sys_prompt)
                self.assertIn("体检", sys_prompt)

                # 提到实体别名：精确命中世界书
                matched_cat = world.match_entities("我家橘猫今天把杯子推倒了")
                self.assertEqual(len(matched_cat), 1)
                self.assertEqual(matched_cat[0]["subject"], "年糕")

                msgs = build_chat_messages(
                    system_prompt=sys_prompt,
                    recent_messages=[{"role": "user", "content": "hi"}],
                    user_message="今天好累",
                )
                self.assertEqual(msgs[1]["content"], "hi", "历史消息不应硬拼中文时间前缀")
            finally:
                db.close()


class SensoryToolsAndMediaTests(unittest.TestCase):
    def test_ssrf_blocks_localhost_and_private_ips(self):
        for bad in (
            "http://127.0.0.1:8765/api/settings",
            "http://localhost/admin",
            "http://192.168.1.1/",
            "http://10.0.0.1/internal",
            "file:///etc/passwd",
        ):
            ok, _ = is_safe_public_url(bad)
            self.assertFalse(ok, f"SSRF 必须拦住 {bad}")

    def test_places_blurs_coordinates_to_500m(self):
        blat, blon = places.blur_coords(30.658623, 104.064855)
        self.assertNotEqual(blat, 30.658623)
        self.assertLessEqual(abs(blat - 30.658623), 0.005)
        self.assertLessEqual(abs(blon - 104.064855), 0.005)

    def test_weather_dynamic_adcode_and_cache(self):
        calls = []

        def fake_open(url, timeout=5):
            calls.append(url)
            if "config/district" in url:
                payload = {"status": "1", "districts": [{"adcode": "511400", "name": "眉山市"}]}
            elif "extensions=base" in url:
                payload = {"status": "1", "lives": [{"city": "眉山市", "weather": "多云", "temperature": "16"}]}
            else:
                payload = {"status": "1", "forecasts": [{"casts": [{"date": "2026-12-14", "dayweather": "多云", "nightweather": "阴", "daytemp": "18", "nighttemp": "9"}]}]}
            return io.BytesIO(json.dumps(payload).encode("utf-8"))

        cache: dict = {}
        r1 = weather.query_weather("眉山", "amap-key", cache=cache, opener=fake_open)
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["city"], "眉山")
        self.assertEqual(r1["adcode"], "511400")
        n_after_first = len(calls)
        r2 = weather.query_weather("眉山", "amap-key", cache=cache, opener=fake_open)
        self.assertTrue(r2["cached"])
        self.assertEqual(len(calls), n_after_first, "缓存命中不应重复请求高德")

    def test_location_and_view_image_and_video_tools_with_vision_model(self):
        with tempfile.TemporaryDirectory() as d:
            media = MediaStore(d)
            img = media.save("demo.png", "image/png", b"\x89PNG\r\n\x1a\n12345")
            vid = media.save("clip.mp4", "video/mp4", b"\x00\x00\x00\x18ftypmp42")

            seen_prompts = []

            def fake_vision(msgs):
                seen_prompts.append(msgs)
                return "画面里是一只橘猫趴在窗台上晒太阳。"

            ctx = ToolContext(
                client_location={"lat": 30.6586, "lon": 104.0648, "city": "成都"},
                media_store=media,
                vision_call=fake_vision,
            )
            reg = ToolRegistry()
            reg.register(make_location_tool())
            reg.register(make_view_image_tool())
            reg.register(make_watch_video_tool())

            loc_res = reg.execute_one("c1", "get_location", {"scope": "nearby"}, ctx)
            self.assertTrue(loc_res.ok)
            self.assertEqual(loc_res.result["city"], "成都")
            self.assertEqual(loc_res.result["precision"], "approx_500m")

            img_res = reg.execute_one("c2", "view_image", {"media_id": img["id"]}, ctx)
            self.assertTrue(img_res.ok)
            self.assertIn("橘猫", img_res.result["description"])

            # Mock 抽帧以验证本地视频 -> 独立视觉模型全链路
            with patch("app.tools.media_tool._extract_video_frames",
                       return_value=(["data:image/jpeg;base64,AAAA", "data:image/jpeg;base64,BBBB"], 12.0, "")):
                vid_res = reg.execute_one("c3", "watch_video", {"source": vid["id"], "focus": "猫在干嘛"}, ctx)
            self.assertTrue(vid_res.ok)
            self.assertEqual(vid_res.result["frames_analyzed"], 2)
            self.assertIn("橘猫", vid_res.result["visual_summary"])
            media.close()

    def test_memory_tool_and_extractor_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(os.path.join(d, "memory_v2.db"))
            try:
                store = MemoryStore(db)
                world = WorldStore(db)
                loops = OpenLoopStore(db)

                ext = MemoryExtractor(
                    store, loops,
                    json_call=lambda msgs: ({
                        "facts": ["用户计划下周去苏州出差"],
                        "constraints": ["不要推荐辣菜"],
                        "open_loops": [{"action": "open", "topic": "苏州出差", "summary": "还没订高铁票", "due_date": "2026-12-21"}],
                        "drop": [],
                    }, ""),
                    text_call=lambda msgs: "摘要",
                    embed_fn=lambda texts: [[1.0, 0.0] for _ in texts],
                )
                rep = ext.process_turn("我下周去苏州出差，还没订票，对了我不吃辣", "好，记下了")
                self.assertEqual(rep["facts"], 1)
                self.assertEqual(rep["constraints"], 1)
                self.assertEqual(rep["loops_opened"], 1)

                reg = ToolRegistry()
                reg.register(make_memory_tool(store, world))
                ctx = ToolContext(embed_fn=lambda texts: [[1.0, 0.0] for _ in texts])
                res = reg.execute_one("m1", "recall_memory", {"query": "苏州", "scope": "memory"}, ctx)
                self.assertTrue(res.ok)
                self.assertTrue(res.result["found"])
                self.assertIn("苏州", res.result["memories"][0]["text"])
            finally:
                db.close()

    def test_llm_runtime_single_stream_tool_loop(self):
        """验证单流探测：第一轮吐过渡字 + tool_calls -> 执行工具 -> bubble_break -> 第二轮吐正文。"""
        round_no = {"n": 0}

        def fake_create(**kwargs):
            round_no["n"] += 1
            if round_no["n"] == 1:
                return iter([
                    SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="稍等我看下", tool_calls=None))]),
                    SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(
                        content=None,
                        tool_calls=[SimpleNamespace(index=0, id="tc_1", function=SimpleNamespace(name="echo_tool", arguments='{"q":'))],
                    ))]),
                    SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(
                        content=None,
                        tool_calls=[SimpleNamespace(index=0, id=None, function=SimpleNamespace(name=None, arguments='"ok"}'))],
                    ))]),
                ])
            return iter([
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="查好了：ok", tool_calls=None))]),
            ])

        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))
        runtime = LLMRuntime(chat_client=fake_client, bg_client=fake_client, embed_client=fake_client)
        reg = ToolRegistry()
        reg.register(ToolSpec(
            name="echo_tool",
            description="echo",
            parameters={"type": "object", "properties": {"q": {"type": "string"}}},
            status_label="查询中…",
            handler=lambda args, ctx: {"ok": True, "echo": args.get("q")},
        ))
        events = list(runtime.stream_turn(
            [{"role": "user", "content": "帮我查"}],
            registry=reg,
            tool_ctx=ToolContext(),
        ))
        self.assertEqual([e["type"] for e in events], ["delta", "status", "tool_trace", "bubble_break", "delta"])
        self.assertEqual(events[0]["text"], "稍等我看下")
        self.assertEqual(events[-1]["text"], "查好了：ok")


class BubblesAndTtsConsistencyTests(unittest.TestCase):
    def test_bubbles_matches_inline_and_multiline_markers(self):
        self.assertEqual(bubbles.split_messages("第一句@@@第二句"), ["第一句", "第二句"])
        self.assertEqual(bubbles.split_messages("一\n@@@\n二\n@@@\n三\n@@@\n四"), ["一", "二", "三\n四"])
        self.assertNotIn("@@@", bubbles.clean_reply("早安@@@今天天气不错"))

    def test_tts_clean_strips_marker_and_does_not_rewrite_words(self):
        cleaned = tts.clean_for_speech("早安@@@**今天**去公园吧 https://example.com")
        self.assertNotIn("@@@", cleaned)
        self.assertNotIn("**", cleaned)
        self.assertNotIn("https://", cleaned)
        self.assertIn("早安", cleaned)
        self.assertIn("今天去公园吧", cleaned)


if __name__ == "__main__":
    unittest.main()
