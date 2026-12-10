from __future__ import annotations

import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from kestrel.cli import main
from kestrel.knowledge import KnowledgeIndex, safe_terminal_text


class KnowledgeIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name) / "reference"
        self.root.mkdir()
        self.database = Path(self.temp_dir.name) / "knowledge.sqlite3"
        self.index = KnowledgeIndex(self.database)

    def test_indexes_supported_files_and_skips_non_text_files(self) -> None:
        (self.root / "guide.md").write_text("alphaindexmarker for local search", encoding="utf-8")
        nested = self.root / "nested"
        nested.mkdir()
        (nested / "policy.yml").write_text("betapolicymarker", encoding="utf-8")
        (self.root / "image.png").write_bytes(b"not searchable")

        report = self.index.index_roots([self.root])

        self.assertEqual((report.files_seen, report.files_indexed, report.error_count), (2, 2, 0))
        hits = self.index.search("alphaindexmarker")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].relative_path, "guide.md")
        self.assertEqual(hits[0].chunk_number, 1)

    def test_oversized_file_is_skipped_and_removed_from_existing_index(self) -> None:
        document = self.root / "large.md"
        document.write_text("oversizedmarker", encoding="utf-8")
        self.index.index_roots([self.root])

        with patch("kestrel.knowledge._MAX_FILE_BYTES", 1):
            report = self.index.index_roots([self.root])

        self.assertEqual(report.files_skipped, 1)
        self.assertEqual(self.index.search("oversizedmarker"), ())

    def test_incremental_index_updates_changed_files_and_removes_deleted_files(self) -> None:
        document = self.root / "change.md"
        document.write_text("beforemarker", encoding="utf-8")
        self.index.index_roots([self.root])

        unchanged = self.index.index_roots([self.root])
        self.assertEqual((unchanged.files_indexed, unchanged.files_unchanged), (0, 1))

        document.write_text("aftermarker", encoding="utf-8")
        updated = self.index.index_roots([self.root])
        self.assertEqual(updated.files_indexed, 1)
        self.assertEqual(self.index.search("beforemarker"), ())
        self.assertEqual(len(self.index.search("aftermarker")), 1)

        document.unlink()
        self.index.index_roots([self.root])
        self.assertEqual(self.index.search("aftermarker"), ())

    def test_search_cli_shows_cited_local_path(self) -> None:
        (self.root / "citation.md").write_text("citationmarker passage", encoding="utf-8")
        output = StringIO()

        with redirect_stdout(output):
            indexed = main(
                [
                    "knowledge",
                    "index",
                    "--root",
                    str(self.root),
                    "--db",
                    str(self.database),
                ]
            )
            searched = main(
                [
                    "knowledge",
                    "search",
                    "--query",
                    "citationmarker",
                    "--db",
                    str(self.database),
                ]
            )

        self.assertEqual(indexed, 0)
        self.assertEqual(searched, 0)
        self.assertIn("citation.md", output.getvalue())
        self.assertIn("citationmarker", output.getvalue())

    def test_search_prefers_passages_covering_every_term(self) -> None:
        (self.root / "overview.md").write_text("kernel " * 60, encoding="utf-8")
        (self.root / "thermal.md").write_text("temperature thermal", encoding="utf-8")
        (self.root / "power-guide.md").write_text(
            "background " * 400 + "thermal kernel",
            encoding="utf-8",
        )
        self.index.index_roots([self.root])

        hits = self.index.search("kernel thermal", limit=3)

        self.assertEqual(hits[0].relative_path, "power-guide.md")
        self.assertCountEqual([hit.relative_path for hit in hits[1:]], ["overview.md", "thermal.md"])
        self.assertIn("[thermal]", hits[0].excerpt)
        self.assertIn("[kernel]", hits[0].excerpt)

    def test_search_deduplicates_chunks_but_not_same_relative_path_in_distinct_roots(self) -> None:
        second_root = self.root.parent / "second"
        second_root.mkdir()
        (self.root / "catalog.md").write_text(
            ("recoverymarker " * 600 + "\n") * 5,
            encoding="utf-8",
        )
        (second_root / "catalog.md").write_text("recoverymarker manual second", encoding="utf-8")
        report = self.index.index_roots([self.root, second_root])

        hits = self.index.search("recoverymarker", limit=2)

        self.assertGreater(report.chunks_indexed, 2)
        self.assertEqual(len(hits), 2)
        self.assertCountEqual([hit.source_root for hit in hits], [str(self.root.resolve()), str(second_root.resolve())])

    def test_search_treats_user_punctuation_as_text_and_deduplicates_repeated_words(self) -> None:
        (self.root / "one.md").write_text("Windows device backup", encoding="utf-8")
        (self.root / "two.md").write_text("device", encoding="utf-8")
        self.index.index_roots([self.root])

        self.assertEqual(self.index.search('"(Windows) backup*"'), self.index.search("windows backup"))
        self.assertEqual(
            self.index.search("WINDOWS " * 14 + "backup"),
            self.index.search("windows backup"),
        )

    def test_search_cli_does_not_create_missing_index(self) -> None:
        missing = self.root.parent / "not-created" / "knowledge.sqlite3"
        output = StringIO()

        with redirect_stderr(output):
            status = main(["knowledge", "search", "--query", "Windows", "--db", str(missing)])

        self.assertNotEqual(status, 0)
        self.assertIn("No knowledge index found.", output.getvalue())
        self.assertFalse(missing.parent.exists())

    def test_search_leaves_index_bytes_unchanged(self) -> None:
        (self.root / "notes.md").write_text("reference marker", encoding="utf-8")
        self.index.index_roots([self.root])
        before = self.database.read_bytes()

        hits = KnowledgeIndex(self.database, initialize=False).search("reference")

        self.assertEqual(hits[0].relative_path, "notes.md")
        self.assertEqual(before, self.database.read_bytes())

    def test_terminal_text_removes_control_characters(self) -> None:
        rendered = safe_terminal_text("safe\x1b[31m text\x07")

        self.assertNotIn("\x1b", rendered)
        self.assertNotIn("\x07", rendered)
        self.assertIn("safe", rendered)


if __name__ == "__main__":
    unittest.main()
