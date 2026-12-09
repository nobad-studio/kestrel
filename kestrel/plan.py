from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from typing import Any


class Action(str, Enum):
    SET_SLEEP = "set_sleep"
    SET_POWER_PLAN = "set_power_plan"
    SET_BRIGHTNESS = "set_brightness"
    SHUTDOWN = "shutdown"
    RESTART = "restart"
    CLOSE_APP = "close_app"
    LIST_PROCESSES = "list_processes"
    SYSTEM_INFO = "system_info"
    NETWORK_DIAGNOSE = "network_diagnose"
    FLUSH_DNS = "flush_dns"
    PING = "ping"
    SET_METERED = "set_metered"
    PAUSE_UPDATES = "pause_updates"
    CLEAR_TEMP = "clear_temp"
    REPORT = "report"
    REFUSE = "refuse"


class PlanFormatError(ValueError):
    """Raised when a proposed structured plan is malformed."""


@dataclass(frozen=True)
class PlanStep:
    action: Action
    target: str
    value: str
    when: str

    @classmethod
    def from_dict(cls, raw: Any, index: int) -> PlanStep:
        if not isinstance(raw, dict):
            raise PlanFormatError(f"step {index} must be an object")

        required = {"action", "target", "value", "when"}
        if set(raw) != required:
            missing = sorted(required - set(raw))
            extra = sorted(set(raw) - required)
            details = []
            if missing:
                details.append(f"missing fields: {', '.join(missing)}")
            if extra:
                details.append(f"unsupported fields: {', '.join(extra)}")
            raise PlanFormatError(f"step {index}: {'; '.join(details)}")

        if any(not isinstance(raw[key], str) for key in required):
            raise PlanFormatError(f"step {index} fields must all be strings")

        try:
            action = Action(raw["action"])
        except ValueError as exc:
            raise PlanFormatError(f"step {index} has unsupported action") from exc

        for field in ("target", "value", "when"):
            value = raw[field]
            if len(value) > 200 or "\x00" in value:
                raise PlanFormatError(f"step {index} {field} is invalid or too long")

        return cls(
            action=action,
            target=raw["target"],
            value=raw["value"],
            when=raw["when"],
        )


@dataclass(frozen=True)
class Plan:
    summary: str
    blocked: bool
    steps: tuple[PlanStep, ...]

    @classmethod
    def from_json(cls, text: str) -> Plan:
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise PlanFormatError(f"invalid JSON: {exc.msg}") from exc
        return cls.from_dict(raw)

    @classmethod
    def from_dict(cls, raw: Any) -> Plan:
        if not isinstance(raw, dict):
            raise PlanFormatError("plan must be a JSON object")

        required = {"summary", "blocked", "steps"}
        if set(raw) != required:
            missing = sorted(required - set(raw))
            extra = sorted(set(raw) - required)
            details = []
            if missing:
                details.append(f"missing fields: {', '.join(missing)}")
            if extra:
                details.append(f"unsupported fields: {', '.join(extra)}")
            raise PlanFormatError(f"plan: {'; '.join(details)}")

        if not isinstance(raw["summary"], str) or not raw["summary"].strip():
            raise PlanFormatError("summary must be a non-empty string")
        if len(raw["summary"]) > 500 or "\x00" in raw["summary"]:
            raise PlanFormatError("summary is invalid or too long")
        if not isinstance(raw["blocked"], bool):
            raise PlanFormatError("blocked must be a boolean")
        if not isinstance(raw["steps"], list) or len(raw["steps"]) > 12:
            raise PlanFormatError("steps must be a list with at most 12 items")

        steps = tuple(PlanStep.from_dict(step, index) for index, step in enumerate(raw["steps"], 1))
        if raw["blocked"]:
            if len(steps) > 1 or any(step.action is not Action.REFUSE for step in steps):
                raise PlanFormatError("a blocked plan may contain only one refuse step")
        else:
            if not steps:
                raise PlanFormatError("an unblocked plan must contain at least one step")
            if any(step.action is Action.REFUSE for step in steps):
                raise PlanFormatError("refuse steps require blocked=true")

        return cls(summary=raw["summary"].strip(), blocked=raw["blocked"], steps=steps)

    def to_json(self) -> str:
        return json.dumps(
            {
                "summary": self.summary,
                "blocked": self.blocked,
                "steps": [
                    {
                        "action": step.action.value,
                        "target": step.target,
                        "value": step.value,
                        "when": step.when,
                    }
                    for step in self.steps
                ],
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )
