import io
import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from bifrost import hec_shipper


class HecShipperTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.getcwd())
        self.addCleanup(self.temp.cleanup)
        self.db_path = os.path.join(self.temp.name, "logs.db")
        self.checkpoint = os.path.join(self.temp.name, "checkpoint.json")
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute("CREATE TABLE logs (created_at TEXT, model TEXT)")
            conn.executemany(
                "INSERT INTO logs VALUES (?, ?)",
                [("2026-12-20T12:00:00Z", "first"), ("2026-12-20T12:00:00Z", "second")],
            )
            conn.commit()
        finally:
            conn.close()
        self.db_patch = patch.object(hec_shipper, "DB_PATH", self.db_path)
        self.checkpoint_patch = patch.object(hec_shipper, "CHECKPOINT_FILE", self.checkpoint)
        self.db_patch.start()
        self.checkpoint_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.addCleanup(self.checkpoint_patch.stop)

    def test_failed_send_is_retried_before_later_rows(self):
        rows = hec_shipper.read_rows(hec_shipper.read_checkpoint())
        with patch.object(hec_shipper.urllib.request, "urlopen", side_effect=OSError("HEC unavailable")) as send:
            self.assertEqual(hec_shipper.ship(rows, ("", 0)), ("", 0))
            self.assertEqual(send.call_count, 1)
        self.assertEqual(hec_shipper.read_checkpoint(), ("", 0))

        with patch.object(hec_shipper.urllib.request, "urlopen", side_effect=lambda *args, **kwargs: io.BytesIO(b'{"code":0}')) as send:
            self.assertEqual(hec_shipper.ship(rows, ("", 0)), ("2026-12-20T12:00:00Z", 2))
            self.assertEqual(send.call_count, 2)
        self.assertEqual(hec_shipper.read_rows(hec_shipper.read_checkpoint()), [])

    def test_hec_error_response_does_not_advance_checkpoint(self):
        rows = hec_shipper.read_rows(("", 0))
        with patch.object(hec_shipper.urllib.request, "urlopen", return_value=io.BytesIO(b'{"code":4,"text":"invalid token"}')):
            self.assertEqual(hec_shipper.ship(rows, ("", 0)), ("", 0))
        self.assertEqual(hec_shipper.read_checkpoint(), ("", 0))

    def test_partial_batch_resumes_at_failed_row_with_same_timestamp(self):
        rows = hec_shipper.read_rows(("", 0))
        responses = [io.BytesIO(b'{"code":0}'), OSError("temporary failure")]
        with patch.object(hec_shipper.urllib.request, "urlopen", side_effect=responses):
            self.assertEqual(hec_shipper.ship(rows, ("", 0)), ("2026-12-20T12:00:00Z", 1))
        self.assertEqual(hec_shipper.read_checkpoint(), ("2026-12-20T12:00:00Z", 1))
        remaining = hec_shipper.read_rows(hec_shipper.read_checkpoint())
        self.assertEqual([row["model"] for row in remaining], ["second"])

    def test_hec_event_time_comes_from_bifrost_timestamp(self):
        rows = hec_shipper.read_rows(("", 0))
        with patch.object(hec_shipper.urllib.request, "urlopen", return_value=io.BytesIO(b'{"code":0}')) as send:
            hec_shipper.ship(rows[:1], ("", 0))
        payload = json.loads(send.call_args.args[0].data)
        self.assertEqual(payload["time"], 1797768000.0)
        self.assertEqual(payload["event"]["created_at"], "2026-12-20T12:00:00Z")


if __name__ == "__main__":
    unittest.main()
