# brain-vault

A pipeline that turns your past Claude Code sessions into a typed, densely-linked Markdown knowledge graph (an Obsidian-compatible vault). Run it on a cadence; the vault grows.

## How it works

Two slash commands drive a small Python pipeline:

- **Discover** -- finds Claude Code session JSONLs in `~/.claude/projects/` newer than the last run.
- **Curate** -- you (with Claude's help) pick which sessions are worth distilling.
- **Distill** -- each kept session becomes a set of atomic notes with typed edges (enables, extends, used-in, contradicts, source, related), produced by Claude in parallel subagents.
- **Merge** -- new notes are deduplicated against the existing vault and written into `brain/notes/`, `brain/sessions/`, and `brain/projects/`.

A second command, `/brain-doctor`, audits the vault for broken links, orphans, and unreciprocated edges.

## Prerequisites

You need three things installed:

1. **Claude Code CLI** -- https://docs.claude.com/claude-code
2. **Python 3.10 or newer** -- https://www.python.org/downloads/ (or `brew install python` on macOS)
3. **Git** -- usually pre-installed on macOS; otherwise `xcode-select --install`

Optional: **Obsidian** (https://obsidian.md) for browsing the vault. The vault is just markdown files, so any editor works -- but Obsidian is what the linking conventions are built for.

## Install

```bash
git clone https://github.com/charles-hayes/brain-vault.git
cd brain-vault
./setup.sh
```

`setup.sh` checks your prereqs, creates a Python venv at `scripts/.venv/`, installs dependencies, and initializes `brain/` as its own git repo so your vault has independent history. It is idempotent -- safe to re-run.

If `./setup.sh` fails with `permission denied`, run `chmod +x setup.sh` first, or invoke it as `bash setup.sh`.

## First run

1. From the `brain-vault/` directory, start Claude Code: `claude`.
2. Open Claude Code in some other project and have a real, substantive conversation -- write code, ask a hard question, debug something. The pipeline distills *past* sessions, so you need at least one to distill.
3. Come back to `brain-vault/`, start Claude Code there, and run `/process-sessions`.

The pipeline will find your sessions, ask you to confirm which to keep, and write notes into `brain/notes/`. Open `brain/` in Obsidian (or your markdown editor of choice) to browse.

## Ongoing use

- Run `/process-sessions` weekly, or whenever you've had a few notable sessions you want captured.
- Run `/brain-doctor` occasionally to check for broken `[[wikilinks]]` and unreciprocated edges. It reports issues; it does not auto-fix.

## What lives where

```
brain-vault/
├── README.md            # this file
├── setup.sh             # idempotent bootstrap
├── requirements.txt     # Python deps (pathspec, python-frontmatter)
├── .claude/commands/    # /process-sessions and /brain-doctor -- only fire from this directory
├── scripts/brain/       # the Python pipeline (discover, curate, merge, write, doctor, ...)
└── brain/               # your vault (its own git repo after setup.sh runs)
    ├── .brainignore     # gitignore-style patterns for project dirs to skip
    ├── moc/             # Maps of Content (manual)
    ├── notes/           # atomic notes (auto-written)
    ├── projects/        # project hub notes (auto-written)
    └── sessions/        # session summary notes (auto-written)
```

## Troubleshooting

**`/process-sessions` finishes immediately with "Nothing to do -- no new sessions."**
You haven't had a Claude Code session yet, or every session has already been processed past the watermark. Have a real conversation in another Claude Code project, then re-run.

**`./setup.sh` fails on `pip install`.**
Most often a Python version issue. Run `python3 --version` -- if it's older than 3.10, install a newer one (python.org or `brew install python@3.12`) and re-run `./setup.sh`.

**`/process-sessions` fails partway through.**
Recovery is automatic: watermarks in `brain/.state/watermark.json` only advance after a successful write, so re-running picks up where it left off. If the file looks corrupted, deleting it causes the pipeline to re-process everything (idempotent -- duplicates are merged, not duplicated).
