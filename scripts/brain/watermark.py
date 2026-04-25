"""Watermark I/O for brain/.state/last-processed.json.

Tracks per-project Claude Code session IDs we have already processed.
Atomic writes ensure a crashed run never corrupts the state file.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

CURRENT_VERSION = 1


class VersionMismatch(ValueError):
    """Raised when the on-disk watermark file has an unrecognized version."""


@dataclass
class Watermarks:
    version: int = CURRENT_VERSION
    projects: dict[str, dict[str, str]] = field(default_factory=dict)
    run_count: int = 0

    def to_dict(self) -> dict:
        return {"version": self.version, "projects": self.projects, "run_count": self.run_count}


def _state_path(vault_root: Path) -> Path:
    return vault_root / ".state" / "last-processed.json"


def load(vault_root: Path) -> Watermarks:
    """Load watermarks. Missing file → empty Watermarks. Bad version → raise."""
    path = _state_path(vault_root)
    if not path.exists():
        return Watermarks()
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != CURRENT_VERSION:
        raise VersionMismatch(f"expected version {CURRENT_VERSION}, got {data.get('version')!r}")
    return Watermarks(
        version=data["version"],
        projects=data.get("projects", {}),
        run_count=data.get("run_count", 0),
    )


def save(vault_root: Path, wm: Watermarks) -> None:
    """Atomically persist watermarks. Creates .state/ if missing."""
    path = _state_path(vault_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(wm.to_dict(), indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def update_session(wm: Watermarks, *, project_dir: str, session_id: str, timestamp: str) -> None:
    """Set the latest processed session for a project (in-memory)."""
    wm.projects[project_dir] = {
        "last_processed_session_id": session_id,
        "last_processed_at": timestamp,
    }


def get_last_session(wm: Watermarks, project_dir: str) -> str | None:
    entry = wm.projects.get(project_dir)
    return entry["last_processed_session_id"] if entry else None
