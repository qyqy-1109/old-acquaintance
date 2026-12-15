"""V2 settings, kernel, world, sessions, media upload, and export API tests."""

import io
import os
import tempfile
import unittest
import zipfile
from contextlib import ExitStack
from unittest.mock import patch

from app import config
from app.controllers import settings_controller
from app.domain.memory import MemoryStore
from app.storage.db import Database
from app.utils import settings_store


class SettingsStoreTests(unittest.TestCase):
    def test_save_load_mask_clear_including_vision_keys(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "settings.json")
            settings_store.save(path, {
                "WB_API_KEY": "sk-1234567890",
                "WB_VISION_API_KEY": "sk-vis-987654",
                "WB_VISION_MODEL": "qwen-vl-max",
                "WB_MODEL": "m",
            })
            loaded = settings_store.load(path)
            self.assertEqual(loaded["WB_MODEL"], "m")
            self.assertEqual(loaded["WB_VISION_MODEL"], "qwen-vl-max")
            self.assertIn("WB_VISION_API_KEY", settings_store.SECRET_KEYS)
            self.assertNotIn("WB_EMOTION_API_KEY", settings_store.KEYS)
            self.assertEqual(settings_store.mask("sk-1234567890"), "sk-1…7890")
            settings_store.save(path, {}, clear=["WB_API_KEY"])
            self.assertNotIn("WB_API_KEY", settings_store.load(path))

    def test_validate_rejects_bad_url_and_unknown_key(self):
        with self.assertRaises(Exception):
            settings_controller._validate({"WB_BASE_URL": "ftp://example.com"}, [])
        with self.assertRaises(Exception):
            settings_controller._validate({"WB_EMOTION_API_KEY": "legacy"}, [])


class MessageStoreTests(unittest.TestCase):
    def test_session_message_edit_delete_and_pop(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(os.path.join(d, "memory_v2.db"))
            store = MemoryStore(db)
            try:
                store.append_turn("你好", "你好呀")
                items = {item["id"]: item for item in store.sessions()["items"]}
                self.assertEqual(items["default"]["title"], "你好")
                store.rename_session("default", "自定义标题")
                self.assertEqual(store.sessions()["items"][0]["title"], "自定义标题")
                store.edit_message("default", 1, "改过的回复")
                self.assertEqual(store.session_messages("default")[1]["content"], "改过的回复")
                self.assertFalse(store.replace_last_assistant(99, "错序号", session_id="default"))
                self.assertTrue(store.replace_last_assistant(1, "原子替换后的回复", session_id="default"))
                self.assertEqual(store.session_messages("default")[1]["content"], "原子替换后的回复")
                user_msg = store.pop_last_assistant_and_get_user("default")
                self.assertEqual(user_msg, "你好")
                self.assertEqual(store.session_messages("default"), [])
                store.append_turn("第二句", "第二句回复")
                store.delete_message("default", 0)
                rem = store.session_messages("default")
                self.assertEqual(len(rem), 1)
                self.assertEqual(rem[0]["seq"], 0)
                self.assertEqual(rem[0]["content"], "第二句回复")
            finally:
                db.close()


class V2ApiSmokeTests(unittest.TestCase):
    def test_health_kernel_world_loops_sessions_media_and_export(self):
        with tempfile.TemporaryDirectory() as d:
            with ExitStack() as stack:
                for name, value in {
                    "DATA_DIR": d,
                    "API_KEY": "",
                    "CHAT_API_KEY": "",
                    "EMBED_API_KEY": "",
                    "VISION_API_KEY": "",
                    "VISION_BASE_URL": "",
                    "VISION_MODEL": "",
                    "AMAP_KEY": "",
                    "AMAP_CITY": "",
                    "TTS_ENABLED": False,
                }.items():
                    stack.enter_context(patch.object(config, name, value))
                from fastapi.testclient import TestClient
                from app.main import app
                from app.services import registry

                registry.close_all()
                with TestClient(app, client=("127.0.0.1", 50000)) as client:
                    health = client.get("/api/healthz").json()
                    self.assertFalse(health["keys_ready"])
                    self.assertEqual(health["version"], "2.0")
                    self.assertEqual(set(health["layers"]["layers"].keys()),
                                     {"memory_write", "summary", "recall", "tools"})

                    # 旧演人路由必须彻底 404
                    for dead_path in ("/api/life", "/api/relationship", "/api/pending",
                                      "/api/greeting", "/api/persona"):
                        self.assertEqual(client.get(dead_path).status_code, 404, dead_path)

                    # 极简内核更新
                    upd = client.put("/api/kernel", json={
                        "name": "小满",
                        "core": "直接、坦诚、留白。",
                        "principles": ["不编造事实", "需要时调工具"],
                    })
                    self.assertEqual(upd.status_code, 200)
                    self.assertEqual(client.get("/api/kernel").json()["name"], "小满")

                    # 未完话头增与结案
                    lp = client.post("/api/loops", json={"topic": "周五体检", "summary": "早上空腹"})
                    self.assertEqual(lp.status_code, 200)
                    lid = lp.json()["item"]["id"]
                    self.assertEqual(len(client.get("/api/loops").json()["items"]), 1)
                    self.assertEqual(client.post(f"/api/loops/{lid}/close", json={}).status_code, 200)
                    self.assertEqual(client.get("/api/loops").json()["items"], [])

                    # 世界书增查删
                    w = client.post("/api/world", json={
                        "subject": "年糕", "aliases": ["橘猫"], "content": "年糕是一只圆滚滚的橘猫。",
                    })
                    self.assertEqual(w.status_code, 200)
                    found = client.get("/api/search", params={"q": "年糕"}).json()
                    self.assertTrue(found["world"])

                    # 媒体上传（图片）
                    up = client.post(
                        "/api/media/upload",
                        files={"file": ("cat.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
                    )
                    self.assertEqual(up.status_code, 200)
                    self.assertEqual(up.json()["item"]["kind"], "image")

                    # 未配 Key 拦住聊天
                    self.assertEqual(client.post("/api/chat", json={"message": "hi"}).status_code, 503)

                    # 会话管理
                    created = client.post("/api/sessions", json={"title": "第二段"})
                    self.assertEqual(created.status_code, 200)
                    sid = created.json()["current"]
                    self.assertEqual(client.patch(f"/api/sessions/{sid}", json={"title": "改名"}).status_code, 200)
                    self.assertEqual(client.delete(f"/api/sessions/{sid}").status_code, 200)

                    # 导出 V2 ZIP
                    exported = client.get("/api/export")
                    self.assertEqual(exported.status_code, 200)
                    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
                        names = archive.namelist()
                        self.assertIn("memory_v2.db", names)
                        self.assertIn("kernel.json", names)
                        self.assertNotIn("settings.json", names)
                        self.assertNotIn("life.json", names)
                        self.assertNotIn("relationship.json", names)
                registry.close_all()


if __name__ == "__main__":
    unittest.main()
