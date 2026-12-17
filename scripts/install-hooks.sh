#!/usr/bin/env bash
# optional git hooks: ./scripts/install-hooks.sh [name...]   (no name: all of them)
#   pre-commit                  scripts/pre-commit: gitleaks + check.sh
#   post-merge, post-rewrite    scripts/reload-hyprland: reload Hyprland after a pull that changed its
#                               config (post-rewrite covers git pull --rebase)
# never replaces an existing hook. safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."

names=("$@")
(($#)) || names=(pre-commit post-merge post-rewrite)
for name in "${names[@]}"; do
  case "$name" in
    pre-commit | post-merge | post-rewrite) ;;
    *) echo "usage: install-hooks.sh [pre-commit] [post-merge] [post-rewrite]" >&2; exit 2 ;;
  esac
done

if hooks_path="$(git config --get core.hooksPath)"; then
  echo "install-hooks: core.hooksPath is set ($hooks_path), so git ignores this repo's hooks folder." >&2
  echo "  call scripts/pre-commit and scripts/reload-hyprland from your own hooks instead." >&2
  exit 1
fi

# every worktree shares one hooks folder, so this works from any of them
hooks="$(git rev-parse --path-format=absolute --git-path hooks)"
mkdir -p "$hooks"

failed=0
for name in "${names[@]}"; do
  hook="$hooks/$name"
  script=scripts/reload-hyprland
  [[ "$name" == pre-commit ]] && script=scripts/pre-commit

  # a small file rather than a link: a link would break when the worktree it points into is removed,
  # and would run that worktree's scripts for the others
  content="#!/bin/sh
# installed by scripts/install-hooks.sh. delete this file to remove the hook.
[ -x $script ] || exit 0   # a branch from before the hook existed
exec $script"

  if [[ -e "$hook" || -L "$hook" ]]; then
    if [[ -f "$hook" && "$(<"$hook")" == "$content" ]]; then
      echo "already installed: $hook"
    else
      echo "install-hooks: $hook already exists, leaving it alone." >&2
      echo "  to use both, add this line to it: ./$script || exit 1" >&2
      failed=1
    fi
    continue
  fi

  printf '%s\n' "$content" >"$hook"
  chmod +x "$hook"
  echo "installed $hook"
  if [[ "$name" == pre-commit ]] && ! command -v gitleaks >/dev/null; then
    echo "gitleaks isn't installed: the hook will skip the secret scan until it is"
  fi
done
exit "$failed"
