from __future__ import annotations

import csv
import io
import os
import subprocess
import sys
import sysconfig
from dataclasses import dataclass
from typing import Any

from .plan import Action, PlanStep
from .policy import Risk, risk_for


class BlockExecutionError(RuntimeError):
    """Raised when a fixed block cannot complete or verify its read-only query."""


class BlockNotImplemented(RuntimeError):
    """Raised when a plan action has no fixed implementation yet."""


@dataclass(frozen=True)
class ProcessInfo:
    image_name: str
    process_id: int
    session_name: str
    session_number: str
    memory_usage: str


@dataclass(frozen=True)
class SystemInfo:
    os_name: str
    os_release: str
    os_version: str
    architecture: str
    logical_cpu_count: int | None


@dataclass(frozen=True)
class BlockDefinition:
    action: Action
    risk: Risk
    read_only: bool
    input_schema: dict[str, Any]


_PROCESS_LIST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"const": Action.LIST_PROCESSES.value},
        "target": {"const": ""},
        "value": {"const": ""},
        "when": {"const": "now"},
    },
    "required": ["action", "target", "value", "when"],
    "additionalProperties": False,
}

_SYSTEM_INFO_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action": {"const": Action.SYSTEM_INFO.value},
        "target": {"const": ""},
        "value": {"const": ""},
        "when": {"const": "now"},
    },
    "required": ["action", "target", "value", "when"],
    "additionalProperties": False,
}


class BlockCatalog:
    """Registry for fixed blocks; only read-only system probes are live."""

    def __init__(self) -> None:
        self._definitions = {
            Action.LIST_PROCESSES: BlockDefinition(
                action=Action.LIST_PROCESSES,
                risk=risk_for(Action.LIST_PROCESSES),
                read_only=True,
                input_schema=_PROCESS_LIST_SCHEMA,
            ),
            Action.SYSTEM_INFO: BlockDefinition(
                action=Action.SYSTEM_INFO,
                risk=risk_for(Action.SYSTEM_INFO),
                read_only=True,
                input_schema=_SYSTEM_INFO_SCHEMA,
            ),
        }

    @property
    def definitions(self) -> tuple[BlockDefinition, ...]:
        return tuple(self._definitions.values())

    def execute(self, step: PlanStep) -> tuple[ProcessInfo, ...] | SystemInfo:
        definition = self._definitions.get(step.action)
        if definition is None:
            raise BlockNotImplemented(f"{step.action.value} is not implemented; it remains dry-run-only")
        if not definition.read_only or definition.risk is not Risk.SAFE:
            raise BlockNotImplemented(f"{step.action.value} is not enabled for execution")
        if step.target or step.value or step.when.casefold() != "now":
            raise BlockExecutionError(f"{step.action.value} accepts no arguments and must run now")

        if step.action is Action.LIST_PROCESSES:
            return _list_processes()
        if step.action is Action.SYSTEM_INFO:
            return _system_info()
        raise BlockNotImplemented(f"{step.action.value} is not implemented")


def _system_info() -> SystemInfo:
    if sys.platform != "win32":
        raise BlockExecutionError("system_info is available only on Windows")

    version = sys.getwindowsversion()
    return SystemInfo(
        os_name="Windows",
        os_release=f"{version.major}.{version.minor}",
        os_version=str(version.build),
        architecture=sysconfig.get_platform(),
        logical_cpu_count=os.cpu_count(),
    )


def _list_processes() -> tuple[ProcessInfo, ...]:
    if os.name != "nt":
        raise BlockExecutionError("list_processes is available only on Windows")

    try:
        result = subprocess.run(
            ["tasklist.exe", "/FO", "CSV", "/NH"],
            check=False,
            capture_output=True,
            text=True,
            encoding="mbcs",
            errors="replace",
            timeout=10,
            shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except FileNotFoundError as exc:
        raise BlockExecutionError("tasklist.exe was not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise BlockExecutionError("tasklist.exe timed out after 10 seconds") from exc
    except OSError as exc:
        raise BlockExecutionError(f"could not start tasklist.exe: {exc}") from exc

    if result.returncode != 0:
        detail = result.stderr.strip()[:200] or "no error text"
        raise BlockExecutionError(f"tasklist.exe exited with code {result.returncode}: {detail}")

    processes: list[ProcessInfo] = []
    for line_number, row in enumerate(csv.reader(io.StringIO(result.stdout)), 1):
        if not row:
            continue
        if len(row) != 5:
            raise BlockExecutionError(f"unexpected tasklist CSV shape on row {line_number}")
        try:
            process_id = int(row[1])
        except ValueError as exc:
            raise BlockExecutionError(f"invalid process ID on tasklist row {line_number}") from exc
        processes.append(
            ProcessInfo(
                image_name=row[0],
                process_id=process_id,
                session_name=row[2],
                session_number=row[3],
                memory_usage=row[4],
            )
        )

    return tuple(processes)
