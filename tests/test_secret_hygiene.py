"""Secret hygiene and safe degradation checks for V2."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from app import config
from app.domain.kernel import DEFAULT_KERNEL, KernelStore
from app.utils import settings_store, weather


class SecretHygieneTests(unittest.TestCase):
    def test_keys_status_never_exposes_plaintext_secrets(self):
        status = config.keys_status()
        for key in settings_store.SECRET_KEYS:
            item = status["values"].get(key)
            self.assertIsNotNone(item, f"missing secret key status: {key}")
            self.assertNotIn("value", item, f"secret key {key} must never expose raw value")
            self.assertIn("masked", item)

    def test_corrupt_kernel_file_is_quarantined_and_falls_back_safely(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "kernel.json"
            path.write_text("{broken json", encoding="utf-8")
            store = KernelStore(directory)
            self.assertEqual(store.name, DEFAULT_KERNEL["name"])
            self.assertTrue(any(Path(directory).glob("kernel.json.corrupt.*")))

    def test_weather_failure_degrades_with_warning_without_raising(self):
        def boom(url, timeout=5):
            raise TimeoutError("weather timeout")

        with self.assertLogs("app.weather", level="WARNING") as captured:
            res = weather.query_weather("成都", "test-key", cache={}, opener=boom)
        self.assertFalse(res["ok"])
        self.assertTrue(any("weather timeout" in line or "请求失败" in line for line in captured.output))


if __name__ == "__main__":
    unittest.main()
