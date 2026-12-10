from __future__ import annotations

from io import StringIO
import os
import re
import unittest
from unittest.mock import patch

from kestrel.cli import run_interactive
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


class FlightDeckActivityTests(unittest.TestCase):
    def test_real_start_is_flushed_before_dispatch_and_ready_follows_result(self) -> None:
        output = TerminalStream()
        terminal = TerminalUI(output, color=False)
        inputs = iter(("/status", "/exit"))

        def run(argv: list[str]) -> int:
            self.assertEqual(argv, ["status"])
            self.assertIn("[RUNNING] Read capability and safety status", output.getvalue())
            self.assertTrue(output.was_flushed)
            terminal.write("Result")
            return 0

        with patch("kestrel.cli.sys.stdin", TerminalStream()), patch(
            "kestrel.cli.main", side_effect=run
        ), patch("kestrel.cli.monotonic", side_effect=(1, 1.05)):
            self.assertEqual(run_interactive(lambda: next(inputs), terminal), 0)

        visible = output.getvalue()
        self.assertLess(visible.index("Result"), visible.index("[READY] Completed in 50 ms"))
        self.assertNotIn("\x1b", visible)

    def test_error_and_interrupt_are_never_reported_as_success(self) -> None:
        for side_effect, result, expected in (
            ([1], 0, "[ERROR] Exit 1"),
            (KeyboardInterrupt, 130, "[STOPPED] Interrupted"),
        ):
            with self.subTest(expected=expected):
                output = TerminalStream()
                inputs = iter(("show running processes", "/exit"))
                with patch("kestrel.cli.sys.stdin", TerminalStream()), patch(
                    "kestrel.cli.main", side_effect=side_effect
                ) as dispatch:
                    actual = run_interactive(lambda: next(inputs), TerminalUI(output, color=False))
                self.assertEqual(actual, result)
                dispatch.assert_called_once_with(["request", "--text", "show running processes"])
                self.assertIn(expected, output.getvalue())
                self.assertNotIn("[READY]", output.getvalue())

    def test_redirected_input_or_output_does_not_add_activity(self) -> None:
        for input_stream, output in ((StringIO(), TerminalStream()), (TerminalStream(), StringIO())):
            with self.subTest(input_tty=input_stream.isatty()):
                inputs = iter(("/knowledge example", "/exit"))
                with patch("kestrel.cli.sys.stdin", input_stream), patch(
                    "kestrel.cli.main", return_value=0
                ) as dispatch:
                    self.assertEqual(run_interactive(lambda: next(inputs), TerminalUI(output)), 0)
                dispatch.assert_called_once_with(["knowledge", "search", "--query", "example"])
                self.assertNotIn("[RUNNING]", output.getvalue())
                self.assertNotIn("[READY]", output.getvalue())
