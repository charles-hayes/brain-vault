"""Command-line interface the /process-sessions slash command shells out to.

Every subcommand prints JSON to stdout or advances state. All heavy logic lives in
the other brain.* modules — this file is thin glue.

Usage examples:
  python -m brain.cli discover --vault brain --claude-projects ~/.claude/projects
  python -m brain.cli vault-index --vault brain
  python -m brain.cli peek --file <path> --bytes 2048
  python -m brain.cli watermark-advance --vault brain --project <name> --session <id> --timestamp <iso>
  python -m brain.cli merge --candidates-file <json> --index-file <json>
  python -m brain.cli write --final-notes-file <json> --updates-file <json> --vault brain
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from brain import curate, discover, doctor, merge, schema, vault_index, watermark, write


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="brain.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("discover")
    p.add_argument("--vault", required=True)
    p.add_argument("--claude-projects", required=True)

    p = sub.add_parser("vault-index")
    p.add_argument("--vault", required=True)

    p = sub.add_parser("peek")
    p.add_argument("--file", required=True)
    p.add_argument("--bytes", type=int, default=2048)

    p = sub.add_parser("watermark-advance")
    p.add_argument("--vault", required=True)
    p.add_argument("--project", required=True)
    p.add_argument("--session", required=True)
    p.add_argument("--timestamp", required=True)

    p = sub.add_parser("merge")
    p.add_argument("--candidates-file", required=True)
    p.add_argument("--index-file", required=True)

    p = sub.add_parser("write")
    p.add_argument("--final-notes-file", required=True)
    p.add_argument("--updates-file", required=True)
    p.add_argument("--vault", required=True)

    p = sub.add_parser("doctor")
    p.add_argument("--vault", required=True)

    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0) or 2

    if args.cmd == "discover":
        return _cmd_discover(Path(args.vault), Path(args.claude_projects))
    if args.cmd == "vault-index":
        return _cmd_vault_index(Path(args.vault))
    if args.cmd == "peek":
        return _cmd_peek(Path(args.file), args.bytes)
    if args.cmd == "watermark-advance":
        return _cmd_watermark_advance(Path(args.vault), args.project, args.session, args.timestamp)
    if args.cmd == "merge":
        return _cmd_merge(Path(args.candidates_file), Path(args.index_file))
    if args.cmd == "write":
        return _cmd_write(Path(args.final_notes_file), Path(args.updates_file), Path(args.vault))
    if args.cmd == "doctor":
        return _cmd_doctor(Path(args.vault))

    print(f"unknown command: {args.cmd}", file=sys.stderr)
    return 2


def _cmd_discover(vault: Path, claude_projects: Path) -> int:
    wm = watermark.load(vault)
    patterns = discover.load_brainignore(vault)
    candidates = discover.discover_sessions(
        claude_projects_root=claude_projects,
        watermarks=wm,
        brainignore_patterns=patterns,
    )
    payload = [{
        "project": c.project,
        "session_id": c.session_id,
        "jsonl_path": str(c.jsonl_path),
        "size": c.size,
    } for c in candidates]
    print(json.dumps(payload, indent=2))
    return 0


def _cmd_vault_index(vault: Path) -> int:
    entries = vault_index.generate_index(vault)
    print(vault_index.to_json(entries))
    return 0


def _cmd_peek(path: Path, byte_window: int) -> int:
    head, tail = curate.peek_transcript(path, byte_window=byte_window)
    msgs = curate.count_messages(path)
    bucket = curate.session_size_bucket(path.stat().st_size if path.exists() else 0)
    print(json.dumps({"head": head, "tail": tail, "message_count": msgs, "size_bucket": bucket}, indent=2))
    return 0


def _cmd_watermark_advance(vault: Path, project: str, session: str, timestamp: str) -> int:
    wm = watermark.load(vault)
    watermark.update_session(wm, project_dir=project, session_id=session, timestamp=timestamp)
    wm.run_count += 1
    watermark.save(vault, wm)
    return 0


def _cmd_merge(candidates_file: Path, index_file: Path) -> int:
    raw_candidates = json.loads(candidates_file.read_text(encoding="utf-8"))
    candidates = [merge.Candidate(**c) for c in raw_candidates]
    raw_index = json.loads(index_file.read_text(encoding="utf-8"))
    index = [vault_index.IndexEntry(**e) for e in raw_index]
    result = merge.merge_candidates(candidates, existing_index=index)
    payload = {
        "final_notes": [
            {
                "title": n.title,
                "type": n.type,
                "created": n.created,
                "updated": n.updated,
                "tags": n.tags,
                "edges": n.edges,
                "body": n.body,
            } for n in result.final_notes
        ],
        "reverse_edge_updates": [
            {"target_slug": u.target_slug, "edge_key": u.edge_key, "links_to_add": u.links_to_add}
            for u in result.reverse_edge_updates
        ],
        "unresolved_links": result.unresolved_links,
    }
    print(json.dumps(payload, indent=2))
    return 0


def _cmd_write(final_notes_file: Path, updates_file: Path, vault: Path) -> int:
    notes_raw = json.loads(final_notes_file.read_text(encoding="utf-8"))
    updates_raw = json.loads(updates_file.read_text(encoding="utf-8"))
    notes = [schema.Note(
        title=n["title"], type=n["type"], created=n["created"], updated=n["updated"],
        tags=list(n.get("tags", [])), edges=n["edges"], body=n["body"],
    ) for n in notes_raw]
    updates = [merge.ReverseEdgeUpdate(
        target_slug=u["target_slug"], edge_key=u["edge_key"], links_to_add=u["links_to_add"],
    ) for u in updates_raw]

    for n in notes:
        write.write_note(vault, n)
    write.apply_reverse_edge_updates(vault, updates)
    write.update_mocs(vault, new_notes=notes)
    print(json.dumps({"written": len(notes), "updates_applied": len(updates)}, indent=2))
    return 0


def _cmd_doctor(vault: Path) -> int:
    report = doctor.check_all(vault)
    payload = {
        "broken_links": [{"source_path": b.source_path, "edge_key": b.edge_key, "link": b.link} for b in report.broken_links],
        "orphan_notes": list(report.orphan_notes),
        "unreciprocated": [
            {"from_slug": u.from_slug, "to_slug": u.to_slug, "forward": u.forward, "expected_reverse": u.expected_reverse}
            for u in report.unreciprocated
        ],
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
