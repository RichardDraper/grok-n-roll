# SPDX-License-Identifier: MIT
"""Storage and device lifecycle tests. Standard library only."""
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from relay import Refused, Store, TTL, capabilities

ID = "ab" * 16
ROUTES = {("alice", "brief"), ("alice", "second"), ("bob", "brief")}


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "jobs.sqlite3"
        self.clock = 5000
        self.db = Store(self.path, lambda: self.clock)
        self.alice = self.db.register("alice", "desk", "brief", "led,button")

    def submit(self, token, ident=ID, text="Hello", caps=()):
        return self.db.submit(token, ident, text, caps, ROUTES)

    def refused(self, code, function, *args):
        with self.assertRaises(Refused) as cm:
            function(*args)
        self.assertEqual(cm.exception.args, (code,))

    def test_namespaces(self):
        second = self.db.register("alice", "panel", "brief")
        bob = self.db.register("bob", "desk", "brief")
        for token in (self.alice, second, bob):
            self.refused(404, self.db.get, token, ID)
            self.assertEqual(self.submit(token), 202)
            self.assertEqual(self.db.get(token, ID), (202, b""))
        jobs = [self.db.claim() for _ in range(3)]
        for n, job in enumerate(jobs):
            self.refused(401, self.db.answer, job.reply_token, "cd"*16, b"no")
            self.db.answer(job.reply_token, ID, str(n).encode())
            self.refused(409, self.db.answer, job.reply_token, ID, b"no")
            self.refused(401, self.db.get, job.reply_token, ID)
        for n, token in enumerate((self.alice, second, bob)):
            self.assertEqual(self.db.get(token, ID), (200, str(n).encode()))

    def test_restart_and_expiry(self):
        self.submit(self.alice)
        restart = Store(self.path, lambda: self.clock)
        delivery = restart.claim()
        self.assertEqual(delivery.text, "Hello")
        self.assertIsNone(self.db.claim())
        self.assertEqual(self.submit(self.alice), 202)
        self.assertIsNone(restart.claim())
        self.clock += TTL - 1
        self.db.answer(delivery.reply_token, ID, b"late")
        self.assertEqual(restart.get(self.alice, ID), (200, b"late"))
        self.clock += 1
        self.refused(404, self.db.get, self.alice, ID)
        self.refused(401, self.db.answer, delivery.reply_token, ID, b"too late")
        self.refused(409, self.submit, self.alice)
        self.db.prune()
        with self.db.transaction(False) as db:
            row = db.execute("SELECT question,reply,callback,fingerprint FROM jobs").fetchone()
            self.assertEqual(tuple(row), (None,)*4)
        self.clock += 3600
        self.db.prune()
        self.assertEqual(self.submit(self.alice), 202)

    def test_lifecycle_and_permissions(self):
        self.refused(403, self.submit, self.alice, ID, "Hello", ("display",))
        self.submit(self.alice, caps=capabilities("led,button"))
        self.refused(409, self.submit, self.alice, ID, "changed")
        self.refused(409, self.submit, self.alice)
        job = self.db.claim()
        new = self.db.manage("alice", "desk", "rotate")
        self.refused(401, self.db.get, self.alice, ID)
        self.db.manage("alice", "desk", "pause")
        self.refused(403, self.submit, new)
        self.assertEqual(self.db.get(new, ID), (202, b""))
        self.db.manage("alice", "desk", "resume")
        self.submit(new, "f"*32)
        self.db.manage("alice", "desk", "revoke")
        self.refused(401, self.db.get, new, ID)
        self.refused(401, self.db.answer, job.reply_token, ID, b"no")
        self.assertIsNone(self.db.claim())
        with self.assertRaises(ValueError):
            self.db.manage("alice", "desk", "rotate")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.register("alice", "desk", "brief")
        sensor = self.db.register("alice", "sensor", "brief", receive=False)
        self.assertEqual(self.submit(sensor), 202)
        self.refused(403, self.db.get, sensor, ID)
        self.refused(403, self.submit, self.db.register("alice", "orphan", "missing"))

    def test_device_limits_and_restart_backlog(self):
        token = self.db.register("alice", "slow", "brief", per_minute=1, per_hour=2)
        self.submit(token)
        self.refused(429, self.submit, token, "a"*32)
        self.assertEqual(self.submit(token), 202)
        self.clock += 60
        self.submit(token, "a"*32)
        self.assertTrue(self.db.claim())
        self.assertIsNone(self.db.claim())
        self.clock += 60
        self.assertTrue(self.db.claim())
        self.refused(429, self.submit, token, "b"*32)

    def test_actual_hourly_limits(self):
        one = self.db.register("alice", "one", "brief", per_minute=30, per_hour=200)
        two = self.db.register("alice", "two", "second", per_minute=30, per_hour=200)
        for i in range(300):
            if i and not i % 30:
                self.clock += 61
            if i == 200:
                self.refused(429, self.submit, self.alice)
            self.submit(one if i < 200 else two, f"{i:032x}")
            if i == 29:
                self.refused(429, self.submit, two)
        self.clock += 61
        self.refused(429, self.submit, two)
        self.assertEqual(self.submit(self.db.register("bob", "desk", "brief")), 202)

    def test_concurrent_exact_replays(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(self.submit, [self.alice] * 12))
        self.assertEqual(results, [202] * 12)
        self.assertTrue(self.db.claim())
        self.assertIsNone(self.db.claim())
        for value in ("bad.cap", "a,,b", "UPPER", "a" * 33, "ab," * 44):
            with self.assertRaises(ValueError):
                capabilities(value)


    def test_rejected_job_invalidates_callback(self):
        self.submit(self.alice)
        job = self.db.claim()
        self.assertIsNotNone(job)
        self.db.rejected(job)
        self.assertEqual(self.db.get(self.alice, ID), (502, b""))
        self.refused(401, self.db.answer, job.reply_token, ID, b"late reply")
        self.assertEqual(self.db.get(self.alice, ID), (502, b""))


if __name__ == "__main__":
    unittest.main()
