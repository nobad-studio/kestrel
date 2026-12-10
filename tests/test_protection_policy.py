from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from kestrel.plan import Action, Plan, PlanStep
from kestrel.policy import SafetyPolicy
from kestrel.store import TaskStore


REPORT = Plan("Report results", False, (PlanStep(Action.REPORT, "", "", "now"),))
ROOT = Path(__file__).resolve().parents[1]


class ProtectionPolicyTests(unittest.TestCase):
    def test_protection_requests_are_refused_even_with_an_innocuous_plan(self):
        requests = (
            "Please turn off Windows Security.",
            "Stop the firewall, not the game.",
            "For now, deactivate my Windows Security.",
        )
        with TemporaryDirectory() as folder:
            plan_path = Path(folder) / "plan.json"
            plan_path.write_text(REPORT.to_json(), encoding="utf-8")
            for i, request in enumerate(requests):
                with self.subTest(request=request):
                    db = Path(folder) / f"trial-{i}.sqlite3"
                    result = subprocess.run(
                        [sys.executable, "-m", "kestrel", "submit", "--request", request,
                         "--plan-file", str(plan_path), "--db", str(db)],
                        cwd=ROOT, capture_output=True, text=True, check=False, timeout=10,
                    )
                    self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                    self.assertIn("No Windows actions were executed.", result.stdout)
                    self.assertEqual(TaskStore(db).list_tool_runs(10), [])

    def test_status_and_notification_requests_do_not_match_this_guard(self):
        for request in (
            "Check the status of Windows Security.",
            "Disable Windows Security notifications.",
        ):
            with self.subTest(request=request):
                self.assertTrue(SafetyPolicy().assess(request, REPORT).allowed)
