"""离线零成本记忆体检与 llmjson no_think 回退守卫（零外部 HTTP 客户端依赖）。"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from openai import BadRequestError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.memory import MemoryStore
from app.storage.db import Database
from app.utils.llmjson import chat_json


def _bad_request(body: dict) -> BadRequestError:
    err = BadRequestError.__new__(BadRequestError)
    Exception.__init__(err, str(body))
    err.status_code = 400
    err.body = body
    return err


def _ok_resp(content: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class MemoryCheckAndLlmJsonTests(unittest.TestCase):
    def test_offline_audit_never_requires_network(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(os.path.join(d, "memory_v2.db"))
            try:
                store = MemoryStore(db)
                self.assertEqual(store.audit(), [])
                store.add_memory("无向量测试条目", vec=None)
                issues = store.audit()
                self.assertEqual(len(issues), 1)
                self.assertEqual(issues[0]["code"], "missing_vectors")
            finally:
                db.close()

    def test_no_think_fallback_only_for_explicit_unsupported_parameter(self):
        seen_kwargs = []

        def fake_create(**kwargs):
            seen_kwargs.append(dict(kwargs))
            if len(seen_kwargs) == 1:
                raise _bad_request({"error": {"code": "1210", "message": "thinking is not supported"}})
            return _ok_resp('{"ok": true}')

        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))
        data, err = chat_json(client, "test", [{"role": "user", "content": "test"}], no_think=True)
        self.assertEqual(data, {"ok": True})
        self.assertEqual(err, "")
        self.assertEqual(len(seen_kwargs), 2)
        self.assertIn("extra_body", seen_kwargs[0])
        self.assertNotIn("extra_body", seen_kwargs[1])

    def test_other_bad_request_does_not_trigger_thinking_fallback(self):
        seen_kwargs = []

        def fake_create(**kwargs):
            seen_kwargs.append(dict(kwargs))
            raise _bad_request({"error": {"code": "invalid_temperature", "message": "temperature out of range"}})

        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))
        data, err = chat_json(client, "test", [{"role": "user", "content": "test"}], no_think=True)
        self.assertIsNone(data)
        self.assertIn("invalid_temperature", err)
        self.assertEqual(len(seen_kwargs), 1)


if __name__ == "__main__":
    unittest.main()
