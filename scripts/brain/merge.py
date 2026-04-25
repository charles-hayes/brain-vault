"""Phase 4: merge subagent candidate notes into a coherent set.

Pure functions on in-memory data. No filesystem I/O. Output:
 - final_notes        : list of schema.Note ready for atomic write
 - reverse_edge_updates: patches to apply to pre-existing vault notes
 - unresolved_links    : human-readable log entries

Scope of this module:
 - Exact-title (slug) dedup across candidates
 - Edge target resolution against (peers ∪ existing vault index)
 - Unresolved edges downgrade to `related::`
 - Reverse-edge reciprocation per schema.RECIPROCAL

NOT in scope (deferred to slash command orchestrator):
 - Semantic near-duplicate dedup (Claude's call)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable

from brain import schema
from brain.vault_index import IndexEntry


def slugify(title: str) -> str:
    import re
    s = title.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def _wikilink(slug: str) -> str:
    return f"[[{slug}]]"


def _strip_wikilink(link: str) -> str:
    return link.strip().removeprefix("[[").removesuffix("]]")


@dataclass
class Candidate:
    title: str
    type: str
    body: str
    tags: list[str]
    proposed_edges: dict[str, list[str]]
    source_session: str


@dataclass
class ReverseEdgeUpdate:
    target_slug: str
    edge_key: str
    links_to_add: list[str]


@dataclass
class ResolutionResult:
    final_notes: list[schema.Note] = field(default_factory=list)
    reverse_edge_updates: list[ReverseEdgeUpdate] = field(default_factory=list)
    unresolved_links: list[str] = field(default_factory=list)


def merge_candidates(
    candidates: Iterable[Candidate],
    *,
    existing_index: list[IndexEntry],
) -> ResolutionResult:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    result = ResolutionResult()

    # Build resolvable slug universe: existing vault + this batch.
    existing_slugs = {slugify(e.title) for e in existing_index}
    existing_slug_to_path: dict[str, str] = {slugify(e.title): e.path for e in existing_index}

    # Group candidates by slug (exact-title dedup).
    by_slug: dict[str, list[Candidate]] = {}
    for c in candidates:
        by_slug.setdefault(slugify(c.title), []).append(c)

    peer_slugs = set(by_slug.keys())
    resolvable_slugs = peer_slugs | existing_slugs

    # Build Note objects for this batch.
    note_by_slug: dict[str, schema.Note] = {}
    for slug, group in by_slug.items():
        merged = _merge_group(group)
        note = schema.Note(
            title=merged.title,
            type=merged.type,
            created=now,
            updated=now,
            tags=list(merged.tags),
            edges={key: [] for key in schema.ALL_EDGE_KEYS},
            body=merged.body,
        )
        # Resolve each forward edge target.
        for edge_key in schema.FORWARD_EDGES:
            for link in merged.proposed_edges.get(edge_key, []):
                target_slug = slugify(_strip_wikilink(link))
                canonical = _wikilink(target_slug)
                if target_slug in resolvable_slugs or edge_key == "source":
                    # `source::` always resolves — points at session notes we create in the same run.
                    if canonical not in note.edges[edge_key]:
                        note.edges[edge_key].append(canonical)
                else:
                    if canonical not in note.edges["related"]:
                        note.edges["related"].append(canonical)
                    result.unresolved_links.append(
                        f"{slug}: unresolved {edge_key} → {canonical} (downgraded to related::)"
                    )
        note_by_slug[slug] = note

    # Reciprocate: for each forward edge in each new note, add the reverse edge somewhere.
    for slug, note in note_by_slug.items():
        for edge_key in schema.FORWARD_EDGES:
            reverse_key = schema.RECIPROCAL[edge_key]
            back_link = _wikilink(slug)
            for link in note.edges[edge_key]:
                target_slug = _strip_wikilink(link)
                if target_slug in note_by_slug:
                    target_note = note_by_slug[target_slug]
                    if back_link not in target_note.edges[reverse_key]:
                        target_note.edges[reverse_key].append(back_link)
                elif target_slug in existing_slugs:
                    result.reverse_edge_updates.append(ReverseEdgeUpdate(
                        target_slug=target_slug,
                        edge_key=reverse_key,
                        links_to_add=[back_link],
                    ))

    result.final_notes = list(note_by_slug.values())
    return result


def _merge_group(group: list[Candidate]) -> Candidate:
    """Merge same-slug candidates: union edges, concatenate sources, pick longest body."""
    if len(group) == 1:
        return group[0]
    merged_edges: dict[str, list[str]] = {key: [] for key in schema.FORWARD_EDGES}
    for c in group:
        for key, links in c.proposed_edges.items():
            for link in links:
                if link not in merged_edges[key]:
                    merged_edges[key].append(link)
    longest = max(group, key=lambda c: len(c.body))
    return Candidate(
        title=longest.title,
        type=longest.type,
        body=longest.body,
        tags=list({t for c in group for t in c.tags}),
        proposed_edges=merged_edges,
        source_session=longest.source_session,
    )
