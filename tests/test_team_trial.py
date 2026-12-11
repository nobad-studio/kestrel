import json
import subprocess
import sys
import unittest


class TeamCliTests(unittest.TestCase):
    def go(self, *args):
        run = subprocess.run([sys.executable, "-B", "-m", "kestrel.team_trial", *args],
                             text=True, capture_output=True, timeout=8)
        result = json.loads(run.stdout)
        self.assertEqual((result["model_calls"], result["live_actions"]), (0, 0))
        return run.returncode, result

    def test_coordinator_always_routes_to_verification(self):
        for intent, expected in {
            "diagnose": ["diagnostics", "knowledge", "verify", "coordinator"],
            "lookup": ["knowledge", "verify", "coordinator"],
            "desktop-demo": ["desktop", "verify", "coordinator"]
        }.items():
            with self.subTest(intent=intent):
                rc, data = self.go(intent)
                self.assertEqual(rc, 0)
                self.assertEqual([t["receiver"] for t in data["handoffs"]], expected)
                self.assertTrue(data["handoffs"][-1]["evidence_ids"])

    def test_missing_evidence_and_unsupported_work_cannot_pass(self):
        for args in (("diagnose", "--missing-evidence"), ("unsupported",)):
            with self.subTest(args=args):
                rc, data = self.go(*args)
                self.assertEqual(rc, 3)
                self.assertEqual(data["status"], "human_review")
