"""Note schema: frontmatter shape, parsing, validation, serialization.

THE source of truth for note structure. Every other module imports from here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import frontmatter

KNOWLEDGE_NODE_TYPES = ("concept", "insight", "tool", "decision", "project", "session", "question")
STRUCTURAL_NODE_TYPES = ("moc",)
NODE_TYPES = KNOWLEDGE_NODE_TYPES + STRUCTURAL_NODE_TYPES

FORWARD_EDGES = ("enables", "extends", "used-in", "contradicts", "source", "related")
REVERSE_EDGES = ("enabled-by", "extended-by", "uses")
ALL_EDGE_KEYS = FORWARD_EDGES + REVERSE_EDGES

# Forward edge name → reverse edge name (or itself if symmetric)
RECIPROCAL: dict[str, str] = {
    "enables": "enabled-by",
    "extends": "extended-by",
    "used-in": "uses",
    "contradicts": "contradicts",
    "source": "source",
    "related": "related",
}

REQUIRED_FRONTMATTER_FIELDS = ("title", "type", "created", "updated", "tags")


class ValidationError(ValueError):
    """Raised when a note fails schema validation."""


@dataclass
class Note:
    title: str
    type: str
    created: str
    updated: str
    tags: list[str]
    edges: dict[str, list[str]]
    body: str
    path: Path | None = None
    extra_frontmatter: dict[str, Any] = field(default_factory=dict)


def parse_note(path: Path) -> Note:
    """Parse a markdown note file into a Note. Raises ValidationError on bad input."""
    text = path.read_text(encoding="utf-8")
    try:
        post = frontmatter.loads(text)
    except Exception as e:
        raise ValidationError(f"{path}: frontmatter parse failure: {e}") from e

    fm = post.metadata

    for required in REQUIRED_FRONTMATTER_FIELDS:
        if required not in fm:
            raise ValidationError(f"{path}: missing required field: {required}")

    if fm["type"] not in NODE_TYPES:
        raise ValidationError(f"{path}: invalid type: {fm['type']}")

    edges: dict[str, list[str]] = {key: [] for key in ALL_EDGE_KEYS}
    for key, value in fm.items():
        if key in REQUIRED_FRONTMATTER_FIELDS:
            continue
        if key in ALL_EDGE_KEYS:
            if not isinstance(value, list):
                raise ValidationError(f"{path}: edge '{key}' must be a list, got {type(value).__name__}")
            edges[key] = list(value)
        else:
            raise ValidationError(f"{path}: unknown edge key: {key}")

    return Note(
        title=str(fm["title"]),
        type=str(fm["type"]),
        created=str(fm["created"]),
        updated=str(fm["updated"]),
        tags=list(fm.get("tags", [])),
        edges=edges,
        body=post.content,
        path=path,
    )


def serialize(note: Note) -> str:
    """Render a Note back to markdown with frontmatter, preserving edge slot order."""
    lines = ["---"]
    lines.append(f"title: {_yaml_scalar(note.title)}")
    lines.append(f"type: {note.type}")
    lines.append(f"created: {note.created}")
    lines.append(f"updated: {note.updated}")
    lines.append(f"tags: [{', '.join(note.tags)}]")
    lines.append("")
    lines.append("# forward edges (authored by this note)")
    for key in FORWARD_EDGES:
        lines.append(f"{key}: {_yaml_list(note.edges.get(key, []))}")
    lines.append("")
    lines.append("# reverse edges (auto-maintained)")
    for key in REVERSE_EDGES:
        lines.append(f"{key}: {_yaml_list(note.edges.get(key, []))}")
    lines.append("---")
    lines.append("")
    body = note.body if note.body.endswith("\n") else note.body + "\n"
    return "\n".join(lines) + body


def _yaml_scalar(value: str) -> str:
    """Render a scalar string, quoting only when needed."""
    if any(ch in value for ch in ":#\n[]") or value != value.strip():
        escaped = value.replace('"', '\\"')
        return f'"{escaped}"'
    return value


def _yaml_list(items: list[str]) -> str:
    """Render a list of strings as inline YAML."""
    if not items:
        return "[]"
    return "[" + ", ".join(_yaml_scalar(item) for item in items) + "]"
