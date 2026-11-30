from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from jobpilot.store import Store


def at(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "jobs.sqlite3"
        self.store = Store(self.path)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_seen_timestamp_does_not_change_when_listing_is_updated(self):
        with patch("jobpilot.store._now", return_value=at("2026-11-28T12:00:00+00:00")):
            self.store.upsert_jobs([{"id": "one", "title": "Old", "source_updated_at": "2026-11-27"}])
        with patch("jobpilot.store._now", return_value=at("2026-11-29T12:00:00+00:00")):
            self.store.upsert_jobs([{"id": "one", "title": "New", "source_updated_at": "2026-11-29"}])
        jobs = self.store.list_jobs()
        self.assertEqual(len(jobs), 1)
        self.assertTrue(jobs[0]["first_seen_at"].startswith("2026-11-28"))
        self.assertTrue(jobs[0]["last_seen_at"].startswith("2026-11-29"))
        self.assertEqual(jobs[0]["title"], "New")

    def test_uncertain_failed_blocked_and_submitted_never_automatically_retry(self):
        for status in ("uncertain", "failed", "blocked", "submitted"):
            self.store.upsert_jobs([{"id": status}])
            self.assertTrue(self.store.claim(status))
            self.store.finish(status, status, {"reason": "test"})
            self.store.upsert_jobs([{"id": status, "title": "updated"}])
            self.assertFalse(self.store.claim(status))
        self.assertEqual(self.store.pending(), [])
        self.assertEqual(self.store.attempts_today(), 4)

    def test_claim_survives_restart_without_finish(self):
        self.store.upsert_jobs([{"id": "one"}])
        self.assertTrue(self.store.claim("one"))
        with Store(self.path) as second:
            self.assertFalse(second.claim("one"))
            self.assertEqual(second.pending(), [])

    def test_concurrent_claim_only_one_wins(self):
        self.store.upsert_jobs([{"id": "one"}])
        gate = threading.Barrier(2)
        def claim(_):
            with Store(self.path) as own:
                gate.wait(timeout=5)
                return own.claim("one")
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, range(2)))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.store.attempts_today(), 1)

    def test_daily_cap_is_atomic_across_different_jobs(self):
        self.store.upsert_jobs([{"id": "one"}, {"id": "two"}])
        gate = threading.Barrier(2)
        def claim(job_id):
            with Store(self.path) as own:
                gate.wait(timeout=5)
                return own.claim(job_id, daily_limit=1)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, ["one", "two"]))
        self.assertEqual(sorted(results), [False, True])
        self.assertEqual(self.store.attempts_today(), 1)
        self.assertEqual(len(self.store.pending()), 1)

    def test_cap_uses_edmonton_calendar_day_not_utc_day(self):
        self.store.upsert_jobs([{"id": "one"}, {"id": "two"}])
        # Both UTC instants are Nov 29 in Edmonton (UTC-7 in November).
        with patch("jobpilot.store._now", return_value=at("2026-11-29T23:00:00+00:00")):
            self.assertTrue(self.store.claim("one", daily_limit=1))
        with patch("jobpilot.store._now", return_value=at("2026-11-30T05:00:00+00:00")):
            self.assertEqual(self.store.attempts_today(), 1)
            self.assertFalse(self.store.claim("two", daily_limit=1))
        with patch("jobpilot.store._now", return_value=at("2026-11-30T07:00:00+00:00")):
            self.assertEqual(self.store.attempts_today(), 0)
            self.assertTrue(self.store.claim("two", daily_limit=1))

    def test_preview_cannot_change_application_state(self):
        self.store.upsert_jobs([{"id": "one"}])
        with self.assertRaises(ValueError):
            self.store.finish("one", "preview", {})
        self.assertEqual(self.store.attempts_today(), 0)
        self.assertEqual(len(self.store.pending()), 1)

    def test_finish_requires_claim_and_cannot_rewrite_terminal_status(self):
        self.store.upsert_jobs([{"id": "one"}])
        with self.assertRaises(ValueError):
            self.store.finish("one", "submitted", {})
        self.assertTrue(self.store.claim("one"))
        self.store.finish("one", "uncertain", {})
        with self.assertRaises(ValueError):
            self.store.finish("one", "submitted", {})


if __name__ == "__main__":
    unittest.main()
