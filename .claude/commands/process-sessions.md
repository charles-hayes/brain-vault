---
description: Distill new Claude Code sessions into atomic, linked notes in brain/.
argument-hint: "[--dry-run]"
---

You are orchestrating the 2nd-brain `/process-sessions` pipeline.

## Constants

- **Vault root:** `brain/` (relative to project root)
- **Claude projects root:** `~/.claude/projects` (expanded from `$HOME`)
- **CLI entrypoint:** `PYTHONPATH=scripts scripts/.venv/bin/python -m brain.cli` from project root
- **Dry run:** if `$ARGUMENTS` contains `--dry-run`, run Phases 1–4 and PRINT what would happen; skip Phase 5 write and do NOT advance watermarks.

## Phase 1 — Discover

Run:
```
PYTHONPATH=scripts scripts/.venv/bin/python -m brain.cli discover --vault brain --claude-projects "$HOME/.claude/projects"
```
Parse the JSON output as `candidates`. If empty, print "Nothing to do — no new sessions." and exit.

## Phase 2 — Curate (your judgment)

For each candidate, run:
```
PYTHONPATH=scripts scripts/.venv/bin/python -m brain.cli peek --file <jsonl_path> --bytes 2048
```
Decide **keep** or **skip** for each, using these heuristics:

- **Skip** if message_count < 4, or size_bucket == "tiny", or the head+tail look like a single tool-running session with no substantive conversation.
- **Keep** otherwise.

Print a short table: `[session_id] [keep/skip] [reason]`.

Record `kept[]` and `skipped[]` with reasons. **Skipped sessions advance the watermark too** — they're intentionally not processed.

## Phase 3 — Distill

If `len(kept) <= 2`: distill serially in this main agent. For each kept session, read its JSONL (`Read` tool) and the vault index:
```
PYTHONPATH=scripts scripts/.venv/bin/python -m brain.cli vault-index --vault brain
```
Produce candidate notes directly.

If `len(kept) > 2`: dispatch one Task subagent per kept session, in parallel. Each subagent receives:
  - The JSONL path
  - The vault index JSON (not full notes)
  - An instruction to return structured JSON of the form:
    ```
    {
      "session_summary": "...",
      "session_title_slug": "session-YYYY-MM-DD-<slug>",
      "candidates": [
        {"title": "...", "type": "concept|insight|tool|decision|project|question",
         "body": "...", "tags": [], "proposed_edges": {"enables": [], "extends": [], "used-in": [], "contradicts": [], "source": ["[[session-YYYY-MM-DD-<slug>]]"], "related": []},
         "source_session": "session-YYYY-MM-DD-<slug>"}
      ]
    }
    ```

**CRITICAL for subagents:** every candidate knowledge note MUST include `[[<source_session_slug>]]` in its `proposed_edges["source"]` list. The merge layer does NOT auto-inject this — the subagent is responsible. Additionally, the subagent MUST produce a `session`-type candidate whose title matches `session_title_slug` so the session node itself exists in the vault.

Collect all candidates into a single flat list.

## Phase 4 — Semantic dedup (your judgment) + merge

Before calling `merge`, scan the candidate list yourself for **semantic near-duplicates** (same concept, different titles — e.g., "Atomic notes" vs "Notes should be atomic"). Pick one canonical title and rewrite the duplicates to match. Log each merge to the run-log section you'll print at the end.

Then feed the (normalized) candidates and vault index into `merge`:
```
# Write candidates to a temp file
echo '<candidates json>' > /tmp/candidates.json

# Generate fresh vault index
PYTHONPATH=scripts scripts/.venv/bin/python -m brain.cli vault-index --vault brain > /tmp/index.json

# Run merge
PYTHONPATH=scripts scripts/.venv/bin/python -m brain.cli merge --candidates-file /tmp/candidates.json --index-file /tmp/index.json > /tmp/merged.json
```

Parse `/tmp/merged.json` to see `final_notes`, `reverse_edge_updates`, `unresolved_links`.

If `--dry-run`: print the summary and STOP here. Do not proceed to Phase 5.

## Phase 5 — Write + advance

Extract the pieces (requires `jq` — install with Windows: `choco install jq` or equivalent):
```
jq '.final_notes' /tmp/merged.json > /tmp/final_notes.json
jq '.reverse_edge_updates' /tmp/merged.json > /tmp/updates.json
PYTHONPATH=scripts scripts/.venv/bin/python -m brain.cli write --final-notes-file /tmp/final_notes.json --updates-file /tmp/updates.json --vault brain
```

For each (kept OR skipped) candidate, advance the watermark:
```
PYTHONPATH=scripts scripts/.venv/bin/python -m brain.cli watermark-advance --vault brain --project <project> --session <session_id> --timestamp <iso>
```

Append to `brain/.state/run-log.md` (create if missing). Format:
```
## <ISO timestamp>
- Kept: N sessions → M new notes, K existing-note updates
- Skipped: X sessions (reasons: …)
- Unresolved links: <count>
```

Commit the vault:
```
cd brain && git add -A && git commit -m "process-sessions: N new, M updated" && cd ..
```

Print final summary: `"Processed N sessions → M new notes, K updated."`
