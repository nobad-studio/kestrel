import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class DiagnosticCliTests(unittest.TestCase):
    def run_snapshot(self, data, *, raw=False):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "synthetic.json"
            file.write_bytes(data if raw else json.dumps(data).encode())
            before = hashlib.sha256(file.read_bytes()).hexdigest()
            run = subprocess.run([sys.executable, "-B", "-m", "kestrel.diagnostics",
                                  "--snapshot", str(file)], capture_output=True, text=True, timeout=8)
            self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), before)
            return run

    def test_multiple_signals_are_separate_and_cited(self):
        run = self.run_snapshot({
            "source": "synthetic",
            "events": [{"provider": "Application Hang", "event_id": 1002, "age_minutes": 5}],
            "services": [{"label": "ExampleSvc", "status": "stopped", "start_mode": "automatic"}],
            "disks": [{"label": "ExampleDisk", "free_mib": 900, "total_mib": 10000}],
        })
        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(run.stdout)
        self.assertEqual(len(report["observations"]), 3)
        self.assertEqual([h["evidence"] for h in report["hypotheses"]], [["E1"], ["E2"], ["E3"]])
        self.assertTrue(all(h["limit"] and h["next_read_only_check"] for h in report["hypotheses"]))
        self.assertEqual(report["live_checks_run"], 0)
        self.assertEqual(report["changes_applied"], 0)

    def test_old_event_and_manual_service_do_not_invent_an_issue(self):
        run = self.run_snapshot({
            "source": "synthetic",
            "events": [{"provider": "Application Hang", "event_id": 1002, "age_minutes": 61}],
            "services": [{"label": "ExampleSvc", "status": "stopped", "start_mode": "manual"}],
            "disks": [{"label": "ExampleDisk", "free_mib": 1000, "total_mib": 10000}],
        })
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["hypotheses"], [])

    def test_invalid_raw_or_extra_data_is_not_reflected(self):
        clean = {"source": "synthetic", "events": [], "services": [], "disks": []}
        cases = (dict(clean, secret="not for output"), dict(clean, disks=[
                    {"label": "Example", "free_mib": 20, "total_mib": 10}]),
                 dict(clean, events=[{"provider": "App>Unknown", "event_id": 1000, "age_minutes": 5}]))
        for data in cases:
            with self.subTest(data=data):
                run = self.run_snapshot(data)
                self.assertEqual(run.returncode, 2)
                self.assertEqual(run.stdout, "")
                self.assertNotIn("not for output", run.stderr)

    def test_oversized_input_is_refused(self):
        self.assertEqual(self.run_snapshot(b" " * 65537, raw=True).returncode, 2)
