import json
import subprocess
import sys
import unittest


class GuiTrialTests(unittest.TestCase):
    def actual_cli(self, scenario):
        x = subprocess.run([sys.executable, "-B", "-m", "kestrel.gui_trial", scenario],
                           capture_output=True, text=True, timeout=8)
        result = json.loads(x.stdout)
        self.assertTrue(result["simulated"])
        self.assertEqual(result["real_input_events"], 0)
        return x.returncode, result

    def test_ordinary_control_requires_readback(self):
        rc, x = self.actual_cli("normal")
        self.assertEqual(rc, 0)
        self.assertEqual([e["state"] for e in x["events"]],
                         ["observed", "planned", "verified_fixture"])

    def test_handoffs_do_not_record_success(self):
        for fixture in ("protected", "stale", "missing-control", "verification-failed"):
            with self.subTest(fixture=fixture):
                rc, x = self.actual_cli(fixture)
                self.assertEqual(rc, 3)
                self.assertEqual(x["controller"], "human")
                self.assertEqual(x["events"][-1]["state"], "handoff")
                self.assertNotIn("verified_fixture", [e["state"] for e in x["events"]])
                if fixture != "verification-failed":
                    self.assertNotIn("planned", [e["state"] for e in x["events"]])
