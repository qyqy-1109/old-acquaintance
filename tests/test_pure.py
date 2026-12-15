# -*- coding: utf-8 -*-
"""V2 纯函数底座回归集：时间解析、JSON 容错、气泡切分、TTS 清洗、定位探针、限流与后台队列。"""

from __future__ import annotations

import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

from app.services import layer_health, quota, worker
from app.utils import bubbles, clock, envfile, geo, jsonfile, llmjson, places, tts, weather


class ClockTests(unittest.TestCase):
    def test_find_date_and_fix_impossible_time(self):
        now = dt.datetime(2026, 9, 23, 19, 50)
        self.assertEqual(clock.find_date("明天去看牙", now), dt.date(2026, 9, 24))
        self.assertEqual(clock.find_date("2026-12-18 体检", now), dt.date(2026, 12, 18))
        fixed = clock.fix_impossible_time("2026年9月23日晚上九点半已经不疼了", now)
        self.assertIn("9月22日", fixed)

    def test_day_part(self):
        self.assertEqual(clock.day_part(dt.datetime(2026, 9, 23, 7, 0)), "早上")
        self.assertEqual(clock.day_part(dt.datetime(2026, 9, 23, 14, 0)), "下午")
        self.assertEqual(clock.day_part(dt.datetime(2026, 9, 23, 21, 0)), "晚上")


class LlmJsonTests(unittest.TestCase):
    def test_parse_json_recovers_fences_think_blocks_and_truncated_tails(self):
        self.assertEqual(llmjson.parse_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(
            llmjson.parse_json('<think>先想一下 {not json}</think>\n{"facts": ["ok"]}'),
            {"facts": ["ok"]},
        )
        self.assertEqual(llmjson.parse_json('{"facts": ["a", "b"'), {"facts": ["a", "b"]})
        self.assertIsNone(llmjson.parse_json("not json at all"))

    def test_chat_json_retries_with_folded_system_for_system_dropping_proxies(self):
        from types import SimpleNamespace

        seen_messages = []

        class _FakeCompletions:
            def create(self, **kw):
                seen_messages.append(kw["messages"])
                # 模拟吞掉 role=system 的代理：有 system 时返回闲聊文本，合并进 user 后返回合法 JSON
                has_sys = any(m.get("role") == "system" for m in kw["messages"])
                text = "这是普通评论" if has_sys else '{"facts": ["爱吃草莓"]}'
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])

        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))
        data, err = llmjson.chat_json(
            fake_client,
            "fake-model",
            [{"role": "system", "content": "只返回JSON"}, {"role": "user", "content": "对方：我爱吃草莓"}],
            retries=1,
        )
        self.assertEqual(err, "")
        self.assertEqual(data, {"facts": ["爱吃草莓"]})
        self.assertEqual(len(seen_messages), 2)
        self.assertTrue(all(m["role"] != "system" for m in seen_messages[1]))
        self.assertIn("只返回JSON", seen_messages[1][0]["content"])


class GeoAndWeatherUtilsTests(unittest.TestCase):
    def test_geo_probe_script_is_pure_ascii(self):
        script = Path(geo._script_path())
        self.assertTrue(script.exists())
        raw = script.read_bytes()
        raw.decode("ascii")  # Windows PowerShell 5.1 要求纯 ASCII

    def test_weather_adcode_lookup_and_places_distance(self):
        self.assertEqual(weather.adcode_for("成都市"), "510100")
        self.assertEqual(weather.adcode_for("浙江"), "330100")
        self.assertIsNone(weather.adcode_for("不存在的地方"))
        self.assertEqual(places.how_far(80), "约百米内")
        self.assertEqual(places.how_far(500), "步行几分钟")


class InfrastructureUtilsTests(unittest.TestCase):
    def test_envfile_and_jsonfile_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            envp = os.path.join(d, ".env")
            Path(envp).write_text('FOO="bar"\n# comment\nNUM=42\n', encoding="utf-8")
            parsed = envfile.read(envp)
            self.assertEqual(parsed["FOO"], "bar")
            self.assertEqual(parsed["NUM"], "42")

            jp = os.path.join(d, "a.json")
            jsonfile.write_json_atomic(jp, {"ok": True})
            self.assertTrue(Path(jp).exists())

    def test_worker_serial_execution_and_flush(self):
        order = []
        worker.submit("u1", lambda x: order.append(x), 1)
        worker.submit("u1", lambda x: order.append(x), 2)
        self.assertTrue(worker.flush(timeout=5))
        self.assertEqual(order, [1, 2])

    def test_layer_health_four_v2_layers(self):
        layer_health.clear()
        layer_health.mark("u1", "tools", "ok", "已调用")
        snap = layer_health.snapshot("u1")
        self.assertEqual(set(snap.keys()), {"memory_write", "summary", "recall", "tools"})
        self.assertEqual(snap["tools"]["status"], "ok")
        self.assertIsNone(layer_health.mark("u1", "growth", "ok"))

    def test_quota_check_and_spend(self):
        ok, _ = quota.check("pure-test-user")
        self.assertTrue(ok)
        quota.spend("pure-test-user")

    def test_bubbles_and_tts_trim(self):
        self.assertEqual(bubbles.split_messages("甲@@@乙@@@丙"), ["甲", "乙", "丙"])
        trimmed = tts.trim_for_speech("第一句话很短。第二句话也还行。第三句话超过字数了。", 16)
        self.assertLessEqual(len(trimmed), 16)


if __name__ == "__main__":
    unittest.main()
