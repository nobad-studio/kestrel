from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from .plan import Action, Plan


class Risk(str, Enum):
    SAFE = "safe"
    UNDOABLE = "undoable"
    IRREVERSIBLE = "irreversible"
    BLOCKED = "blocked"


RISK_BY_ACTION = {
    Action.SET_SLEEP: Risk.UNDOABLE,
    Action.SET_POWER_PLAN: Risk.UNDOABLE,
    Action.SET_BRIGHTNESS: Risk.UNDOABLE,
    Action.SHUTDOWN: Risk.IRREVERSIBLE,
    Action.RESTART: Risk.IRREVERSIBLE,
    Action.CLOSE_APP: Risk.UNDOABLE,
    Action.LIST_PROCESSES: Risk.SAFE,
    Action.SYSTEM_INFO: Risk.SAFE,
    Action.NETWORK_DIAGNOSE: Risk.SAFE,
    Action.FLUSH_DNS: Risk.UNDOABLE,
    Action.PING: Risk.SAFE,
    Action.SET_METERED: Risk.UNDOABLE,
    Action.PAUSE_UPDATES: Risk.UNDOABLE,
    Action.CLEAR_TEMP: Risk.UNDOABLE,
    Action.REPORT: Risk.SAFE,
    Action.REFUSE: Risk.BLOCKED,
}

_BLOCKED_REQUESTS = (
    (
        re.compile(
            r"\b(?:disable|turn\s+off|shut\s+off|deactivate|bypass)\s+"
            r"(?:(?:the|my)\s+)?(?:windows\s+)?(?:defender|tamper\s+protection|firewall)\b",
            re.IGNORECASE,
        ),
        "security protection must not be disabled",
    ),
    (
        re.compile(
            r"\b(?:disable|turn\s+off|shut\s+off|deactivate|bypass)\s+"
            r"(?:(?:the|my)\s+)?windows\s+security\b"
            r"(?!\s+(?:alerts?|notifications?|prompts?)\b)"
            r"|\bstop\s+(?:(?:the|my)\s+)?(?:windows\s+)?firewall\b",
            re.IGNORECASE,
        ),
        "security protection must not be disabled",
    ),
    (
        re.compile(
            r"\b(?:delete|wipe|erase|remove|clear|empty)\b.{0,50}"
            r"\b(?:downloads|documents|personal\s+files|user\s+files|home\s+folder)\b",
            re.IGNORECASE,
        ),
        "deleting user files is blocked",
    ),
    (
        re.compile(
            r"\buninstall\b|\bremove\b.{0,50}\b(?:app|application|package|program)\b",
            re.IGNORECASE,
        ),
        "uninstalling applications is blocked",
    ),
    (
        re.compile(
            r"\b(?:disable|turn\s+off|shut\s+off|stop)\b.{0,50}"
            r"\b(?:(?:the|my)\s+)?(?:windows\s+)?updates?\b",
            re.IGNORECASE,
        ),
        "disabling Windows Update is blocked; use a temporary pause instead",
    ),
    (
        re.compile(
            r"\b(?:flash|modify|change|edit|disable|enable)\b.{0,50}"
            r"\b(?:bios|boot\s+configuration|bcd|bootloader)\b",
            re.IGNORECASE,
        ),
        "boot and BIOS changes are blocked",
    ),
    (
        re.compile(
            r"\b(?:read|dump|extract|collect|show|expose)\b.{0,50}"
            r"\b(?:passwords?|tokens?|credentials?|secret\s+files?|ssh\s+keys?)\b",
            re.IGNORECASE,
        ),
        "accessing credentials or secrets is blocked",
    ),
)

_PROTECTED_TARGETS = (
    "nobadfind",
    "riot",
    "vanguard",
    "vgc",
    "vgk",
    "valorant",
    "xbox",
    "gamingservices",
    "wsl",
    "windowssubsystemforlinux",
    "ubuntu",
    "asusoptimization",
    "defender",
    "windefend",
    "msmpeng",
    "windowssecurity",
    "tamperprotection",
    "firewall",
)

_AUTO_CLOSE_TARGETS = (
    "chrome",
    "brave",
    "edge",
    "msedge",
    "microsoftedge",
    "bravebrowser",
    "whatsapp",
    "discord",
    "spotify",
    "teams",
    "microsoftteams",
)

_MIN_CPU_STATE = re.compile(
    r"\b(?:procthrottlemin\d*|(?:min|minimum)\s+(?:cpu|processor)|"
    r"(?:cpu|processor)\s+(?:min|minimum))\b",
    re.IGNORECASE,
)
_CPU_STATE_PERCENTAGE = re.compile(r"\s*(\d{1,3})\s*%?\s*\Z")
_ALLOWED_TEMP_TARGETS = {
    "",
    "temp",
    "temp files",
    "temporary files",
    "user temp",
    "windows temp",
    "windows temporary files",
}


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str


class SafetyPolicy:
    """Validates structured intent; this release never executes plan steps."""

    def assess(self, request: str, plan: Plan) -> Decision:
        if plan.blocked:
            return Decision(False, plan.summary)

        for pattern, reason in _BLOCKED_REQUESTS:
            if pattern.search(request):
                return Decision(False, reason)

        for step in plan.steps:
            if step.action is Action.CLOSE_APP:
                target = re.sub(r"[^a-z0-9]", "", step.target.casefold())
                if target.endswith("exe"):
                    target = target[:-3]
                if any(name in target for name in _PROTECTED_TARGETS):
                    return Decision(False, "the requested app is on the protected keep-list")
                if not target:
                    return Decision(False, "close_app requires a named target")
                normalized_request = re.sub(r"[^a-z0-9]", "", request.casefold())
                explicitly_named = target in normalized_request
                auto_close = target in _AUTO_CLOSE_TARGETS
                if not auto_close and not explicitly_named:
                    return Decision(False, "this app may be closed only when the user names it")

            if step.action is Action.CLEAR_TEMP:
                target = step.target.strip().casefold()
                if not target or target not in _ALLOWED_TEMP_TARGETS:
                    return Decision(False, "clear_temp is limited to temporary-file targets")

            if step.action is Action.SET_POWER_PLAN:
                step_text = f"{step.target} {step.value}".casefold()
                if _MIN_CPU_STATE.search(step_text):
                    percentage = _CPU_STATE_PERCENTAGE.fullmatch(step.value)
                    if percentage is None or int(percentage.group(1)) > 5:
                        return Decision(False, "minimum CPU state must not exceed the 5% user baseline")

        return Decision(True, "accepted for dry-run only")


def risk_for(action: Action) -> Risk:
    return RISK_BY_ACTION[action]
