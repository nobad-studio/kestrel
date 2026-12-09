from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping

from .plan import Action, Plan
from .policy import Decision, risk_for


@dataclass(frozen=True)
class TaskRecord:
    task_id: str
    request: str
    summary: str
    status: str
    outcome: str
    created_at: str


@dataclass(frozen=True)
class ToolRunRecord:
    run_id: str
    action: str
    status: str
    outcome: str
    details_json: str
    created_at: str


@dataclass(frozen=True)
class TaskStepRecord:
    position: int
    action: str
    target: str
    value: str
    condition: str
    risk: str
    status: str


@dataclass(frozen=True)
class TaskEventRecord:
    event_type: str
    details_json: str
    created_at: str


@dataclass(frozen=True)
class TaskDetailRecord:
    task: TaskRecord
    steps: tuple[TaskStepRecord, ...]
    events: tuple[TaskEventRecord, ...]


class TaskStore:
    """SQLite persistence for plans, dry-run outcomes, and an append-only event trail."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > 2:
                raise RuntimeError(f"database schema version {version} is newer than this Kestrel build")
            with connection:
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS tasks (
                        task_id TEXT PRIMARY KEY,
                        request TEXT NOT NULL,
                        summary TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('dry_run', 'refused')),
                        outcome TEXT NOT NULL,
                        plan_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS task_steps (
                        task_id TEXT NOT NULL REFERENCES tasks(task_id),
                        position INTEGER NOT NULL,
                        action TEXT NOT NULL,
                        target TEXT NOT NULL,
                        value TEXT NOT NULL,
                        condition TEXT NOT NULL,
                        risk TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('dry_run', 'refused')),
                        PRIMARY KEY (task_id, position)
                    );
                    CREATE TABLE IF NOT EXISTS task_events (
                        event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        task_id TEXT NOT NULL REFERENCES tasks(task_id),
                        event_type TEXT NOT NULL,
                        details_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS tool_runs (
                        run_id TEXT PRIMARY KEY,
                        action TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('completed', 'failed')),
                        outcome TEXT NOT NULL,
                        details_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    PRAGMA user_version = 2;
                    """
                )

    def record(self, request: str, plan: Plan, decision: Decision) -> TaskRecord:
        task_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        status = "dry_run" if decision.allowed else "refused"
        record = TaskRecord(
            task_id=task_id,
            request=request,
            summary=plan.summary,
            status=status,
            outcome=decision.reason,
            created_at=created_at,
        )

        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO tasks
                        (task_id, request, summary, status, outcome, plan_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (task_id, request, plan.summary, status, decision.reason, plan.to_json(), created_at),
                )
                for position, step in enumerate(plan.steps, 1):
                    connection.execute(
                        """
                        INSERT INTO task_steps
                            (task_id, position, action, target, value, condition, risk, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            task_id,
                            position,
                            step.action.value,
                            step.target,
                            step.value,
                            step.when,
                            risk_for(step.action).value,
                            status,
                        ),
                    )
                connection.execute(
                    """
                    INSERT INTO task_events (task_id, event_type, details_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        f"task.{status}",
                        json.dumps({"outcome": decision.reason}, separators=(",", ":")),
                        created_at,
                    ),
                )

        return record

    def record_tool_run(
        self,
        action: Action,
        status: str,
        outcome: str,
        details: Mapping[str, str | int | None],
    ) -> ToolRunRecord:
        if action not in {Action.LIST_PROCESSES, Action.SYSTEM_INFO}:
            raise ValueError(f"{action.value} is not enabled for direct tool runs")
        if status not in {"completed", "failed"}:
            raise ValueError("tool run status must be completed or failed")

        record = ToolRunRecord(
            run_id=str(uuid.uuid4()),
            action=action.value,
            status=status,
            outcome=outcome,
            details_json=json.dumps(details, ensure_ascii=False, separators=(",", ":")),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with closing(self._connect()) as connection:
            with connection:
                connection.execute(
                    """
                    INSERT INTO tool_runs (run_id, action, status, outcome, details_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record.run_id,
                        record.action,
                        record.status,
                        record.outcome,
                        record.details_json,
                        record.created_at,
                    ),
                )
        return record

    def list_tool_runs(self, limit: int = 20) -> list[ToolRunRecord]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")

        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT run_id, action, status, outcome, details_json, created_at
                FROM tool_runs
                ORDER BY created_at DESC, run_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            ToolRunRecord(
                run_id=row["run_id"],
                action=row["action"],
                status=row["status"],
                outcome=row["outcome"],
                details_json=row["details_json"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def list_tasks(self, limit: int = 20) -> list[TaskRecord]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")

        with closing(self._connect()) as connection:
            rows = connection.execute(
                """
                SELECT task_id, request, summary, status, outcome, created_at
                FROM tasks
                ORDER BY created_at DESC, task_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [
            TaskRecord(
                task_id=row["task_id"],
                request=row["request"],
                summary=row["summary"],
                status=row["status"],
                outcome=row["outcome"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def get_task_details(self, task_id: str) -> TaskDetailRecord | None:
        with closing(self._connect()) as connection:
            row = connection.execute(
                """
                SELECT task_id, request, summary, status, outcome, created_at
                FROM tasks
                WHERE task_id = ?
                """,
                (task_id,),
            ).fetchone()
            if row is None:
                return None

            step_rows = connection.execute(
                """
                SELECT position, action, target, value, condition, risk, status
                FROM task_steps
                WHERE task_id = ?
                ORDER BY position
                """,
                (task_id,),
            ).fetchall()
            event_rows = connection.execute(
                """
                SELECT event_type, details_json, created_at
                FROM task_events
                WHERE task_id = ?
                ORDER BY event_id
                """,
                (task_id,),
            ).fetchall()

        return TaskDetailRecord(
            task=TaskRecord(
                task_id=row["task_id"],
                request=row["request"],
                summary=row["summary"],
                status=row["status"],
                outcome=row["outcome"],
                created_at=row["created_at"],
            ),
            steps=tuple(
                TaskStepRecord(
                    position=step["position"],
                    action=step["action"],
                    target=step["target"],
                    value=step["value"],
                    condition=step["condition"],
                    risk=step["risk"],
                    status=step["status"],
                )
                for step in step_rows
            ),
            events=tuple(
                TaskEventRecord(
                    event_type=event["event_type"],
                    details_json=event["details_json"],
                    created_at=event["created_at"],
                )
                for event in event_rows
            ),
        )
