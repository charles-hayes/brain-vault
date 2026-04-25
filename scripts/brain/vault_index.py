"""Generate a lightweight vault index for subagents to consume.

One entry per note with {path, title, type, tags}. Body is NOT included — subagents
should only load full notes when strictly necessary.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path

from brain import schema

INDEXED_DIRS = ("notes", "projects", "sessions", "moc")


@dataclass(frozen=True)
class IndexEntry:
    path: str  # relative to vault root, POSIX-style
    title: str
    type: str
    tags: list[str]

    def to_dict(self) -> dict:
        return {"path": self.path, "title": self.title, "type": self.type, "tags": list(self.tags)}


def generate_index(vault_root: Path) -> list[IndexEntry]:
    """Walk the vault and return an IndexEntry per parseable note."""
    out: list[IndexEntry] = []
    for sub in INDEXED_DIRS:
        sub_path = vault_root / sub
        if not sub_path.exists():
            continue
        for md in sorted(sub_path.rglob("*.md")):
            try:
                note = schema.parse_note(md)
            except schema.ValidationError as e:
                print(f"vault_index: skipping malformed {md}: {e}", file=sys.stderr)
                continue
            rel = md.relative_to(vault_root).as_posix()
            out.append(IndexEntry(
                path=rel,
                title=note.title,
                type=note.type,
                tags=list(note.tags),
            ))
    return out


def to_json(entries: list[IndexEntry]) -> str:
    return json.dumps([e.to_dict() for e in entries], indent=2)
