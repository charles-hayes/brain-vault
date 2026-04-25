"""Phase 1: discover Claude Code session JSONL files newer than our watermark.

Claude Code stores each project's transcripts in ~/.claude/projects/<project-dir>/<session-id>.jsonl.
This module walks that tree, diffs against the per-project watermark, and applies .brainignore.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pathspec

from brain.watermark import Watermarks, get_last_session


@dataclass(frozen=True)
class Candidate:
    project: str
    session_id: str
    jsonl_path: Path
    size: int


def default_claude_projects_root() -> Path:
    return Path.home() / ".claude" / "projects"


def load_brainignore(vault_root: Path) -> list[str]:
    """Load non-comment, non-blank lines from brain/.brainignore."""
    path = vault_root / ".brainignore"
    if not path.exists():
        return []
    patterns: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        patterns.append(line)
    return patterns


def discover_sessions(
    *,
    claude_projects_root: Path,
    watermarks: Watermarks,
    brainignore_patterns: list[str],
) -> list[Candidate]:
    """Return all JSONL sessions newer than the watermark, minus ignored projects."""
    if not claude_projects_root.exists():
        return []

    spec = pathspec.PathSpec.from_lines("gitwildmatch", brainignore_patterns)
    out: list[Candidate] = []
    for project_dir in sorted(p for p in claude_projects_root.iterdir() if p.is_dir()):
        project_name = project_dir.name
        if spec.match_file(project_name):
            continue
        last = get_last_session(watermarks, project_name)
        for jsonl in sorted(project_dir.glob("*.jsonl")):
            session_id = jsonl.stem
            if session_id == last:
                continue
            stat = jsonl.stat()
            if last is not None:
                last_path = project_dir / f"{last}.jsonl"
                if last_path.exists() and stat.st_mtime <= last_path.stat().st_mtime:
                    continue
            out.append(Candidate(
                project=project_name,
                session_id=session_id,
                jsonl_path=jsonl,
                size=stat.st_size,
            ))
    return out
