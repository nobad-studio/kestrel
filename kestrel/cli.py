from __future__ import annotations

import argparse
import sqlite3
import sys
from collections.abc import Callable
from pathlib import Path
from time import monotonic

from .blocks import BlockCatalog, BlockExecutionError, SystemInfo
from .knowledge import KnowledgeIndex, safe_terminal_text
from .plan import Action, Plan, PlanFormatError, PlanStep
from .runner import DryRunRunner
from .store import TaskDetailRecord, TaskRecord, TaskStore, ToolRunRecord
from .ui import TerminalUI

_READ_ONLY_REQUESTS = {
    "show running processes": "processes",
    "list running processes": "processes",
    "list processes": "processes",
    "show processes": "processes",
    "what processes are running": "processes",
    "show system info": "system",
    "show system information": "system",
    "system information": "system",
    "show tasks": "tasks",
    "list tasks": "tasks",
    "show task history": "tasks",
    "show runs": "runs",
    "list runs": "runs",
    "show tool runs": "runs",
    "show run history": "runs",
    "show status": "status",
    "show kestrel status": "status",
    "what can kestrel do": "status",
}


_INTERACTIVE_ACTIVITIES = {
    "status": "Read capability and safety status",
    "processes": "Read the Windows process list",
    "system": "Read Windows system information",
    "tasks": "Read the task journal",
    "runs": "Read the tool-run journal",
    "knowledge": "Search local knowledge",
}


def _run_interactive_operation(terminal: TerminalUI, activity: str, argv: list[str]) -> int:
    if not (sys.stdin.isatty() and terminal.stream.isatty()):
        return main(argv)

    terminal.activity("RUNNING", _INTERACTIVE_ACTIVITIES[activity])
    started = monotonic()
    try:
        result = main(argv)
    except KeyboardInterrupt:
        terminal.activity("STOPPED", "Interrupted; no pending plan was applied.")
        return 130
    elapsed_ms = (monotonic() - started) * 1000
    if result:
        terminal.activity("ERROR", f"Exit {result} after {elapsed_ms:.0f} ms")
    else:
        terminal.activity("READY", f"Completed in {elapsed_ms:.0f} ms")
    return result


def default_database_path() -> Path:
    return Path(__file__).resolve().parents[1] / "data" / "kestrel.sqlite3"


def default_knowledge_database_path() -> Path:
    return Path(__file__).resolve().parents[1] / "data" / "knowledge.sqlite3"


def resolve_read_only_request(text: str) -> str | None:
    normalized = " ".join(text.casefold().strip().rstrip(".!?").split())
    return _READ_ONLY_REQUESTS.get(normalized)


def _add_database_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--db", type=Path, default=default_database_path(), help="SQLite task database")


def _format_task(record: TaskRecord, ui: TerminalUI) -> str:
    tone = "amber" if record.status == "refused" else "green"
    status = ui.paint(record.status.upper().ljust(7), tone)
    return (
        f"{record.task_id}  {status}  {record.created_at}\n"
        f"  request: {record.request}\n"
        f"  summary: {record.summary}\n"
        f"  result:  {record.outcome}"
    )


def _format_tool_run(record: ToolRunRecord, ui: TerminalUI) -> str:
    tone = "green" if record.status == "completed" else "error"
    status = ui.paint(record.status.upper().ljust(9), tone)
    return f"{record.run_id}  {status}  {record.action}  {record.created_at}\n  result: {record.outcome}"


