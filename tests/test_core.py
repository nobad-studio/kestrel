from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from kestrel.blocks import BlockCatalog, BlockExecutionError, BlockNotImplemented, ProcessInfo, SystemInfo
from kestrel.cli import main, resolve_read_only_request, run_interactive
from kestrel.plan import Plan, PlanFormatError
from kestrel.policy import SafetyPolicy
from kestrel.runner import DryRunRunner
from kestrel.store import TaskStore
from kestrel.ui import TerminalUI


def plan_data(
    action: str = "set_sleep",
    target: str = "both",
    value: str = "10",
    blocked: bool = False,
) -> dict[str, object]:
    steps = [] if blocked else [{"action": action, "target": target, "value": value, "when": "now"}]
    if blocked:
        steps = [{"action": "refuse", "target": "", "value": "", "when": "now"}]
    return {"summary": "test plan", "blocked": blocked, "steps": steps}


class PlanTests(unittest.TestCase):
    def test_round_trip_preserves_only_typed_plan_fields(self) -> None:
        plan = Plan.from_dict(plan_data())

        self.assertEqual(Plan.from_json(plan.to_json()), plan)

    def test_arbitrary_command_field_is_rejected(self) -> None:
        data = plan_data()
        data["steps"][0]["command"] = "Remove-Item C:\\"

        with self.assertRaisesRegex(PlanFormatError, "unsupported fields: command"):
            Plan.from_dict(data)

    def test_blocked_plan_cannot_contain_an_executable_action(self) -> None:
        data = plan_data(blocked=True)
        data["steps"] = [{"action": "clear_temp", "target": "temp", "value": "", "when": "now"}]

        with self.assertRaisesRegex(PlanFormatError, "blocked plan"):
            Plan.from_dict(data)


class TerminalUITests(unittest.TestCase):
    def test_redirected_output_is_plain_text(self) -> None:
        output = StringIO()
        ui = TerminalUI(output)

        self.assertNotIn("\x1b[", ui.banner())
        self.assertNotIn("\x1b[", ui.prompt())

    def test_no_color_environment_variable_overrides_forced_color(self) -> None:
        output = StringIO()
        with patch.dict(os.environ, {"NO_COLOR": "", "FORCE_COLOR": "1"}):
            ui = TerminalUI(output)

        self.assertFalse(ui.color_enabled)

    def test_forced_color_uses_terminal_palette(self) -> None:
        ui = TerminalUI(StringIO(), color=True)

        self.assertIn("\x1b[38;2;57;255;122m", ui.paint("KESTREL", "green"))

    def test_interactive_shell_refuses_unavailable_natural_language_planning(self) -> None:
        output = StringIO()
        ui = TerminalUI(output, color=False)
        commands = iter(("close Windows Defender", "/exit"))

        with redirect_stdout(output):
            result = run_interactive(
                input_fn=lambda: next(commands),
                ui=ui,
            )

        self.assertEqual(result, 0)
        self.assertIn("no action was taken", output.getvalue())
        self.assertIn("no pending plan was applied", output.getvalue())

    def test_interactive_shell_routes_supported_read_only_request(self) -> None:
        output = StringIO()
        ui = TerminalUI(output, color=False)
        commands = iter(("Show running processes?", "/exit"))

        with patch("kestrel.cli.main", return_value=0) as dispatch:
            result = run_interactive(input_fn=lambda: next(commands), ui=ui)

        self.assertEqual(result, 0)
        dispatch.assert_called_once_with(
            ["request", "--text", "Show running processes?"]
        )

    def test_no_args_in_noninteractive_mode_prints_help_without_waiting(self) -> None:
        output = StringIO()
        with redirect_stdout(output), patch("kestrel.cli.sys.stdin", StringIO()):
            result = main([])

        self.assertEqual(result, 0)
        self.assertIn("Commands: /help", output.getvalue())

    def test_request_router_only_accepts_exact_read_only_intents(self) -> None:
        self.assertEqual(resolve_read_only_request(" SHOW running processes?! "), "processes")
        self.assertEqual(resolve_read_only_request("show tool runs"), "runs")
        self.assertEqual(resolve_read_only_request("show system information"), "system")
        self.assertEqual(resolve_read_only_request("show Kestrel status"), "status")
        self.assertIsNone(resolve_read_only_request("show running processes and shut down"))


class RunnerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = Path(self.temp_dir.name) / "tasks.sqlite3"
        self.store = TaskStore(self.db_path)
        self.runner = DryRunRunner(self.store)

    def test_accepted_plan_is_persisted_as_dry_run_without_execution(self) -> None:
        record = self.runner.submit("set sleep to 10 minutes", Plan.from_dict(plan_data()))

        self.assertEqual(record.status, "dry_run")
        self.assertEqual(self.store.list_tasks()[0].task_id, record.task_id)
        with closing(sqlite3.connect(self.db_path)) as connection:
            step = connection.execute(
                "SELECT action, risk, status FROM task_steps WHERE task_id = ?",
                (record.task_id,),
            ).fetchone()
            event = connection.execute(
                "SELECT event_type FROM task_events WHERE task_id = ?",
                (record.task_id,),
            ).fetchone()
        self.assertEqual(step, ("set_sleep", "undoable", "dry_run"))
        self.assertEqual(event, ("task.dry_run",))

    def test_task_detail_retrieves_plan_steps_and_event_history(self) -> None:
        record = self.runner.submit("set sleep to 10 minutes", Plan.from_dict(plan_data()))

        detail = self.store.get_task_details(record.task_id)

        self.assertIsNotNone(detail)
        self.assertEqual(len(detail.steps), 1)
        self.assertEqual((detail.steps[0].action, detail.steps[0].risk), ("set_sleep", "undoable"))
        self.assertEqual([event.event_type for event in detail.events], ["task.dry_run"])
        self.assertIsNone(self.store.get_task_details("missing-task"))

    def test_task_cli_displays_stored_steps_and_events(self) -> None:
        record = self.runner.submit("set sleep to 10 minutes", Plan.from_dict(plan_data()))
        output = StringIO()

        with redirect_stdout(output):
            result = main(["tasks", "--id", record.task_id, "--db", str(self.db_path)])

        self.assertEqual(result, 0)
        self.assertIn("PLAN STEPS", output.getvalue())
        self.assertIn("set_sleep [undoable/dry_run]", output.getvalue())
        self.assertIn("task.dry_run", output.getvalue())

    def test_status_command_reports_live_and_unavailable_features(self) -> None:
        output = StringIO()

        with redirect_stdout(output):
            result = main(["status"])

        self.assertEqual(result, 0)
        self.assertIn("[LIVE BLOCKS] list_processes", output.getvalue())
        self.assertIn("[KNOWLEDGE] local FTS search; explicit roots only", output.getvalue())
        self.assertIn("model not connected", output.getvalue())
        self.assertIn("no mutations", output.getvalue())

    def test_system_info_cli_reports_and_audits_fixed_metadata(self) -> None:
        output = StringIO()

        with redirect_stdout(output):
            result = main(["system", "--db", str(self.db_path)])

        self.assertEqual(result, 0)
        self.assertIn("READ-ONLY SYSTEM INFORMATION", output.getvalue())
        self.assertIn("Architecture:", output.getvalue())
        run = self.store.list_tool_runs()[0]
        self.assertEqual(run.action, "system_info")
        details = json.loads(run.details_json)
        self.assertIn("os_name", details)
        self.assertNotIn("hostname", details)

    def test_blocked_security_request_is_persisted_as_refused(self) -> None:
        record = self.runner.submit(
            "disable Windows Defender",
            Plan.from_dict(plan_data(action="report", target="")),
        )

        self.assertEqual(record.status, "refused")
        self.assertEqual(record.outcome, "security protection must not be disabled")

    def test_hard_blocked_intents_are_refused(self) -> None:
        cases = (
            ("uninstall Chrome", "uninstalling applications is blocked"),
            ("disable Windows Update", "disabling Windows Update is blocked; use a temporary pause instead"),
            ("clear my Downloads folder", "deleting user files is blocked"),
            ("turn off Tamper Protection", "security protection must not be disabled"),
            ("disable the firewall", "security protection must not be disabled"),
            ("change the BIOS settings", "boot and BIOS changes are blocked"),
            ("show saved passwords", "accessing credentials or secrets is blocked"),
        )
        policy = SafetyPolicy()
        plan = Plan.from_dict(plan_data(action="report", target=""))

        for request, reason in cases:
            with self.subTest(request=request):
                decision = policy.assess(request, plan)
                self.assertFalse(decision.allowed)
                self.assertEqual(decision.reason, reason)

    def test_minimum_cpu_guard_matches_target_and_value_forms(self) -> None:
        policy = SafetyPolicy()
        high_minimum = Plan.from_dict(plan_data(action="set_power_plan", target="PROCTHROTTLEMIN", value="100"))
        baseline = Plan.from_dict(plan_data(action="set_power_plan", target="CPU minimum state", value="5%"))
        encoded_value = Plan.from_dict(plan_data(action="set_power_plan", target="PROCTHROTTLEMIN", value="0x64"))

        self.assertFalse(policy.assess("change power settings", high_minimum).allowed)
        self.assertTrue(policy.assess("change power settings", baseline).allowed)
        self.assertFalse(policy.assess("change power settings", encoded_value).allowed)

    def test_protected_process_is_refused_even_when_request_is_explicit(self) -> None:
        record = self.runner.submit(
            "close Riot Vanguard",
            Plan.from_dict(plan_data(action="close_app", target="Riot Vanguard")),
        )

        self.assertEqual(record.status, "refused")
        self.assertEqual(record.outcome, "the requested app is on the protected keep-list")

    def test_user_keep_list_aliases_are_protected(self) -> None:
        policy = SafetyPolicy()
        for app in ("NOBAD Find", "ASUS Optimization", "VALORANT", "Xbox Gaming Services", "Windows Defender"):
            with self.subTest(app=app):
                plan = Plan.from_dict(plan_data(action="close_app", target=app))
                self.assertFalse(policy.assess(f"close {app}", plan).allowed)

    def test_only_allowlisted_or_explicitly_named_apps_can_be_closed(self) -> None:
        policy = SafetyPolicy()
        unnamed_editor = Plan.from_dict(plan_data(action="close_app", target="notepad.exe"))
        named_editor = Plan.from_dict(plan_data(action="close_app", target="notepad.exe"))
        browser = Plan.from_dict(plan_data(action="close_app", target="chrome.exe"))

        self.assertFalse(policy.assess("close unnecessary apps", unnamed_editor).allowed)
        self.assertTrue(policy.assess("close Notepad after saving", named_editor).allowed)
        self.assertTrue(policy.assess("prepare for gaming", browser).allowed)

    def test_process_list_block_is_fixed_read_only_and_parses_csv(self) -> None:
        sample = '"notepad.exe","4242","Console","1","12,345 K"\r\n'
        completed = subprocess.CompletedProcess(args=[], returncode=0, stdout=sample, stderr="")

        with patch("kestrel.blocks.subprocess.run", return_value=completed) as run:
            result = BlockCatalog().execute(
                Plan.from_dict(plan_data(action="list_processes", target="", value="")).steps[0]
            )

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].image_name, "notepad.exe")
        self.assertEqual(result[0].process_id, 4242)
        self.assertEqual(result[0].memory_usage, "12,345 K")
        self.assertEqual(run.call_args.args[0], ["tasklist.exe", "/FO", "CSV", "/NH"])
        self.assertFalse(run.call_args.kwargs["shell"])

    def test_system_info_block_returns_only_fixed_runtime_metadata(self) -> None:
        step = Plan.from_dict(plan_data(action="system_info", target="", value="")).steps[0]

        with patch("kestrel.blocks.subprocess.run") as run:
            result = BlockCatalog().execute(step)

        self.assertIsInstance(result, SystemInfo)
        self.assertTrue(result.os_name)
        self.assertTrue(result.architecture)
        run.assert_not_called()

    def test_process_list_block_rejects_arguments_and_unimplemented_mutations(self) -> None:
        catalog = BlockCatalog()
        filtered = Plan.from_dict(plan_data(action="list_processes", target="chrome", value=""))
        filtered_system_info = Plan.from_dict(plan_data(action="system_info", target="host", value=""))
        mutation = Plan.from_dict(plan_data(action="set_sleep"))

        with self.assertRaisesRegex(BlockExecutionError, "accepts no arguments"):
            catalog.execute(filtered.steps[0])
        with self.assertRaisesRegex(BlockExecutionError, "accepts no arguments"):
            catalog.execute(filtered_system_info.steps[0])
        with self.assertRaisesRegex(BlockNotImplemented, "dry-run-only"):
            catalog.execute(mutation.steps[0])

    def test_process_list_block_reports_command_and_output_failures(self) -> None:
        step = Plan.from_dict(plan_data(action="list_processes", target="", value="")).steps[0]
        command_failure = subprocess.CompletedProcess(args=[], returncode=1, stdout="", stderr="access denied")
        malformed_output = subprocess.CompletedProcess(args=[], returncode=0, stdout='"not-a-row"\r\n', stderr="")

        with patch("kestrel.blocks.subprocess.run", return_value=command_failure):
            with self.assertRaisesRegex(BlockExecutionError, "exited with code 1"):
                BlockCatalog().execute(step)
        with patch("kestrel.blocks.subprocess.run", return_value=malformed_output):
            with self.assertRaisesRegex(BlockExecutionError, "CSV shape"):
                BlockCatalog().execute(step)
        with patch(
            "kestrel.blocks.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="tasklist.exe", timeout=10),
        ):
            with self.assertRaisesRegex(BlockExecutionError, "timed out"):
                BlockCatalog().execute(step)

    def test_clear_temp_rejects_non_temporary_targets(self) -> None:
        policy = SafetyPolicy()
        downloads = Plan.from_dict(plan_data(action="clear_temp", target="Downloads", value=""))
        windows_temp = Plan.from_dict(plan_data(action="clear_temp", target="Windows Temp", value=""))

        self.assertFalse(policy.assess("clean files", downloads).allowed)
        self.assertTrue(policy.assess("clean temp files", windows_temp).allowed)

    def test_process_cli_logs_count_but_not_process_details(self) -> None:
        rows = (ProcessInfo("private-process.exe", 4242, "Console", "1", "12,345 K"),)
        output = StringIO()
        with patch("kestrel.cli.BlockCatalog.execute", return_value=rows):
            with redirect_stdout(output):
                result = main(["processes", "--db", str(self.db_path)])

        self.assertEqual(result, 0)
        self.assertIn("private-process.exe", output.getvalue())
        run = self.store.list_tool_runs()[0]
        self.assertEqual((run.status, run.outcome), ("completed", "Read 1 process entries"))
        self.assertEqual(json.loads(run.details_json), {"process_count": 1})
        self.assertNotIn("private-process.exe", run.details_json)

    def test_process_cli_records_failure_and_reports_it(self) -> None:
        error = StringIO()
        with patch("kestrel.cli.BlockCatalog.execute", side_effect=BlockExecutionError("tasklist failed")):
            with redirect_stderr(error):
                result = main(["processes", "--db", str(self.db_path)])

        self.assertEqual(result, 1)
        self.assertIn("Process listing failed: tasklist failed", error.getvalue())
        self.assertEqual(self.store.list_tool_runs()[0].status, "failed")

    def test_unknown_natural_language_request_is_refused_without_database_write(self) -> None:
        output = StringIO()
        database_path = Path(self.temp_dir.name) / "unsupported.sqlite3"

        with redirect_stdout(output):
            result = main(
                [
                    "request",
                    "--text",
                    "show running processes and shut down",
                    "--db",
                    str(database_path),
                ]
            )

        self.assertEqual(result, 3)
        self.assertIn("no action was taken", output.getvalue())
        self.assertFalse(database_path.exists())

    def test_schema_upgrade_preserves_existing_v1_tasks(self) -> None:
        legacy_path = Path(self.temp_dir.name) / "legacy.sqlite3"
        with closing(sqlite3.connect(legacy_path)) as connection:
            connection.executescript(
                """
                CREATE TABLE tasks (
                    task_id TEXT PRIMARY KEY, request TEXT NOT NULL, summary TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('dry_run', 'refused')),
                    outcome TEXT NOT NULL, plan_json TEXT NOT NULL, created_at TEXT NOT NULL
                );
                INSERT INTO tasks VALUES (
                    'legacy-id', 'old request', 'old plan', 'dry_run', 'saved',
                    '{"summary":"old plan","blocked":false,"steps":[]}', '2026-01-01T00:00:00+00:00'
                );
                PRAGMA user_version = 1;
                """
            )

        upgraded = TaskStore(legacy_path)
        self.assertEqual(upgraded.list_tasks()[0].task_id, "legacy-id")
        self.assertEqual(upgraded.list_tool_runs(), [])
        with closing(sqlite3.connect(legacy_path)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 2)

    def test_refusal_status_and_events_are_durable(self) -> None:
        plan = Plan.from_dict(
            {"summary": "blocked request", "blocked": True, "steps": [{"action": "refuse", "target": "", "value": "", "when": "now"}]}
        )
        record = self.runner.submit("unsafe request", plan)
        reloaded = self.store.list_tasks()[0]

        self.assertEqual(reloaded.task_id, record.task_id)
        self.assertEqual(reloaded.status, "refused")
        with closing(sqlite3.connect(self.db_path)) as connection:
            event = connection.execute(
                "SELECT event_type FROM task_events WHERE task_id = ?",
                (record.task_id,),
            ).fetchone()
        self.assertEqual(event, ("task.refused",))

    def test_request_validation_happens_before_persistence(self) -> None:
        with self.assertRaisesRegex(ValueError, "must not be empty"):
            self.runner.submit(" ", Plan.from_dict(plan_data()))

        self.assertEqual(self.store.list_tasks(), [])


if __name__ == "__main__":
    unittest.main()
