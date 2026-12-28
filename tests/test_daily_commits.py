"""Planning tests for the daily commit gardener."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "daily_commits.py"


def load_module():
    spec = importlib.util.spec_from_file_location("daily_commits", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["daily_commits"] = mod
    spec.loader.exec_module(mod)
    return mod


dc = load_module()


class DailyCommitsPlanTests(unittest.TestCase):
    def test_commit_count_in_range(self):
        day = date(2026, 3, 4)
        n = dc.commit_count_for(day)
        self.assertGreaterEqual(n, dc.MIN_COMMITS)
        self.assertLessEqual(n, dc.MAX_COMMITS)

    def test_commit_count_stable_for_same_day(self):
        day = date(2026, 6, 15)
        self.assertEqual(dc.commit_count_for(day), dc.commit_count_for(day))

    def test_commit_count_varies_across_days(self):
        counts = {
            dc.commit_count_for(date(2026, 1, 1) + timedelta(days=i)) for i in range(40)
        }
        self.assertGreater(len(counts), 1)

    def test_rest_days_are_one_or_two_per_week(self):
        monday = date(2026, 4, 6)
        rests = dc.rest_weekdays_for_week(monday)
        self.assertEqual(rests, dc.rest_weekdays_for_week(monday + timedelta(days=3)))
        self.assertGreaterEqual(len(rests), 1)
        self.assertLessEqual(len(rests), 2)
        self.assertTrue(rests <= set(range(1, 8)))

    def test_week_has_work_and_rest(self):
        start = date(2026, 4, 6)
        rest_flags = [dc.is_rest_day(start + timedelta(days=i)) for i in range(7)]
        self.assertTrue(any(rest_flags))
        self.assertTrue(any(not flag for flag in rest_flags))

    def test_plan_rest_day_has_zero_commits(self):
        start = date(2026, 4, 6)
        rest_day = next(
            start + timedelta(days=i)
            for i in range(7)
            if dc.is_rest_day(start + timedelta(days=i))
        )
        plan = dc.plan_for(rest_day)
        self.assertTrue(plan["is_rest_day"])
        self.assertEqual(plan["commit_count"], 0)


if __name__ == "__main__":
    unittest.main()