def _format_task_details(detail: TaskDetailRecord, ui: TerminalUI) -> str:
    lines = [
        ui.heading("TASK DETAIL"),
        _format_task(detail.task, ui),
        ui.heading("PLAN STEPS"),
    ]
    if detail.steps:
        lines.extend(
            (
                f"{step.position}. {step.action} [{step.risk}/{step.status}] "
                f"target={step.target or '<none>'} value={step.value or '<none>'} "
                f"when={step.condition}"
            )
            for step in detail.steps
        )
    else:
        lines.append("No plan steps recorded.")

    lines.append(ui.heading("EVENTS"))
    if detail.events:
        lines.extend(
            f"{event.created_at}  {event.event_type}  {event.details_json}"
            for event in detail.events
        )
    else:
        lines.append("No task events recorded.")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="kestrel", description="Safety-first Kestrel terminal agent")
    commands = parser.add_subparsers(dest="command")

    submit = commands.add_parser("submit", help="validate and persist a structured plan in dry-run mode")
    submit.add_argument("--request", required=True, help="the user's original request")
    submit.add_argument("--plan-file", required=True, type=Path, help="JSON plan file")
    _add_database_argument(submit)

    tasks = commands.add_parser("tasks", help="list persisted task outcomes")
    task_selection = tasks.add_mutually_exclusive_group()
    task_selection.add_argument("--limit", type=int, default=20)
    task_selection.add_argument("--id", dest="task_id", help="show a task's stored plan and event history")
    _add_database_argument(tasks)

    commands.add_parser("status", help="show Kestrel's current capabilities and safety boundary")

    processes = commands.add_parser("processes", help="run the fixed read-only process-list block")
    _add_database_argument(processes)

    system = commands.add_parser("system", help="run the fixed read-only system-information block")
    _add_database_argument(system)

    runs = commands.add_parser("runs", help="list read-only tool-run outcomes")
    runs.add_argument("--limit", type=int, default=20)
    _add_database_argument(runs)

    knowledge = commands.add_parser("knowledge", help="index local reference files or search the index")
    knowledge_actions = knowledge.add_subparsers(dest="knowledge_action", required=True)
    index = knowledge_actions.add_parser("index", help="index explicitly selected local directories")
    index.add_argument(
        "--root",
        type=Path,
        action="append",
        required=True,
        help="directory to index; repeat to add multiple roots",
    )
    index.add_argument(
        "--db",
        type=Path,
        default=default_knowledge_database_path(),
        help="local SQLite FTS index",
    )
    search = knowledge_actions.add_parser("search", help="search indexed local reference files")
    search.add_argument("--query", required=True, help="words to search for")
    search.add_argument("--limit", type=int, default=10)
    search.add_argument(
        "--db",
        type=Path,
        default=default_knowledge_database_path(),
        help="local SQLite FTS index",
    )

    request = commands.add_parser("request", help="route an allowlisted read-only natural-language request")
    request.add_argument("--text", required=True, help="supported request, such as 'show running processes'")
    _add_database_argument(request)
    return parser


