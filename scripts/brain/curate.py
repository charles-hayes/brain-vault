"""Phase 2 curation helpers.

Only I/O + trivial summary stats live here. The "is this session substantive" judgment
is a Claude decision made in the /process-sessions slash command, not in code.
"""
from __future__ import annotations

from pathlib import Path


def peek_transcript(path: Path, *, byte_window: int = 2048) -> tuple[str, str]:
    """Return (head, tail) byte windows from a transcript.

    If file is smaller than byte_window, head = full content, tail = "" (no duplication).
    """
    size = path.stat().st_size
    with path.open("rb") as f:
        if size <= byte_window:
            return f.read().decode("utf-8", errors="replace").replace("\r\n", "\n"), ""
        head = f.read(byte_window).decode("utf-8", errors="replace").replace("\r\n", "\n")
        f.seek(-byte_window, 2)
        tail = f.read(byte_window).decode("utf-8", errors="replace").replace("\r\n", "\n")
        return head, tail


def count_messages(path: Path) -> int:
    """Count non-blank lines in a JSONL transcript."""
    if not path.exists() or path.stat().st_size == 0:
        return 0
    with path.open("r", encoding="utf-8", errors="replace") as f:
        return sum(1 for line in f if line.strip())


def session_size_bucket(size_bytes: int) -> str:
    """Categorize session size for curation heuristics."""
    if size_bytes < 1_000:
        return "tiny"
    if size_bytes < 10_000:
        return "small"
    if size_bytes < 100_000:
        return "medium"
    return "large"
