"""SQLite persistence. Timestamps are UTC ISO-8601 strings."""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

SCHEMA = """
CREATE TABLE consent (user_id INTEGER PRIMARY KEY, policy_version TEXT NOT NULL, accepted_at TEXT NOT NULL);
CREATE TABLE reports (id INTEGER PRIMARY KEY, reporter_id INTEGER NOT NULL, reported_id INTEGER NOT NULL,
 reason TEXT NOT NULL, messages_json TEXT NOT NULL, created_at TEXT NOT NULL,
 escalated INTEGER NOT NULL DEFAULT 0 CHECK(escalated IN (0,1)), status TEXT NOT NULL DEFAULT 'open');
CREATE INDEX reports_expiry ON reports(escalated, created_at);
CREATE TABLE audit (id INTEGER PRIMARY KEY, moderator_id INTEGER NOT NULL, report_id INTEGER NOT NULL, viewed_at TEXT NOT NULL);
CREATE TABLE bans (user_id INTEGER PRIMARY KEY, reason_code TEXT NOT NULL, created_at TEXT NOT NULL);
"""
def now() -> str:
    return datetime.now(timezone.utc).isoformat()

class Store:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        if version > 1:
            raise RuntimeError("Database schema is newer than this application")
        if version == 0:
            self.conn.executescript("BEGIN;\n" + SCHEMA + "\nPRAGMA user_version=1;\nCOMMIT;")

    def consent(self, user: int, version: str) -> bool:
        row = self.conn.execute("SELECT 1 FROM consent WHERE user_id=? AND policy_version=?", (user, version)).fetchone()
        return bool(row)

    def accept(self, user: int, version: str) -> None:
        with self.conn:
            self.conn.execute("INSERT INTO consent VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET policy_version=excluded.policy_version, accepted_at=excluded.accepted_at", (user, version, now()))

    def banned(self, user: int) -> bool:
        return bool(self.conn.execute("SELECT 1 FROM bans WHERE user_id=?", (user,)).fetchone())

    def ban(self, user: int, reason: str) -> None:
        with self.conn:
            self.conn.execute("INSERT INTO bans VALUES (?,?,?) ON CONFLICT(user_id) DO UPDATE SET reason_code=excluded.reason_code, created_at=excluded.created_at", (user, reason, now()))

    def report(self, reporter: int, reported: int, reason: str, messages: list[dict[str, Any]]) -> int:
        with self.conn:
            cur = self.conn.execute("INSERT INTO reports(reporter_id, reported_id, reason, messages_json, created_at) VALUES (?,?,?,?,?)", (reporter, reported, reason, json.dumps(messages, ensure_ascii=False), now()))
            return int(cur.lastrowid)

    def open_reports(self) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT id, reason, created_at, escalated FROM reports WHERE status='open' ORDER BY id LIMIT 100").fetchall()

    def view(self, report_id: int, moderator: int) -> sqlite3.Row | None:
        with self.conn:
            row = self.conn.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
            if row:
                self.conn.execute("INSERT INTO audit(moderator_id,report_id,viewed_at) VALUES (?,?,?)", (moderator, report_id, now()))
            return row

    def set_report(self, report_id: int, action: str) -> bool:
        with self.conn:
            if action == "escalate":
                cur = self.conn.execute("UPDATE reports SET escalated=1 WHERE id=?", (report_id,))
            else:
                cur = self.conn.execute("UPDATE reports SET status='closed' WHERE id=?", (report_id,))
            return cur.rowcount > 0

    def purge(self, at: datetime | None = None) -> int:
        cutoff = ((at or datetime.now(timezone.utc)) - timedelta(days=7)).isoformat()
        with self.conn:
            cur = self.conn.execute("DELETE FROM reports WHERE escalated=0 AND created_at<=?", (cutoff,))
            return cur.rowcount
