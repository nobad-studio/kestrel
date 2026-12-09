from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class LiveCliTests(unittest.TestCase):
    def run_cli(self, *arguments: str, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
        environment = os.environ.copy()
        environment["NO_COLOR"] = "1"
        environment.pop("FORCE_COLOR", None)
        return subprocess.run(
            [sys.executable, "-m", "kestrel", *arguments],
            cwd=PROJECT_ROOT,
            env=environment,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def test_application_starts_in_noninteractive_mode(self) -> None:
        result = self.run_cli(stdin="")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("KESTREL", result.stdout)
        self.assertIn("Commands: /help", result.stdout)
        self.assertIn("Other planning is not connected", result.stdout)
        self.assertNotIn("\x1b[", result.stdout)

    def test_live_status_reports_current_feature_boundary(self) -> None:
        result = self.run_cli("status")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[LIVE BLOCKS] list_processes", result.stdout)
        self.assertIn("model not connected", result.stdout)

    def test_live_system_info_request_records_fixed_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "kestrel.sqlite3"
            result = self.run_cli(
                "request",
                "--text",
                "show system info",
                "--db",
                str(database_path),
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("READ-ONLY SYSTEM INFORMATION", result.stdout)
            self.assertIn("Architecture:", result.stdout)
            with closing(sqlite3.connect(database_path)) as connection:
                details = connection.execute("SELECT details_json FROM tool_runs").fetchone()
            self.assertEqual(json.loads(details[0])["os_name"], "Windows")

    def test_live_submit_records_a_dry_run_without_executing_actions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan_path = root / "plan.json"
            database_path = root / "kestrel.sqlite3"
            plan_path.write_text(
                json.dumps(
                    {
                        "summary": "live CLI smoke check",
                        "blocked": False,
                        "steps": [
                            {
                                "action": "set_sleep",
                                "target": "both",
                                "value": "10",
                                "when": "now",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            result = self.run_cli(
                "submit",
                "--request",
                "set sleep to 10 minutes",
                "--plan-file",
                str(plan_path),
                "--db",
                str(database_path),
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("[DRY-RUN]", result.stdout)
            self.assertIn("No Windows actions were executed.", result.stdout)
            task_match = re.search(r"(?m)^([0-9a-f-]{36})  ", result.stdout)
            if task_match is None:
                self.fail(f"task ID not found in output: {result.stdout}")
            with closing(sqlite3.connect(database_path)) as connection:
                status = connection.execute("SELECT status FROM tasks").fetchone()
            self.assertEqual(status, ("dry_run",))

            detail = self.run_cli(
                "tasks",
                "--id",
                task_match.group(1),
                "--db",
                str(database_path),
            )
            self.assertEqual(detail.returncode, 0, detail.stderr)
            self.assertIn("PLAN STEPS", detail.stdout)
            self.assertIn("set_sleep [undoable/dry_run]", detail.stdout)

    @unittest.skipUnless(sys.platform == "win32", "the live process probe requires Windows")
    def test_live_process_query_is_read_only_and_persists_only_count(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "kestrel.sqlite3"
            result = self.run_cli(
                "request",
                "--text",
                "show running processes",
                "--db",
                str(database_path),
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("READ-ONLY PROCESS LIST", result.stdout)
            match = re.search(r"Read (\d+) process entries", result.stdout)
            self.assertIsNotNone(match, result.stdout)
            process_count = int(match.group(1))

            with closing(sqlite3.connect(database_path)) as connection:
                details = connection.execute("SELECT details_json FROM tool_runs").fetchone()
            self.assertEqual(json.loads(details[0]), {"process_count": process_count})


if __name__ == "__main__":
    unittest.main()
