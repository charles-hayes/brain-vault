"""Vault integrity checks for /brain-doctor.

Read-only. Returns structured reports; the slash command prints them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from brain import merge as merge_mod
from brain import schema, vault_index


@dataclass(frozen=True)
class BrokenLink:
    source_path: str
    edge_key: str
    link: str


@dataclass(frozen=True)
class UnreciprocatedEdge:
    from_slug: str
    to_slug: str
    forward: str
    expected_reverse: str


@dataclass
class Report:
    broken_links: list[BrokenLink] = field(default_factory=list)
    orphan_notes: list[str] = field(default_factory=list)
    unreciprocated: list[UnreciprocatedEdge] = field(default_factory=list)


def check_all(vault_root: Path) -> Report:
    report = Report()
    index = vault_index.generate_index(vault_root)
    slug_to_entry: dict[str, vault_index.IndexEntry] = {
        merge_mod.slugify(e.title): e for e in index
    }

    # Parse all notes once.
    notes: dict[str, schema.Note] = {}
    for entry in index:
        try:
            notes[merge_mod.slugify(entry.title)] = schema.parse_note(vault_root / entry.path)
        except schema.ValidationError:
            continue

    # Broken links: any edge target not present in the index.
    for slug, note in notes.items():
        for key in schema.ALL_EDGE_KEYS:
            for link in note.edges[key]:
                target = link.strip().removeprefix("[[").removesuffix("]]")
                target_slug = merge_mod.slugify(target)
                if target_slug not in slug_to_entry:
                    report.broken_links.append(BrokenLink(
                        source_path=str((vault_root / notes[slug].path).as_posix()) if notes[slug].path else slug,
                        edge_key=key,
                        link=link,
                    ))

    # Orphans: no inbound edges from any other note.
    inbound: dict[str, int] = {slug: 0 for slug in notes}
    for slug, note in notes.items():
        for key in schema.ALL_EDGE_KEYS:
            for link in note.edges[key]:
                target = link.strip().removeprefix("[[").removesuffix("]]")
                tslug = merge_mod.slugify(target)
                if tslug in inbound and tslug != slug:
                    inbound[tslug] += 1
    for slug, count in inbound.items():
        if count == 0 and notes[slug].type not in ("moc", "session"):
            # MOCs and sessions are allowed to be "orphans" in the inbound sense.
            report.orphan_notes.append(slug)

    # Unreciprocated edges.
    for slug, note in notes.items():
        for forward in schema.FORWARD_EDGES:
            reverse = schema.RECIPROCAL[forward]
            for link in note.edges[forward]:
                target = merge_mod.slugify(link.strip().removeprefix("[[").removesuffix("]]"))
                if target not in notes:
                    continue  # already counted as broken link
                expected_back = f"[[{slug}]]"
                if expected_back not in notes[target].edges[reverse]:
                    report.unreciprocated.append(UnreciprocatedEdge(
                        from_slug=slug, to_slug=target, forward=forward, expected_reverse=reverse,
                    ))

    return report
