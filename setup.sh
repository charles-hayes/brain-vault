#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

fail() { echo "ERROR: $1" >&2; exit 1; }

# --- Prereq checks ---
command -v python3 >/dev/null 2>&1 || \
  fail "python3 not found. Install from https://www.python.org/downloads/ or 'brew install python'."

PY_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
PY_MAJOR=$(echo "$PY_VERSION" | cut -d. -f1)
PY_MINOR=$(echo "$PY_VERSION" | cut -d. -f2)
if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 10 ]; }; then
  fail "Python 3.10+ required (found $PY_VERSION). Install from https://www.python.org/downloads/."
fi

command -v git >/dev/null 2>&1 || \
  fail "git not found. Install via 'xcode-select --install' or https://git-scm.com/."

command -v claude >/dev/null 2>&1 || \
  fail "claude (Claude Code CLI) not found. Install from https://docs.claude.com/claude-code."

echo "OK: prereqs (python $PY_VERSION, git, claude)"

# --- Python venv + deps ---
if [ ! -d scripts/.venv ]; then
  echo "==> Creating venv at scripts/.venv/"
  python3 -m venv scripts/.venv
fi

echo "==> Installing Python dependencies"
scripts/.venv/bin/pip install --quiet --upgrade pip
scripts/.venv/bin/pip install --quiet -r requirements.txt

# --- Vault git init ---
if [ ! -d brain/.git ]; then
  echo "==> Initializing brain/ as a git repo (vault history)"
  ( cd brain && git init --quiet && git add -A && git commit --quiet -m "initial empty vault" )
else
  echo "OK: brain/ already initialized"
fi

# --- Banner ---
cat <<'EOF'

------------------------------------------------------------
  brain-vault is set up.

  Next steps:
    1. From this directory, run: claude
    2. Have a real conversation with Claude in some other
       project (your code, a question, anything substantive).
    3. Come back to this directory and run /process-sessions
       inside your Claude Code session.

  Notes will appear in brain/notes/. Open brain/ in Obsidian
  (or any markdown viewer) to browse.
------------------------------------------------------------
EOF
