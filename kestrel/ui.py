from __future__ import annotations

import os
import shutil
import sys
import textwrap
from typing import TextIO


_COLORS = {
    "green": "\x1b[38;2;57;255;122m",
    "green_dim": "\x1b[38;2;43;191;92m",
    "amber": "\x1b[38;2;255;194;111m",
    "cyan": "\x1b[38;2;110;231;219m",
    "sage": "\x1b[38;2;151;165;169m",
    "heading": "\x1b[38;2;234;242;243m",
    "error": "\x1b[38;2;255;105;105m",
}
_RESET = "\x1b[0m"


class TerminalUI:
    def __init__(self, stream: TextIO | None = None, color: bool | None = None) -> None:
        self.stream = stream if stream is not None else sys.stdout
        self.color_enabled = self.supports_color(self.stream) if color is None else color
        self.width = max(1, min(76, shutil.get_terminal_size((80, 24)).columns - 1))
        self.unicode_enabled = self.stream.isatty() and self._supports_glyphs(self.stream)

    @staticmethod
    def _supports_glyphs(stream: TextIO) -> bool:
        try:
            "╭╮╰╯│─›".encode(getattr(stream, "encoding", None) or "ascii")
        except (LookupError, UnicodeEncodeError):
            return False
        return True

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
        if not end:
            self.stream.flush()

    def banner(self) -> str:
        framed = self.stream.isatty() and self.width >= 24
        width = self.width - 4 if framed else self.width
        rows = [("KESTREL / FLIGHT DECK", "cyan"), ("", "heading")]
        for label, text, tone in (
            ("TOOLS", "Read-only probes", "heading"),
            ("PLANS", "Dry-run only", "amber"),
            ("MODEL", "Not connected", "sage"),
        ):
            entry = f"{label:<8}{text}"
            if len(entry) <= width:
                rows.append((entry, tone))
            else:
                rows.extend(((label, "sage"), (text, tone)))
        body = [
            (line, tone)
            for text, tone in rows
            for line in textwrap.wrap(text, width=width) or [""]
        ]
        if not framed:
            return "\n".join(self.paint(line, tone) if line else "" for line, tone in body)

        top_left, top_right, bottom_left, bottom_right, h, v = (
            ("╭", "╮", "╰", "╯", "─", "│")
            if self.unicode_enabled
            else ("+", "+", "+", "+", "-", "|")
        )
        rule = h * (self.width - 2)
        side = self.paint(v, "sage")
        lines = [self.paint(f"{top_left}{rule}{top_right}", "sage")]
        for line, tone in body:
            lines.append(f"{side} {self.paint(line.ljust(width), tone)} {side}")
        lines.append(self.paint(f"{bottom_left}{rule}{bottom_right}", "sage"))
        return "\n".join(lines)

    def prompt(self) -> str:
        marker = "›" if self.unicode_enabled else ">"
        return f"{self.paint('kestrel', 'cyan')} {self.paint(marker, 'amber')} "

    def heading(self, text: str) -> str:
        marker = "─" if self.unicode_enabled else "-"
        return self.paint(f"{marker * 2} {text}", "cyan")

    def status(self, label: str, message: str, tone: str = "green") -> str:
        return f"{self.paint(f'[{label}]', tone)} {message}"

    def activity(self, phase: str, detail: str) -> None:
        """Write a durable event, never a spinner or cursor rewrite."""
        tag = f"[{phase}]"
        tone = {"RUNNING": "cyan", "READY": "green", "ERROR": "error", "STOPPED": "amber"}[phase]
        body = textwrap.wrap(f"{tag} {detail}", width=self.width)
        if body and body[0].startswith(tag):
            body[0] = self.paint(tag, tone) + body[0][len(tag):]
        self.write("\n".join(body))
        self.stream.flush()

    def help_text(self) -> str:
        sections = (
            "Commands: /help  /exit",
            "Inspect:  /status  /system  /processes",
            "Journal:  /tasks  /runs",
            "Lookup:   /knowledge <query>",
            "",
            "Read-only requests: show Kestrel status, show system info, show running processes, "
            "show tasks, show runs.",
            "Other planning is not connected; unsupported requests are not acted on.",
        )
        return "\n".join(
            line
            for section in sections
            for line in textwrap.wrap(section, width=self.width) or [""]
        )
