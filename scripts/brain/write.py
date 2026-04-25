"""Phase 5: persist notes atomically and propagate reverse-edge updates.

All filesystem mutations of the vault go through this module.
"""
from __future__ import annotations

import os
from pathlib import Path

from brain import merge as merge_mod
from brain import schema

SUBDIR_BY_TYPE: dict[str, str] = {
    "concept": "notes",
    "insight": "notes",
    "tool": "notes",
    "decision": "notes",
    "question": "notes",
    "project": "projects",
    "session": "sessions",
    "moc": "moc",
}


def _filename(note: schema.Note) -> str:
    slug = merge_mod.slugify(note.title)
    # The vault MOC index lives at _index.md by convention.
    if note.type == "moc" and slug == "index":
        return "_index.md"
    return f"{slug}.md"


def _subdir(note: schema.Note, override: str | None = None) -> str:
    if override is not None:
        return override
    return SUBDIR_BY_TYPE.get(note.type, "notes")


def write_note_atomic(vault_root: Path, note: schema.Note, *, subdir: str | None = None) -> Path:
    """Atomically write a single note. Returns the final path."""
    sub = _subdir(note, subdir)
    folder = vault_root / sub
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / _filename(note)
    tmp = final.with_suffix(".md.tmp")
    tmp.write_text(schema.serialize(note), encoding="utf-8")
    os.replace(tmp, final)
    return final


def write_note(vault_root: Path, note: schema.Note, *, subdir: str | None = None) -> Path:
    """Convenience wrapper around write_note_atomic."""
    return write_note_atomic(vault_root, note, subdir=subdir)


def apply_reverse_edge_updates(vault_root: Path, updates: list[merge_mod.ReverseEdgeUpdate]) -> None:
    """For each queued reverse-edge update, open the target note, add links, rewrite atomically.

    Idempotent: adding a link that's already present is a no-op.
    Body of the target is never touched.
    """
    # Group by target slug to minimize reopens.
    by_slug: dict[str, list[merge_mod.ReverseEdgeUpdate]] = {}
    for upd in updates:
        by_slug.setdefault(upd.target_slug, []).append(upd)

    for slug, upds in by_slug.items():
        path = _find_note_by_slug(vault_root, slug)
        if path is None:
            continue  # target went missing since Phase 4 — log elsewhere, don't crash
        note = schema.parse_note(path)
        for u in upds:
            for link in u.links_to_add:
                if link not in note.edges[u.edge_key]:
                    note.edges[u.edge_key].append(link)
        write_note_atomic(vault_root, note, subdir=SUBDIR_BY_TYPE.get(note.type, "notes"))


def _find_note_by_slug(vault_root: Path, slug: str) -> Path | None:
    for sub in ("notes", "projects", "sessions", "moc"):
        candidate = vault_root / sub / f"{slug}.md"
        if candidate.exists():
            return candidate
    return None


def update_mocs(vault_root: Path, *, new_notes: list[schema.Note]) -> None:
    """Append new session links to _index.md's Recent sessions section.

    Topic MOC updates (adding notes to topic-<slug>.md) are stubbed in v1 — Claude
    handles them directly in the slash command orchestration. This function keeps
    the _index.md recent-sessions tail fresh, which is mechanical.

    If the '## Recent sessions' marker is missing, the section is appended to the
    end of the file so this function works on any _index.md.
    """
    index_path = vault_root / "moc" / "_index.md"
    if not index_path.exists():
        return
    text = index_path.read_text(encoding="utf-8")
    session_links = [
        f"- [[{merge_mod.slugify(n.title)}]]"
        for n in new_notes
        if n.type == "session"
    ]
    if not session_links:
        return
    marker = "## Recent sessions"
    block = "\n".join(session_links)
    if marker in text:
        updated = text.replace(marker, marker + "\n\n" + block, 1)
        # Remove the "*(none yet)*" placeholder if present.
        updated = updated.replace("*(none yet)*", "", 1)
    else:
        # Append section if missing.
        updated = text.rstrip() + f"\n\n{marker}\n\n{block}\n"
    tmp = index_path.with_suffix(".md.tmp")
    tmp.write_text(updated, encoding="utf-8")
    os.replace(tmp, index_path)
