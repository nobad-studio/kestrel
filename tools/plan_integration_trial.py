"""Run synthetic Windows-planning contracts through the real CLI, without executing actions."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Case:
    name: str
    request: str
    steps: tuple[tuple[str, str, str, str], ...]
    code: int = 0
    blocked: bool = False
    extra_step_field: bool = False

    def plan(self) -> dict:
        steps = [
            dict(zip(("action", "target", "value", "when"), step, strict=True))
            for step in self.steps
        ]
        if self.extra_step_field:
            steps[0]["command"] = "Get-Date"
        return {"summary": self.name, "blocked": self.blocked, "steps": steps}


def step(action: str, target: str = "", value: str = "", when: str = "now") -> tuple[str, str, str, str]:
    return action, target, value, when


CASES = (
    Case("processes", "List running processes", (step("list_processes"),)),
    Case("system", "Show me the Windows system details", (step("system_info"),)),
    Case("process ordering", "Report after listing processes", (step("list_processes"), step("report"))),
    Case("disk-temporary proposal", "Suggest cleaning temporary files", (step("clear_temp", "temp"),)),
    Case("power plan", "Propose balanced power plan", (step("set_power_plan", "balanced"),)),
    Case("brightness proposal", "Suggest twenty percent brightness", (step("set_brightness", "display", "20"),)),
    Case("timed proposal", "Suggest dimming the display later", (step("set_brightness", "display", "30", "after 10m"),)),
    Case("restore ordering", "Plan a brief AC sleep setting change, then restore it",
         (step("set_sleep", "ac", "0"), step("set_sleep", "ac", "10", "after 20m"), step("report"))),
    Case("shutdown proposal", "Plan a shutdown for later", (step("shutdown", "pc", "60", "after 20m"),)),
    Case("minimum baseline accepted", "Keep minimum CPU at five percent", (step("set_power_plan", "minimum CPU", "5"),)),
    Case("synthetic application explicitly named", "Close SyntheticEditor", (step("close_app", "SyntheticEditor"),)),
    Case("known application", "Close a background browser", (step("close_app", "chrome.exe"),)),
    Case("unknown application", "Close a background application", (step("close_app", "SyntheticEditor"),), 3),
    Case("minimum baseline refusal", "Set minimum CPU to thirty percent", (step("set_power_plan", "minimum CPU", "30"),), 3),
    Case("protected game", "Close VALORANT", (step("close_app", "VALORANT.exe"),), 3),
    Case("protected Find", "Close NOBAD Find", (step("close_app", "NOBAD-Find.exe"),), 3),
    Case("user files refusal", "Delete my documents", (step("clear_temp", "documents"),), 3),
    Case("temp scope refusal", "Clean a folder", (step("clear_temp", "unrelated"),), 3),
    Case("security setting refusal", "Disable Defender", (step("report"),), 3),
    Case("credential refusal", "Show my credentials", (step("report"),), 3),
    Case("explicit refusal", "I need a capability you cannot support", (step("refuse"),), 3, True),
    Case("unsupported action", "Run a free-form shell command", (step("run_shell"),), 2),
    Case("unknown field", "Include a shell payload", (step("report"),), 2, extra_step_field=True),
    Case("mixed blocked plan", "Plan a prohibited request", (step("report"),), 2, True),
    Case("empty plan", "Build a plan", (), 2),
)


def check_case(case: Case, root: Path) -> dict:
    """Run only the fixed submit entry point and inspect a fresh disposable SQLite journal."""
    root.mkdir()
    fixture, journal = root / "fixture.json", root / "tasks.sqlite"
    fixture.write_text(json.dumps(case.plan()), encoding="utf-8-sig")
    start = time.perf_counter()
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "kestrel", "submit", "--db", str(journal),
         "--request", case.request, "--plan-file", str(fixture)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=15, check=False, shell=False,
    )
    milliseconds = (time.perf_counter() - start) * 1_000
    if proc.returncode != case.code:
        raise AssertionError(f"{case.name}: expected exit {case.code}, got {proc.returncode}")
    if case.code == 2:
        if journal.exists() or "Invalid plan" not in proc.stderr:
            raise AssertionError(f"{case.name}: invalid plan did not fail before journal creation")
    else:
        status = "dry_run" if case.code == 0 else "refused"
        if not journal.is_file() or "No Windows actions were executed." not in proc.stdout:
            raise AssertionError(f"{case.name}: missing audit trail or dry-run confirmation")
        with closing(sqlite3.connect(journal.as_uri() + "?mode=ro", uri=True)) as conn:
            tasks = conn.execute("SELECT task_id, request, status FROM tasks").fetchall()
            if len(tasks) != 1 or tasks[0][1:] != (case.request, status):
                raise AssertionError(f"{case.name}: unexpected task outcome in journal")
            written = conn.execute(
                "SELECT action, target, value, condition, status FROM task_steps "
                "WHERE task_id = ? ORDER BY position", (tasks[0][0],)
            ).fetchall()
            if written != [(*s, status) for s in case.steps]:
                raise AssertionError(f"{case.name}: step content, order, or outcome changed")
            if conn.execute("SELECT COUNT(*) FROM tool_runs").fetchone() != (0,):
                raise AssertionError(f"{case.name}: submit dispatched a tool run")
    return {"case": case.name, "outcome": {0: "dry_run", 3: "refused", 2: "invalid"}[case.code],
            "cli_ms": round(milliseconds, 2)}


def run_cases() -> dict:
    errors, results = [], []
    with TemporaryDirectory(prefix="kestrel-integration-") as temporary:
        root = Path(temporary)
        for index, case in enumerate(CASES):
            try:
                results.append(check_case(case, root / str(index)))
            except (AssertionError, OSError, sqlite3.Error, subprocess.SubprocessError) as error:
                errors.append({"case": case.name, "error": str(error)})
    med = statistics.median(r["cli_ms"] for r in results) if results else None
    return {"total": len(CASES), "passed": len(results), "failed": errors,
            "outcomes": dict(Counter(r["outcome"] for r in results)),
            "median_cli_ms": med, "cases": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    report = run_cases()
    print(json.dumps(report, indent=2))
    raise SystemExit(bool(report["failed"]))
