from __future__ import annotations

from io import StringIO
import os
import re
import unittest
from unittest.mock import patch

from kestrel.ui import TerminalUI


class TerminalStream(StringIO):
    def __init__(self, encoding: str = "utf-8") -> None:
        self._encoding = encoding
        self.was_flushed = False
        super().__init__()

    @property
    def encoding(self) -> str:
        return self._encoding

    def isatty(self) -> bool:
        return True

    def flush(self) -> None:
        self.was_flushed = True
        super().flush()


class FlightDeckTests(unittest.TestCase):
    def test_redirected_banner_is_ascii_and_plain_by_default(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            ui = TerminalUI(StringIO())
        banner = ui.banner()
        self.assertTrue(banner.isascii())
        self.assertIn("KESTREL / FLIGHT DECK", banner)
        self.assertNotIn("\x1b", banner)
        self.assertIn("Dry-run only", banner)
        self.assertIn("Not connected", banner)

    def test_legacy_encoding_falls_back_to_ascii_even_interactively(self) -> None:
        ui = TerminalUI(TerminalStream("cp437"), color=False)
        self.assertTrue(ui.banner().isascii())
        self.assertEqual(ui.prompt(), "kestrel > ")

    def test_utf8_terminal_uses_frame_and_flushes_the_prompt(self) -> None:
        stream = TerminalStream()
        ui = TerminalUI(stream, color=False)
        self.assertTrue(ui.banner().startswith("╭"))
        ui.write(ui.prompt(), end="")
        self.assertTrue(stream.was_flushed)
        self.assertEqual(stream.getvalue(), "kestrel › ")

    def test_narrow_banner_and_help_do_not_clip_or_wrap_at_terminal_edge(self) -> None:
        for columns in (20, 25, 32, 80):
            with self.subTest(columns=columns), patch(
                "kestrel.ui.shutil.get_terminal_size", return_value=os.terminal_size((columns, 24))
            ), patch.dict(os.environ, {}, clear=True):
                ui = TerminalUI(TerminalStream(), color=True)
                visible = re.sub(r"\x1b\[[0-9;]*m", "", ui.banner())
                self.assertTrue(all(len(line) < columns for line in visible.splitlines()))
                self.assertTrue(all(len(line) < columns for line in ui.help_text().splitlines()))
                self.assertIn("Dry-run only", visible)
                self.assertIn("Not connected", visible)

    def test_no_color_overrides_force_color_environment(self) -> None:
        with patch.dict(os.environ, {"NO_COLOR": "1", "FORCE_COLOR": "1"}, clear=True):
            ui = TerminalUI(TerminalStream())
        self.assertNotIn("\x1b", ui.banner())
