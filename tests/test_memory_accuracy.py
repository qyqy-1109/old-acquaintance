"""Focused regressions for date accuracy and V2 offline memory audit."""

import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from app.domain.memory import KIND_CONSTRAINT, MemoryStore
from app.storage.db import Database
from app.utils.clock import find_date


class MemoryAccuracyTests(unittest.TestCase):
    def test_explicit_relative_year_is_not_lost(self):
        now = dt.datetime(2026, 9, 23, 20, 0)
        self.assertEqual(find_date("去年9月20日去了医院", now), dt.date(2025, 9, 20))
        self.assertEqual(find_date("前年9月20日去了医院", now), dt.date(2024, 9, 20))
        self.assertEqual(find_date("明年9月20日要去医院", now), dt.date(2027, 9, 20))
        self.assertEqual(find_date("去年12月31日", now), dt.date(2025, 12, 31))

    def test_old_month_day_in_past_event_stays_in_current_year(self):
        now = dt.datetime(2026, 9, 23, 20, 0)
        self.assertEqual(find_date("用户1月2日去了医院", now), dt.date(2026, 1, 2))

    def test_v2_memory_audit_flags_missing_vectors_and_constraint_overflow(self):
        with tempfile.TemporaryDirectory() as d:
            db = Database(os.path.join(d, "memory_v2.db"))
            try:
                store = MemoryStore(db, max_constraints=2)
                store.add_memory("不要推荐花生", kind=KIND_CONSTRAINT, vec=None)
                store.add_memory("不要发长语音", kind=KIND_CONSTRAINT, vec=[1.0, 0.0])
                store.add_memory("周三早会不打扰", kind=KIND_CONSTRAINT, vec=[0.0, 1.0])
                codes = {i["code"] for i in store.audit()}
                self.assertIn("missing_vectors", codes)
                self.assertIn("constraints_overflow", codes)
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