def run_interactive(
    input_fn: Callable[[], str] = input,
    ui: TerminalUI | None = None,
) -> int:
    terminal = ui if ui is not None else TerminalUI()
    terminal.write(terminal.banner())
    terminal.write(terminal.help_text())

    while True:
        terminal.write(terminal.prompt(), end="")
        try:
            raw_command = input_fn().strip()
        except EOFError:
            terminal.write()
            return 0
        except KeyboardInterrupt:
            terminal.write()
            terminal.write(terminal.status("STOPPED", "No pending plan was applied.", "amber"))
            return 130

        command = raw_command.casefold()
        if not command:
            continue
        if command in {"/exit", "exit", "quit", "/quit"}:
            terminal.write(terminal.status("SESSION", "Closed; no pending plan was applied.", "sage"))
            return 0
        if command in {"/help", "help", "?"}:
            terminal.write(terminal.help_text())
            continue
        operation = command.removeprefix("/")
        if operation != "knowledge" and operation in _INTERACTIVE_ACTIVITIES:
            result = _run_interactive_operation(terminal, operation, [operation])
            if result == 130:
                return result
            continue
        if command == "/knowledge":
            terminal.write("Usage: /knowledge <search terms>")
            continue
        if command.startswith("/knowledge "):
            query = raw_command[len("/knowledge ") :].strip()
            if query:
                result = _run_interactive_operation(
                    terminal, "knowledge", ["knowledge", "search", "--query", query]
                )
                if result == 130:
                    return result
            else:
                terminal.write("Usage: /knowledge <search terms>")
            continue
        request_args = ["request", "--text", raw_command]
        operation = resolve_read_only_request(raw_command)
        if operation is None:
            main(request_args)
        else:
            result = _run_interactive_operation(terminal, operation, request_args)
            if result == 130:
                return result


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command is None:
        if not sys.stdin.isatty():
            terminal = TerminalUI()
            terminal.write(terminal.banner())
            terminal.write(terminal.help_text())
            return 0
        return run_interactive()

    terminal = TerminalUI()

    if args.command == "knowledge":
        try:
            index = KnowledgeIndex(args.db, initialize=args.knowledge_action == "index")
            if args.knowledge_action == "index":
                report = index.index_roots(args.root)
                terminal.write(terminal.heading("KNOWLEDGE INDEX"))
                terminal.write(
                    f"Files seen: {report.files_seen}; indexed: {report.files_indexed}; "
                    f"unchanged: {report.files_unchanged}; skipped (>64 MiB): {report.files_skipped}; "
                    f"chunks: {report.chunks_indexed}; errors: {report.error_count}"
                )
                for error in report.errors:
                    terminal.write(f"  {safe_terminal_text(error)}")
                return 1 if report.error_count else 0

            hits = index.search(args.query, args.limit)
        except ValueError as exc:
            TerminalUI(sys.stderr).write(f"Invalid knowledge command: {exc}")
            return 2
        except (OSError, sqlite3.Error) as exc:
            TerminalUI(sys.stderr).write(f"Knowledge operation failed: {exc}")
            return 1

        if not hits:
            terminal.write(terminal.status("KNOWLEDGE", "No matching indexed passages.", "sage"))
            return 0
        terminal.write(terminal.heading("KNOWLEDGE SEARCH"))
        for position, hit in enumerate(hits, start=1):
            source = Path(hit.source_root) / Path(hit.relative_path)
            terminal.write(
                f"[{position}] {safe_terminal_text(str(source))} "
                f"(chunk {hit.chunk_number})"
            )
            terminal.write(f"    {safe_terminal_text(hit.excerpt)}")
        return 0

    if args.command == "submit":
        try:
            plan = Plan.from_json(args.plan_file.read_text(encoding="utf-8-sig"))
        except OSError as exc:
            TerminalUI(sys.stderr).write(f"Cannot read plan file: {exc}")
            return 2
        except PlanFormatError as exc:
            TerminalUI(sys.stderr).write(f"Invalid plan: {exc}")
            return 2

        record = DryRunRunner(TaskStore(args.db)).submit(args.request, plan)
        terminal.write(_format_task(record, terminal))
        label = "DRY-RUN" if record.status == "dry_run" else "REFUSED"
        terminal.write(terminal.status(label, "No Windows actions were executed.", "amber"))
        return 0 if record.status == "dry_run" else 3

    if args.command == "tasks":
        store = TaskStore(args.db)
        if args.task_id is not None:
            detail = store.get_task_details(args.task_id)
            if detail is None:
                terminal.write(
                    terminal.status("NOT FOUND", f"No task with ID {args.task_id}.", "amber")
                )
                return 4
            terminal.write(_format_task_details(detail, terminal))
            return 0

        try:
            records = store.list_tasks(args.limit)
        except ValueError as exc:
            TerminalUI(sys.stderr).write(f"Invalid task limit: {exc}")
            return 2
        if not records:
            terminal.write(terminal.status("TASKS", "No tasks recorded.", "sage"))
        else:
            terminal.write(terminal.heading("TASK HISTORY"))
            terminal.write("\n\n".join(_format_task(record, terminal) for record in records))
        return 0

    if args.command == "status":
        live_actions = ", ".join(
            definition.action.value
            for definition in BlockCatalog().definitions
            if definition.read_only
        )
        terminal.write(terminal.heading("KESTREL STATUS"))
        terminal.write(terminal.status("INTERFACE", "terminal CLI; no graphical UI"))
        terminal.write(
            terminal.status(
                "PLANNER",
                "model not connected; exact read-only phrases only",
                "amber",
            )
        )
        terminal.write(
            terminal.status(
                "EXECUTION",
                "submitted plans are dry-run/refused; no mutations",
                "amber",
            )
        )
        terminal.write(terminal.status("LIVE BLOCKS", live_actions or "none", "cyan"))
        terminal.write(
            terminal.status("KNOWLEDGE", "local FTS search; explicit roots only", "cyan")
        )
        terminal.write(
            terminal.status(
                "REMAINING",
                "model planner, more typed blocks, undo/verification, task lifecycle, "
                "full corpus indexing, watcher/installer",
                "sage",
            )
        )
        return 0

    if args.command == "processes":
        store = TaskStore(args.db)
        step = PlanStep(action=Action.LIST_PROCESSES, target="", value="", when="now")
        try:
            result = BlockCatalog().execute(step)
        except BlockExecutionError as exc:
            store.record_tool_run(Action.LIST_PROCESSES, "failed", str(exc), {"error": str(exc)})
            error_ui = TerminalUI(sys.stderr)
            error_ui.write(
                f"{error_ui.paint('Process listing failed:', 'error')} {exc}"
            )
            return 1

        if not isinstance(result, tuple):
            raise AssertionError("list_processes block returned an unexpected result")
        processes = result
        outcome = f"Read {len(processes)} process entries"
        store.record_tool_run(
            Action.LIST_PROCESSES,
            "completed",
            outcome,
            {"process_count": len(processes)},
        )
        terminal.write(terminal.heading("READ-ONLY PROCESS LIST"))
        terminal.write(terminal.status("OK", outcome))
        terminal.write(f"{'PID':>7}  PROCESS")
        for process in processes:
            terminal.write(
                f"{terminal.paint(f'{process.process_id:>7}', 'cyan')}  "
                f"{terminal.paint(process.image_name, 'sage')}"
            )
        return 0

    if args.command == "system":
        store = TaskStore(args.db)
        step = PlanStep(action=Action.SYSTEM_INFO, target="", value="", when="now")
        try:
            result = BlockCatalog().execute(step)
        except BlockExecutionError as exc:
            store.record_tool_run(Action.SYSTEM_INFO, "failed", str(exc), {"error": str(exc)})
            TerminalUI(sys.stderr).write(f"System information failed: {exc}")
            return 1

        if not isinstance(result, SystemInfo):
            raise AssertionError("system_info block returned an unexpected result")
        outcome = f"Read system information for {result.os_name} {result.os_release}"
        store.record_tool_run(
            Action.SYSTEM_INFO,
            "completed",
            outcome,
            {
                "os_name": result.os_name,
                "os_release": result.os_release,
                "os_version": result.os_version,
                "architecture": result.architecture,
                "logical_cpu_count": result.logical_cpu_count,
            },
        )
        terminal.write(terminal.heading("READ-ONLY SYSTEM INFORMATION"))
        terminal.write(f"Operating system: {result.os_name} {result.os_release}")
        terminal.write(f"Version: {result.os_version}")
        terminal.write(f"Architecture: {result.architecture}")
        terminal.write(f"Logical CPUs: {result.logical_cpu_count or 'unknown'}")
        return 0

    if args.command == "runs":
        try:
            records = TaskStore(args.db).list_tool_runs(args.limit)
        except ValueError as exc:
            TerminalUI(sys.stderr).write(f"Invalid run limit: {exc}")
            return 2
        if not records:
            terminal.write(terminal.status("RUNS", "No tool runs recorded.", "sage"))
        else:
            terminal.write(terminal.heading("TOOL RUN HISTORY"))
            terminal.write("\n\n".join(_format_tool_run(record, terminal) for record in records))
        return 0

    if args.command == "status":
        live_actions = ", ".join(
            definition.action.value
            for definition in BlockCatalog().definitions
            if definition.read_only
        )
        terminal.write(terminal.heading("KESTREL STATUS"))
        terminal.write(terminal.status("INTERFACE", "terminal CLI; no graphical UI"))
        terminal.write(terminal.status("PLANNER", "model not connected; exact read-only phrases only", "amber"))
        terminal.write(terminal.status("EXECUTION", "submitted plans are dry-run/refused; no mutations", "amber"))
        terminal.write(terminal.status("LIVE BLOCKS", live_actions or "none", "cyan"))
        terminal.write(
            terminal.status("KNOWLEDGE", "local FTS search; explicit roots only", "cyan")
        )
        terminal.write(
            terminal.status(
                "REMAINING",
                "model planner, more typed blocks, undo/verification, task lifecycle, "
                "full corpus indexing, watcher/installer",
                "sage",
            )
        )
        return 0

    if args.command == "request":
        command = resolve_read_only_request(args.text)
        if command is None:
            terminal.write(
                terminal.status(
                    "NOT READY",
                    "Unsupported request; no action was taken. Use /help for supported read-only requests.",
                    "amber",
                )
            )
            return 3
        if command == "status":
            return main(["status"])
        return main([command, "--db", str(args.db)])

    raise AssertionError(f"unhandled command: {args.command}")
