# -*- coding: utf-8 -*-
"""V2 真实 ChatService 全链路单测（真实 SQLite / Stores / ToolRegistry，仅 mock LLM 网络层）。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

from app import config
from app.domain.memory import KIND_CONSTRAINT, KIND_FACT
from app.main import app
from app.services import auth, registry, worker
from app.services.chat_service import ChatService, EmptyReply
from app.services.llm import LLMRuntime

VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24


class ChatServiceRealTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.data_dir = self._tmp.name
        self._stack = ExitStack()
        self.addCleanup(self._stack.close)

        for name, value in {
            "DATA_DIR": self.data_dir,
            "AUTH_REQUIRED": False,
            "AUTO_EXTRACT": True,
            "AMAP_KEY": "",
            "TTS_ENABLED": False,
            "TTS_API_KEY": "",
            "VISION_API_KEY": "",
            "VISION_BASE_URL": "",
            "VISION_MODEL": "",
            "API_KEY": "test-chat-key",
            "CHAT_API_KEY": "test-chat-key",
            "EMBED_API_KEY": "test-embed-key",
        }.items():
            self._stack.enter_context(patch.object(config, name, value))
        auth._invalidate_required_cache()
        self.addCleanup(auth._invalidate_required_cache)

    def _build_service(
        self,
        *,
        stream_fn=None,
        json_fn=None,
        text_fn=None,
        embed_fn=None,
    ) -> ChatService:
        fake_client = SimpleNamespace()
        llm = LLMRuntime(
            chat_client=fake_client,
            bg_client=fake_client,
            embed_client=fake_client,
            vision_client=None,
        )
        llm.stream_turn = stream_fn or (lambda msgs, **kw: iter([{"type": "delta", "text": "默认回复"}]))
        llm.json_call = json_fn or (lambda msgs: ({"facts": [], "constraints": [], "open_loops": [], "drop": []}, ""))
        llm.text_call = text_fn or (lambda msgs: "")
        llm.embed = embed_fn or (lambda texts: [[1.0, 0.0, 0.0] for _ in texts])

        service = ChatService(llm=llm)
        self.addCleanup(service.close)
        return service

    def test_prepare_worldbook_match_image_attachment_and_pinned_session(self):
        service = self._build_service()
        service.world.add("年糕是一只爱晒太阳的胖橘猫。", subject="年糕", aliases=["橘猫"])
        img = service.media.save("cat.png", "image/png", VALID_PNG)

        sid_a = service.store.session
        service.store.append_turn("会话A的历史提问", "会话A的历史回答", session_id=sid_a)

        sid_b = service.new_session("会话B")["current"]
        service.store.append_turn("会话B绝不能泄露", "会话B的私密回答", session_id=sid_b)
        self.assertEqual(service.store.session, sid_b)

        messages, recalled = service.prepare(
            "你看我家橘猫在这张图里干嘛呢",
            attachments=[img["id"]],
            session_id=sid_a,
        )

        self.assertEqual(len(recalled), 1)
        self.assertEqual(recalled[0]["kind"], "world")
        self.assertEqual(recalled[0]["subject"], "年糕")
        self.assertIn("年糕是一只爱晒太阳的胖橘猫", messages[0]["content"])

        all_history = [m["content"] for m in messages[1:-1]]
        self.assertIn("会话A的历史提问", all_history)
        self.assertIn("会话A的历史回答", all_history)
        self.assertNotIn("会话B绝不能泄露", all_history)
        self.assertNotIn("会话B的私密回答", all_history)

        last_user = messages[-1]["content"]
        self.assertIn(img["id"], last_user)
        self.assertIn("附件图片", last_user)
        self.assertIn("cat.png", last_user)
        self.assertIn("view_image", service.tools.names())

    def test_commit_delivered_turn_normal_and_empty_reply_protection(self):
        service = self._build_service()
        sid = service.store.session

        clean = service.commit_delivered_turn("早安", "早呀@@@今天天气不错", session_id=sid)
        self.assertNotIn("@@@", clean)
        self.assertIn("早呀", clean)
        self.assertIn("今天天气不错", clean)

        msgs = service.session_messages(sid)
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["role"], "user")
        self.assertEqual(msgs[0]["content"], "早安")
        self.assertEqual(msgs[1]["role"], "assistant")
        self.assertEqual(msgs[1]["content"], clean)

        snap_before = dict(service._last_turn_snapshot)
        self.assertEqual(snap_before["session"], sid)
        self.assertEqual(snap_before["user"], "早安")
        self.assertEqual(snap_before["assistant"], clean)
        self.assertIsInstance(snap_before["ts"], float)

        for empty_raw in ("", "   \n\t  ", "@@@\n@@@"):
            with self.assertRaises(EmptyReply):
                service.commit_delivered_turn("无效轮次", empty_raw, session_id=sid)

        self.assertEqual(len(service.session_messages(sid)), 2)
        self.assertEqual(service._last_turn_snapshot, snap_before)

    def test_mid_flight_session_switch_isolation(self):
        service = self._build_service(
            json_fn=lambda _msgs: (
                {
                    "facts": ["用户在A会话里提到喜欢冷萃咖啡"],
                    "constraints": [],
                    "open_loops": [],
                    "drop": [],
                },
                "",
            ),
            text_fn=lambda _msgs: "A会话前几轮聊了咖啡和安排。",
        )
        # 缩小阈值使第 4 轮（8 条消息）即可触发滚动摘要
        service.extractor.window = 2
        service.extractor.summarize_every = 2

        sid_a = service.store.session
        for idx in range(1, 4):
            service.store.append_turn(f"A问题{idx}", f"A回答{idx}", session_id=sid_a)

        sid_b = service.new_session("B会话")["current"]
        service.store.append_turn("B独有问题", "B独有回答", session_id=sid_b)

        # 模拟生成期间用户切走活跃会话到 sid_b
        service.store.select_session(sid_b)
        self.assertEqual(service.store.session, sid_b)

        clean = service.commit_delivered_turn("A第4轮问题", "A第4轮回答", session_id=sid_a)
        note = service.extract_turn_background("A第4轮问题", clean, session_id=sid_a)
        self.assertIn("事实+1", note)

        # 活跃指针仍停留在 sid_b，且 sid_b 消息与摘要完全不受污染
        self.assertEqual(service.store.session, sid_b)
        msgs_b = service.session_messages(sid_b)
        self.assertEqual([m["content"] for m in msgs_b], ["B独有问题", "B独有回答"])
        self.assertEqual(service.store.get_summary(sid_b), ("", 0))

        # sid_a 收到新消息、滚动摘要，且提取出的记忆打上了 sid_a 标签
        msgs_a = service.session_messages(sid_a)
        self.assertEqual(len(msgs_a), 8)
        self.assertEqual(msgs_a[-2]["content"], "A第4轮问题")
        self.assertEqual(msgs_a[-1]["content"], "A第4轮回答")

        summary_a, cursor_a = service.store.get_summary(sid_a)
        self.assertEqual(summary_a, "A会话前几轮聊了咖啡和安排。")
        self.assertEqual(cursor_a, 4)

        facts = service.store.list_memories(kind=KIND_FACT)
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["session"], sid_a)

    def test_regenerate_last_keeps_previous_reply_on_error_and_replaces_atomically_on_success(self):
        service = self._build_service()
        sid = service.store.session
        service.commit_delivered_turn("晚饭吃什么好", "可以吃番茄炒蛋", session_id=sid)

        # 1. LLM 抛异常：旧回复必须保留
        def _boom(_msgs, **_kw):
            raise RuntimeError("upstream 503")

        with patch.object(service.llm, "stream_turn", side_effect=_boom):
            with self.assertRaises(RuntimeError):
                service.regenerate_last()
        msgs_after_err = service.session_messages(sid)
        self.assertEqual([m["content"] for m in msgs_after_err], ["晚饭吃什么好", "可以吃番茄炒蛋"])

        # 2. LLM 返回空内容：旧回复仍必须保留
        with patch.object(service.llm, "stream_turn", return_value=iter([{"type": "delta", "text": "   "}])):
            with self.assertRaises(EmptyReply):
                service.regenerate_last()
        msgs_after_empty = service.session_messages(sid)
        self.assertEqual([m["content"] for m in msgs_after_empty], ["晚饭吃什么好", "可以吃番茄炒蛋"])

        # 3. LLM 成功：只原子替换最后一条助手回复，不重复写入用户提问
        with patch.object(service.llm, "stream_turn", return_value=iter([{"type": "delta", "text": "改吃清蒸鲈鱼吧"}])):
            res = service.regenerate_last()
        self.assertEqual(res["reply"], "改吃清蒸鲈鱼吧")
        msgs_after_ok = service.session_messages(sid)
        self.assertEqual(len(msgs_after_ok), 2)
        self.assertEqual(msgs_after_ok[0]["role"], "user")
        self.assertEqual(msgs_after_ok[0]["content"], "晚饭吃什么好")
        self.assertEqual(msgs_after_ok[1]["role"], "assistant")
        self.assertEqual(msgs_after_ok[1]["content"], "改吃清蒸鲈鱼吧")
        self.assertEqual(service._last_turn_snapshot["assistant"], "改吃清蒸鲈鱼吧")

    def test_chat_run_background_and_http_post_chat_submits_to_worker(self):
        extract_calls: list[list[dict]] = []

        def _fake_json(msgs):
            extract_calls.append(msgs)
            return ({"facts": ["用户喜欢喝白茶"], "constraints": [], "open_loops": [], "drop": []}, "")

        service = self._build_service(
            stream_fn=lambda _msgs, **_kw: iter([{"type": "delta", "text": "好呀，记下了"}]),
            json_fn=_fake_json,
        )

        # 1. run_background=False：只落库对话，不内联跑提取
        r_no_bg = service.chat("我先随便聊聊", run_background=False)
        self.assertEqual(r_no_bg["reply"], "好呀，记下了")
        self.assertEqual(len(extract_calls), 0)
        self.assertEqual(service.store.list_memories(), [])

        # 2. run_background=True：内联跑提取并落库记忆
        r_with_bg = service.chat("我平时很喜欢喝白茶", run_background=True)
        self.assertEqual(r_with_bg["reply"], "好呀，记下了")
        self.assertEqual(len(extract_calls), 1)
        self.assertEqual(len(service.store.list_memories(kind=KIND_FACT)), 1)

        # 3. POST /api/chat：真实 ChatService + 拦截 worker.submit 校验入队参数
        registry.close_all()
        sid = service.store.session
        with patch.object(registry, "get", return_value=service), \
             patch.object(worker, "submit") as mock_submit, \
             TestClient(app, client=("127.0.0.1", 50000)) as client:
            resp = client.post("/api/chat", json={"message": "HTTP同步对话测试"})

        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertEqual(body["reply"], "好呀，记下了")
        # POST /api/chat 传 run_background=False，不阻塞同步提炼，而是交给 worker.submit
        self.assertEqual(len(extract_calls), 1)
        mock_submit.assert_called_once_with(
            "",
            service.extract_turn_background,
            "HTTP同步对话测试",
            "好呀，记下了",
            session_id=sid,
        )
        registry.close_all()

    def test_run_command_and_mark_wrong_feedback_jsonl(self):
        service = self._build_service()

        # 初始空态检查
        self.assertIn("没有挂起", service.run_command("/loops"))
        self.assertIn("世界书为空", service.run_command("/world"))

        # 写入真实数据（带向量以便校验体检通过）
        service.store.add_memory("用户住在北京海淀", kind=KIND_FACT, vec=[1.0, 0.0])
        service.store.add_memory("对芒果过敏", kind=KIND_CONSTRAINT, explicit=True, vec=[0.0, 1.0])
        service.loops.upsert("牙医复查", "周六上午十点去复查", due_date="2026-12-20")
        added_out = service.run_command("/world add 年糕：一只胖橘猫")
        self.assertIn("已添加世界书条目", added_out)

        loops_out = service.run_command("/loops")
        self.assertIn("牙医复查", loops_out)
        self.assertIn("2026-12-20", loops_out)

        mem_out = service.run_command("/mem")
        self.assertIn("长期事实 1 条", mem_out)
        self.assertIn("硬约束 1 条", mem_out)
        self.assertIn("对芒果过敏", mem_out)
        self.assertIn("记忆体检通过", service.run_command("/mem check"))

        world_out = service.run_command("/world")
        self.assertIn("年糕", world_out)

        help_out = service.run_command("/help")
        for cmd in ("/mem", "/world", "/loops", "/clear", "/forget"):
            self.assertIn(cmd, help_out)

        # 反馈留证写入 feedback.jsonl
        service.commit_delivered_turn("帮我查个路线", "可以坐地铁")
        fb_msg = service.mark_wrong("路线说反了")
        self.assertIn("反馈", fb_msg)

        fb_path = Path(service.data_dir) / "feedback.jsonl"
        self.assertTrue(fb_path.is_file())
        lines = [json.loads(line) for line in fb_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["note"], "路线说反了")
        self.assertEqual(lines[0]["turn"]["user"], "帮我查个路线")
        self.assertEqual(lines[0]["turn"]["assistant"], "可以坐地铁")
        self.assertEqual(lines[0]["turn"]["session"], service.store.session)


if __name__ == "__main__":
    unittest.main()
