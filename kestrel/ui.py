from __future__ import annotations

import os
import shutil
import sys
from typing import TextIO


_COLORS = {
    "green": "\x1b[38;2;57;255;122m",
    "green_dim": "\x1b[38;2;43;191;92m",
    "amber": "\x1b[38;2;255;210;74m",
    "cyan": "\x1b[38;2;92;246;255m",
    "sage": "\x1b[38;2;95;141;104m",
    "heading": "\x1b[38;2;234;255;241m",
    "error": "\x1b[38;2;255;105;105m",
}
_RESET = "\x1b[0m"


class TerminalUI:
    def __init__(self, stream: TextIO | None = None, color: bool | None = None) -> None:
        self.stream = stream if stream is not None else sys.stdout
        self.color_enabled = self.supports_color(self.stream) if color is None else color
        self.width = min(72, max(40, shutil.get_terminal_size((80, 24)).columns - 2))
        encoding = getattr(self.stream, "encoding", None)
        normalized_encoding = (encoding or "utf-8").lower().replace("-", "").replace("_", "")
        self.unicode_enabled = normalized_encoding in {
            "utf8",
            "utf8sig",
            "65001",
            "cp65001",
            "cp437",
            "ibm437",
            "cp850",
            "ibm850",
        }

    @staticmethod
    def supports_color(stream: TextIO) -> bool:
        if "NO_COLOR" in os.environ:
            return False
        if "FORCE_COLOR" in os.environ:
            return os.environ["FORCE_COLOR"] not in {"", "0"}
        if not stream.isatty():
            return False
        if os.name == "nt":
            return bool(
                os.environ.get("WT_SESSION")
                or os.environ.get("TERM_PROGRAM") == "vscode"
                or os.environ.get("ANSICON")
                or os.environ.get("ConEmuANSI") == "ON"
            )
        return os.environ.get("TERM") not in {None, "", "dumb"}

    def paint(self, text: str, tone: str) -> str:
        if not self.color_enabled:
            return text
        return f"{_COLORS[tone]}{text}{_RESET}"

    def write(self, text: str = "", end: str = "\n") -> None:
        self.stream.write(text + end)

    def banner(self) -> str:
        width = self.width - 4
        horizontal = "─" if self.unicode_enabled else "-"
        left, right = ("│", "│") if self.unicode_enabled else ("|", "|")
        top_left, top_right, bottom_left, bottom_right = (
            ("╭", "╮", "╰", "╯")
            if self.unicode_enabled
            else ("+", "+", "+", "+")
        )
        top = f"{top_left}{horizontal * (self.width - 2)}{top_right}"
        bottom = f"{bottom_left}{horizontal * (self.width - 2)}{bottom_right}"
        rows = (
            ("KESTREL", "green"),
            ("AGENT CORE / TERMINAL INTERFACE", "cyan"),
            ("Planner: not connected  |  Plans: dry-run only", "sage"),
            ("Process query: read-only", "amber"),
        )
        body = [
            f"{left} {self.paint(text[:width].ljust(width), tone)} {right}"
            for text, tone in rows
        ]
        return "\n".join(
            [self.paint(top, "green_dim"), *body, self.paint(bottom, "green_dim")]
        )

    def prompt(self) -> str:
        marker = "›" if self.unicode_enabled else ">"
        return f"{self.paint('kestrel', 'green')} {self.paint(marker, 'cyan')} "

    def heading(self, text: str) -> str:
        marker = "─" if self.unicode_enabled else "-"
        return self.paint(f"{marker * 2} {text}", "cyan")

    def status(self, label: str, message: str, tone: str = "green") -> str:
        return f"{self.paint(f'[{label}]', tone)} {message}"

    def help_text(self) -> str:
        return (
            "Commands: /help  /status  /system  /processes  /tasks  /runs  /knowledge <query>  /exit\n"
            "Read-only requests: show Kestrel status, show system info, show running processes, "
            "show tasks, show runs.\n"
            "Other planning is not connected; unsupported requests are not acted on."
        )
