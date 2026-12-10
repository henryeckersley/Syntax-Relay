#!/usr/bin/env bash
# Publish a NEW public repository. Refuses to modify an existing remote.
set -euo pipefail
cd "$(dirname "$0")/.."
repo="${1:-henryeckersley/syntax-relay}"
if [[ ! "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then echo 'Expected owner/repository.' >&2; exit 1; fi
command -v gh >/dev/null || { echo 'Install GitHub CLI: https://cli.github.com/' >&2; exit 1; }
gh auth status >/dev/null
if gh repo view "$repo" >/dev/null 2>&1; then echo 'Repository already exists. Refusing to overwrite.' >&2; exit 1; fi
if [[ ! -d .git ]]; then git init -b main; fi
if git remote get-url origin >/dev/null 2>&1; then echo 'Origin already configured. Refusing to change it.' >&2; exit 1; fi
git add -- .
if ! git diff --cached --quiet; then git commit -m 'Initial source release'; fi
gh repo create "$repo" --public --description 'Local voice dictation and explicit spoken programming syntax.' --source=. --remote=origin --push
