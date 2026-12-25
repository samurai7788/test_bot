import unittest
from datetime import datetime, timedelta, timezone
from db.store import Store

class RetentionTests(unittest.TestCase):
    def test_expired_reports_only(self):
        s = Store(":memory:")
        old = s.report(1, 2, "Spam", [])
        escalated = s.report(1, 2, "Other", [])
        recent = s.report(1, 2, "Minor", [])
        now = datetime.now(timezone.utc)
        with s.conn:
            s.conn.execute("UPDATE reports SET created_at=? WHERE id IN (?,?)", ((now - timedelta(days=8)).isoformat(), old, escalated))
        s.set_report(escalated, "escalate")
        self.assertEqual(s.purge(now), 1)
        self.assertEqual([r[0] for r in s.conn.execute("SELECT id FROM reports ORDER BY id")], [escalated, recent])
        s.conn.close()
