#!/usr/bin/env bash
# optional: install a pre-commit hook that runs scripts/pre-commit (gitleaks + check.sh).
# never replaces an existing hook. safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."

if hooks_path="$(git config --get core.hooksPath)"; then
  echo "install-hooks: core.hooksPath is set ($hooks_path), so git ignores this repo's hooks folder." >&2
  echo "  call scripts/pre-commit from your own pre-commit hook instead." >&2
  exit 1
fi

# every worktree shares one hooks folder, so this works from any of them
hook="$(git rev-parse --path-format=absolute --git-path hooks)/pre-commit"

# a small file rather than a link: a link would break when the worktree it points into is removed,
# and would run that worktree's checks for commits made in the others
content='#!/bin/sh
# installed by scripts/install-hooks.sh. delete this file to remove the hook.
[ -x scripts/pre-commit ] || exit 0   # a branch from before the hook existed
exec scripts/pre-commit'

if [[ -e "$hook" || -L "$hook" ]]; then
  if [[ -f "$hook" && "$(<"$hook")" == "$content" ]]; then
    echo "already installed: $hook"
    exit 0
  fi
  echo "install-hooks: $hook already exists, leaving it alone." >&2
  echo "  to use both, add this line to it: ./scripts/pre-commit || exit 1" >&2
  exit 1
fi

mkdir -p "$(dirname "$hook")"
printf '%s\n' "$content" >"$hook"
chmod +x "$hook"
echo "installed $hook"
command -v gitleaks >/dev/null || echo "gitleaks isn't installed: the hook will skip the secret scan until it is"
