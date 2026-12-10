from __future__ import annotations

import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path


_TEXT_EXTENSIONS = {
    ".adml",
    ".admx",
    ".json",
    ".jsonl",
    ".md",
    ".mdx",
    ".ps1",
    ".txt",
    ".yaml",
    ".yml",
}
_SKIP_DIRECTORIES = {".git", ".venv", "__pycache__", "node_modules"}
_MAX_FILE_BYTES = 64 * 1024 * 1024
_CHUNK_CHARS = 8000
_CHUNK_OVERLAP = 400
_COMMIT_BATCH_SIZE = 5000
_SEARCH_CANDIDATES_PER_HIT = 12


@dataclass(frozen=True)
class IndexReport:
    files_seen: int
    files_indexed: int
    files_unchanged: int
    files_skipped: int
    chunks_indexed: int
    errors: tuple[str, ...]
    error_count: int


@dataclass(frozen=True)
class KnowledgeHit:
    source_root: str
    relative_path: str
    chunk_number: int
    excerpt: str


class KnowledgeIndex:
    """Local-only FTS index. Indexed content is stored as data and never executed."""

    def __init__(self, path: Path, *, initialize: bool = True) -> None:
        self.path = path
        if not initialize:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS indexed_files (
                    source_root TEXT NOT NULL,
                    relative_path TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    mtime_ns INTEGER NOT NULL,
                    PRIMARY KEY (source_root, relative_path)
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
                    source_root UNINDEXED,
                    relative_path UNINDEXED,
                    chunk_number UNINDEXED,
                    content
                );
                """
            )

    def index_roots(self, roots: list[Path]) -> IndexReport:
        if not roots:
            raise ValueError("at least one source root is required")

        files_seen = 0
        files_indexed = 0
        files_unchanged = 0
        files_skipped = 0
        chunks_indexed = 0
        errors: list[str] = []
        error_count = 0

        def note_error(message: str) -> None:
            nonlocal error_count
            error_count += 1
            if len(errors) < 20:
                errors.append(message)

        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("PRAGMA synchronous = NORMAL")
            for requested_root in roots:
                root = requested_root.resolve()
                if not root.is_dir():
                    raise ValueError(f"knowledge source is not a directory: {root}")
                source_root = str(root)
                existing = {
                    relative_path: (size, mtime_ns)
                    for relative_path, size, mtime_ns in connection.execute(
                        """
                        SELECT relative_path, size, mtime_ns
                        FROM indexed_files
                        WHERE source_root = ?
                        """,
                        (source_root,),
                    )
                }
                seen: set[str] = set()
                pending_changes = 0
                walk_failed = False

                def walk_error(error: OSError) -> None:
                    nonlocal walk_failed
                    walk_failed = True
                    note_error(str(error))

                for directory, directories, filenames in os.walk(
                    root,
                    topdown=True,
                    onerror=walk_error,
                    followlinks=False,
                ):
                    directories[:] = sorted(
                        name
                        for name in directories
                        if name.casefold() not in _SKIP_DIRECTORIES
                        and not (Path(directory) / name).is_symlink()
                    )
                    for filename in filenames:
                        path = Path(directory) / filename
                        if path.suffix.casefold() not in _TEXT_EXTENSIONS or path.is_symlink():
                            continue

                        files_seen += 1
                        relative_path = path.relative_to(root).as_posix()
                        seen.add(relative_path)
                        try:
                            stat = path.stat()
                        except OSError as exc:
                            note_error(f"{path}: {exc}")
                            continue

                        if stat.st_size > _MAX_FILE_BYTES:
                            files_skipped += 1
                            if relative_path in existing:
                                if relative_path in existing:
                                    self._delete_file(connection, source_root, relative_path)
                                pending_changes += 1
                            continue

                        if existing.get(relative_path) == (stat.st_size, stat.st_mtime_ns):
                            files_unchanged += 1
                            continue

                        try:
                            content = path.read_text(encoding="utf-8-sig", errors="replace")
                        except OSError as exc:
                            note_error(f"{path}: {exc}")
                            continue

                        self._delete_file(connection, source_root, relative_path)
                        chunk_count = 0
                        for chunk_count, chunk in enumerate(_iter_chunks(content), start=1):
                            connection.execute(
                                """
                                INSERT INTO knowledge_fts
                                    (source_root, relative_path, chunk_number, content)
                                VALUES (?, ?, ?, ?)
                                """,
                                (source_root, relative_path, chunk_count, chunk),
                            )
                        connection.execute(
                            """
                            INSERT INTO indexed_files (source_root, relative_path, size, mtime_ns)
                            VALUES (?, ?, ?, ?)
                            ON CONFLICT(source_root, relative_path)
                            DO UPDATE SET size = excluded.size, mtime_ns = excluded.mtime_ns
                            """,
                            (source_root, relative_path, stat.st_size, stat.st_mtime_ns),
                        )
                        files_indexed += 1
                        chunks_indexed += chunk_count
                        pending_changes += 1
                        if pending_changes >= _COMMIT_BATCH_SIZE:
                            connection.commit()
                            pending_changes = 0

                stale_files = set() if walk_failed else set(existing) - seen
                for relative_path in stale_files:
                    self._delete_file(connection, source_root, relative_path)
                    pending_changes += 1
                    if pending_changes >= _COMMIT_BATCH_SIZE:
                        connection.commit()
                        pending_changes = 0
                connection.commit()

        return IndexReport(
            files_seen=files_seen,
            files_indexed=files_indexed,
            files_unchanged=files_unchanged,
            files_skipped=files_skipped,
            chunks_indexed=chunks_indexed,
            errors=tuple(errors),
            error_count=error_count,
        )

    def search(self, query: str, limit: int = 10) -> tuple[KnowledgeHit, ...]:
        if not 1 <= limit <= 50:
            raise ValueError("search limit must be between 1 and 50")
        if not query.strip() or len(query) > 300:
            raise ValueError("search query must be non-empty and at most 300 characters")

        terms = list(dict.fromkeys(re.findall(r"\w+", query.lower(), flags=re.UNICODE)))[:12]
        if not terms:
            raise ValueError("search query must contain at least one word")
        quoted = [f'"{term}"' for term in terms]
        # Prefer passages with every term, then fill with partial matches for sparse references.
        all_terms = " AND ".join(quoted)
        match_queries = [all_terms]
        if len(quoted) > 1:
            any_term = " OR ".join(quoted)
            match_queries.append(f"({any_term}) NOT ({all_terms})")

        if not self.path.is_file():
            raise FileNotFoundError("No knowledge index found. Run 'kestrel knowledge index' first.")
        uri = self.path.resolve().as_uri() + "?mode=ro"
        hits: list[KnowledgeHit] = []
        seen_files: set[tuple[str, str]] = set()
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            for match_query in match_queries:
                # Inspect a bounded number of candidates instead of pulling every matching passage.
                rows = connection.execute(
                    """
                    SELECT source_root, relative_path, chunk_number,
                           snippet(knowledge_fts, 3, '[', ']', '...', 12) AS excerpt
                    FROM knowledge_fts
                    WHERE knowledge_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                    """,
                    (match_query, limit * _SEARCH_CANDIDATES_PER_HIT),
                )
                try:
                    for root, path, chunk, excerpt in rows:
                        if (root, path) in seen_files:
                            continue
                        seen_files.add((root, path))
                        hits.append(KnowledgeHit(root, path, chunk, excerpt))
                        if len(hits) == limit:
                            return tuple(hits)
                finally:
                    rows.close()
        return tuple(hits)

    @staticmethod
    def _delete_file(connection: sqlite3.Connection, source_root: str, relative_path: str) -> None:
        connection.execute(
            "DELETE FROM knowledge_fts WHERE source_root = ? AND relative_path = ?",
            (source_root, relative_path),
        )
        connection.execute(
            "DELETE FROM indexed_files WHERE source_root = ? AND relative_path = ?",
            (source_root, relative_path),
        )


def _iter_chunks(content: str) -> Iterator[str]:
    start = 0
    while start < len(content):
        end = min(start + _CHUNK_CHARS, len(content))
        if end < len(content):
            boundary = content.rfind("\n", start + _CHUNK_CHARS // 2, end)
            if boundary > start:
                end = boundary
        chunk = content[start:end].strip()
        if chunk:
            yield chunk
        if end == len(content):
            break
        start = max(start + 1, end - _CHUNK_OVERLAP)


def safe_terminal_text(text: str) -> str:
    return "".join(character if character.isprintable() or character == "\t" else " " for character in text)
