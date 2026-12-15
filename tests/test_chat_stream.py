"""Regression tests for V2 streaming chat, tool loop events, and failure handling."""

import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parents[1]))

from app.controllers.chat_controller import chat_stream
from app.controllers.schema import ChatIn
from app.services.chat_service import EmptyReply
from app.utils import bubbles


class ChatStreamV2Tests(unittest.TestCase):
    def test_stream_forwards_status_tool_trace_bubble_break_and_strips_markers(self):
        committed = []
        spoken = []

        class Service:
            def prepare(self, question, multi_message=False, attachments=None):
                return [{"role": "user", "content": question}], []

            def stream_turn(self, messages, client_location=None):
                yield {"type": "delta", "text": "等我帮你看看"}
                yield {"type": "status", "label": "看看天气…"}
                yield {"type": "tool_trace", "items": [{"name": "get_weather", "ok": True, "summary": "成都 晴 18°C"}]}
                yield {"type": "bubble_break"}
                yield {"type": "delta", "text": "成都今天晴@@@记得带墨镜"}

            def commit_delivered_turn(self, user_msg, raw_reply):
                clean = bubbles.clean_reply(raw_reply)
                committed.append((user_msg, clean))
                return clean

            def extract_turn_background(self, user_msg, clean_reply):
                return ""

            def speak_stream(self, reply_text):
                spoken.append(reply_text)
                yield b"mp3chunk"

        request = SimpleNamespace(state=SimpleNamespace(uid=""))

        async def collect(response):
            return [json.loads(chunk.removeprefix("data: ")) async for chunk in response.body_iterator]

        with patch("app.controllers.chat_controller._require_keys"), \
             patch("app.controllers.chat_controller._quota_gate", return_value=""), \
             patch("app.controllers.chat_controller.svc", return_value=Service()), \
             patch("app.services.worker.submit") as submit, \
             patch("app.services.quota.spend") as spend, \
             patch("app.config.TTS_ENABLED", True), \
             patch("app.config.TTS_API_KEY", "test-tts"):
            response = chat_stream(ChatIn(message="成都天气咋样"), request)
            events = asyncio.run(collect(response))

        types = [e["type"] for e in events]
        self.assertEqual(types, [
            "meta", "delta", "status", "tool_trace", "bubble_break", "delta", "done", "audio", "audio_end",
        ])
        self.assertEqual(len(committed), 1)
        self.assertNotIn("@@@", committed[0][1], "落库正文绝不能残留 @@@ 分隔符")
        self.assertNotIn("@@@", spoken[0], "送进 TTS 的正文绝不能残留 @@@ 分隔符")
        submit.assert_called_once()
        spend.assert_called_once()

    def test_empty_stream_reports_error_without_saving_or_spending(self):
        class Service:
            def prepare(self, question, multi_message=False, attachments=None):
                return [], []

            def stream_turn(self, messages, client_location=None):
                return iter(())

            def commit_delivered_turn(self, user_msg, raw_reply):
                raise EmptyReply("empty")

            def extract_turn_background(self, user_msg, clean_reply):
                return ""

        request = SimpleNamespace(state=SimpleNamespace(uid=""))

        async def collect(response):
            return [json.loads(chunk.removeprefix("data: ")) async for chunk in response.body_iterator]

        with patch("app.controllers.chat_controller._require_keys"), \
             patch("app.controllers.chat_controller._quota_gate", return_value=""), \
             patch("app.controllers.chat_controller.svc", return_value=Service()), \
             patch("app.services.worker.submit") as submit, \
             patch("app.services.quota.spend") as spend:
            response = chat_stream(ChatIn(message="你好"), request)
            events = asyncio.run(collect(response))

        self.assertEqual([e["type"] for e in events], ["meta", "error"])
        submit.assert_not_called()
        spend.assert_not_called()

    def test_connection_failure_reports_error_without_leaking_raw_exception(self):
        class Service:
            def prepare(self, question, multi_message=False, attachments=None):
                return [], []

            def stream_turn(self, messages, client_location=None):
                yield {"type": "delta", "text": "部分回答"}
                raise ConnectionError("TLS secret trace")

        request = SimpleNamespace(state=SimpleNamespace(uid=""))

        async def collect(response):
            return [json.loads(chunk.removeprefix("data: ")) async for chunk in response.body_iterator]

        with patch("app.controllers.chat_controller._require_keys"), \
             patch("app.controllers.chat_controller._quota_gate", return_value=""), \
             patch("app.controllers.chat_controller.svc", return_value=Service()), \
             patch("app.services.quota.spend") as spend:
            response = chat_stream(ChatIn(message="你好"), request)
            events = asyncio.run(collect(response))

        self.assertEqual([e["type"] for e in events], ["meta", "delta", "error"])
        self.assertIn("连接", events[-1]["message"])
        self.assertNotIn("TLS secret trace", events[-1]["message"])
        spend.assert_not_called()


if __name__ == "__main__":
    unittest.main()
