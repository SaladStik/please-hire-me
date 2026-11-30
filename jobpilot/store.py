"""SQLite job history and atomic, deliberately non-retrying application claims."""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone as dt_timezone
import json
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo


def _now() -> datetime:
    return datetime.now(dt_timezone.utc)


def _iso(value: datetime) -> str:
    return value.astimezone(dt_timezone.utc).isoformat(timespec="microseconds")


class Store:
    def __init__(self, path: str | Path, timezone: str = "America/Edmonton"):
        self.timezone = ZoneInfo(timezone)
        if str(path) != ":memory:":
            Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(Path(path).expanduser()) if str(path) != ":memory:" else ":memory:", timeout=10, isolation_level=None)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA busy_timeout=10000")
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                data_json TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                attempted_at TEXT,
                finished_at TEXT,
                details_json TEXT NOT NULL DEFAULT '{}'
            )
        """)
        self.connection.execute("CREATE INDEX IF NOT EXISTS jobs_attempted_at ON jobs(attempted_at)")

    def close(self) -> None:
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def upsert_jobs(self, jobs: list[dict]) -> None:
        timestamp = _iso(_now())
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            for job in jobs:
                if not isinstance(job.get("id"), str) or not job["id"]:
                    raise ValueError("each job must have a nonempty string id")
                self.connection.execute("""
                    INSERT INTO jobs (id, data_json, first_seen_at, last_seen_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        data_json=excluded.data_json,
                        last_seen_at=excluded.last_seen_at
                """, (job["id"], json.dumps(job, ensure_ascii=False), timestamp, timestamp))
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise

    @staticmethod
    def _job(row: sqlite3.Row) -> dict:
        job = json.loads(row["data_json"])
        job.update({key: row[key] for key in ("id", "first_seen_at", "last_seen_at", "status", "attempted_at", "finished_at")})
        job["details"] = json.loads(row["details_json"])
        return job

    def pending(self) -> list[dict]:
        rows = self.connection.execute("SELECT * FROM jobs WHERE status='pending' AND attempted_at IS NULL ORDER BY first_seen_at, id")
        return [self._job(row) for row in rows]

    def list_jobs(self) -> list[dict]:
        return [self._job(row) for row in self.connection.execute("SELECT * FROM jobs ORDER BY first_seen_at DESC, id")]

    def _day_bounds(self, now: datetime) -> tuple[str, str]:
        local_day = now.astimezone(self.timezone).date()
        start = datetime.combine(local_day, time.min, self.timezone)
        end = datetime.combine(local_day + timedelta(days=1), time.min, self.timezone)
        return _iso(start), _iso(end)

    def attempts_today(self) -> int:
        start, end = self._day_bounds(_now())
        return self.connection.execute("SELECT COUNT(*) FROM jobs WHERE attempted_at >= ? AND attempted_at < ?", (start, end)).fetchone()[0]

    def claim(self, job_id: str, daily_limit: int | None = None) -> bool:
        """Atomically reserve an actual attempt; an interrupted claim stays reserved.

        The daily cap counts reservations in the configured local calendar day.
        Never claim for previews. No automatic retries are supported, including
        after blocked, failed, uncertain, or interrupted attempts.
        """
        if daily_limit is not None and (not isinstance(daily_limit, int) or isinstance(daily_limit, bool) or daily_limit < 0):
            raise ValueError("daily_limit must be a nonnegative integer")
        self.connection.execute("BEGIN IMMEDIATE")
        try:
            now = _now()
            if daily_limit is not None:
                start, end = self._day_bounds(now)
                count = self.connection.execute("SELECT COUNT(*) FROM jobs WHERE attempted_at >= ? AND attempted_at < ?", (start, end)).fetchone()[0]
                if count >= daily_limit:
                    self.connection.rollback()
                    return False
            result = self.connection.execute("""
                UPDATE jobs SET status='in_progress', attempted_at=?, finished_at=NULL
                WHERE id=? AND status='pending' AND attempted_at IS NULL
            """, (_iso(now), job_id))
            claimed = result.rowcount == 1
            self.connection.commit()
            return claimed
        except BaseException:
            self.connection.rollback()
            raise

    def finish(self, job_id: str, status: str, details: dict) -> None:
        if status not in {"submitted", "blocked", "uncertain", "failed", "attempted"}:
            raise ValueError("finish status must be submitted, blocked, uncertain, failed, or attempted; previews must not change application state")
        result = self.connection.execute("""
            UPDATE jobs SET status=?, finished_at=?, details_json=?
            WHERE id=? AND status='in_progress' AND attempted_at IS NOT NULL
        """, (status, _iso(_now()), json.dumps(details, ensure_ascii=False), job_id))
        if result.rowcount != 1:
            raise ValueError(f"job {job_id!r} must have an active claim before finish")
