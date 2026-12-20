"""An in-process PostgREST stand-in. Never accesses a real Supabase project."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from scout.brain.sync import Sync


class FakeAPI:
    def __init__(self):
        self.events = {}
        self.requests = []
        self.status = 200
        self.cap = 1000
        self.fail_after_insert = False
        self.network_stall = None
        self.uploading = threading.Event()

    def connect(self, host, port, timeout):
        assert host == "project.supabase.co" and 0 < timeout <= 4
        server = Mock()

        def request(method, path, body, headers):
            assert "secret" not in path
            self.requests.append((method, headers))
            if self.network_stall:
                self.uploading.set()
                self.network_stall.wait(2)
            query = parse_qs(urlsplit(path).query)
            response = server.getresponse.return_value
            response.status = self.status
            if method == "POST":
                assert query["on_conflict"] == ["workspace,id"]
                assert "resolution=ignore-duplicates" in headers["Prefer"]
                for item in json.loads(body):
                    item["ts"] = float(format(item["ts"], ".15g"))
                    self.events.setdefault((item["workspace"], item["id"]), item)
                if self.fail_after_insert:
                    raise OSError("Private error containing sb_secret_private")
            else:
                ids = sorted(self.events)
                stream = query["workspace"][0][3:]
                after = query.get("id", ["gt."])[0][3:]
                rows = [self.events[k] for k in ids if k[0] == stream and k[1] > after]
                size = min(int(query["limit"][0]), self.cap)
                response.getheader.return_value = f"0-{len(rows[:size]) - 1}/{len(rows)}"
                response.read.return_value = json.dumps(rows[:size]).encode()

        server.request.side_effect = request
        return server


class ReplicationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.api = FakeAPI()
        fake = patch("scout.brain.sync.http.client.HTTPSConnection", self.api.connect)
        fake.start()
        self.addCleanup(fake.stop)

    def replica(self, node="left", workspace="table-15", key="sb_secret_private"):
        path = Path(self.tmp.name) / f"{node}.db"
        brain = Sync(path, workspace, node, "https://project.supabase.co/", key)
        self.addCleanup(brain.close)
        return brain

    def test_two_nodes_converge_and_omit_other_workspaces(self):
        left, right, third = self.replica(), self.replica("right"), self.replica("3", "another")
        left.append("teach", {"kind": "preference", "name": "sign", "steps": ["get red"]})
        right.append("teach", {"kind": "preference", "name": "sign", "steps": ["get blue"]})
        self.assertEqual(left.status()["pending"], 1)
        for peer in [left, right, left, third]:
            peer.sync()
            self.assertEqual(peer.status()["state"], "synced")
        self.assertEqual(left.events(), right.events())
        self.assertEqual(len(right.events()), 2)
        self.assertEqual(third.events(), [])
        self.assertTrue(all("Authorization" not in headers for _, headers in self.api.requests))

    def test_recover_lost_ack_after_restart(self):
        left = self.replica()
        event = left.append("teach", {"kind": "routine", "name": "test"})
        self.api.fail_after_insert = True
        left.sync()
        self.assertEqual(left.status()["pending"], 1)
        self.assertEqual(left.status()["state"], "offline")
        self.assertNotIn("sb_secret", str(left.status()))
        left.close()
        self.api.fail_after_insert = False
        restarted = self.replica()
        restarted.sync()
        self.assertEqual(restarted.status()["pending"], 0)
        self.assertEqual(restarted.events(), [event])
        self.assertEqual(len(self.api.events), 1)

    def test_private_rehearsal_never_uploads(self):
        local = Sync(Path(self.tmp.name) / "left.db", "table-15", "left")
        local.append("teach", {"kind": "demo"})
        local.sync()
        self.assertEqual(local.status()["state"], "local")
        local.close()
        self.replica().sync()
        self.assertFalse(self.api.events)

    def test_postgres_conflict_does_not_overwrite(self):
        left = self.replica()
        event = left.append("teach", {"name": "test"})
        self.api.events[("table-15", event["id"])] = {**event, "payload": {"name": "other"}}
        left.sync()
        self.assertEqual(left.status()["state"], "error")
        self.assertEqual(left.status()["pending"], 1)
        self.assertEqual(left.events(), [event])

    def test_network_work_is_outside_sql_lock(self):
        left = self.replica()
        left.append("teach", {})
        self.api.network_stall = threading.Event()
        worker = threading.Thread(target=left.sync)
        worker.start()
        self.assertTrue(self.api.uploading.wait(1))
        try:
            second = left.append("teach", {})
            self.assertTrue(worker.is_alive())
            self.assertIn(second, left.events())
        finally:
            self.api.network_stall.set()
            worker.join(2)
        self.assertEqual(left.status()["pending"], 1)
        left.sync()
        self.assertEqual(left.status()["pending"], 0)

    def test_error_and_recovery_with_legacy_role_key(self):
        replica = self.replica(key="a.b.c")
        self.api.status = 403
        replica.sync()
        self.assertEqual(replica.status()["state"], "error")
        self.assertNotIn("a.b.c", str(replica.status()))
        self.assertEqual(self.api.requests[-1][1]["Authorization"], "Bearer a.b.c")
        self.api.status = 200
        replica.sync()
        self.assertEqual(replica.status()["state"], "synced")
        self.assertIsNotNone(replica.status()["last_sync"])

    def test_unknown_key_is_not_sent(self):
        replica = self.replica(key="sb_publishable_example")
        replica.sync()
        self.assertEqual(replica.status()["state"], "error")
        self.assertFalse(self.api.requests)

    @patch("scout.brain.sync.PAGE", 2)
    def test_batches_and_stable_sort_for_same_timestamp(self):
        first = self.replica()
        with patch("scout.brain.sync.time.time", return_value=1000.0):
            for _ in range(5):
                first.append("test", {})
        for pending in [3, 1, 0]:
            first.sync()
            self.assertEqual(first.status()["pending"], pending)
        second = self.replica("second")
        second.sync()
        self.assertEqual(first.events(), second.events())
        ids = [e["id"] for e in second.events()]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(len(ids), 5)

    def test_project_row_cap(self):
        first = self.replica()
        self.api.cap = 2
        for _ in range(5):
            first.append("test", {})
        first.sync()
        second = self.replica("second")
        second.sync()
        self.assertEqual(first.events(), second.events())
        self.assertEqual(first.status()["pending"], 0)
