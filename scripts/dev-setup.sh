#!/usr/bin/env bash
# Opt-in developer CLI tier: terminal editor, git TUI, GitHub CLI, system monitor,
# HTTP/YAML helpers, linter, LOC counter, and benchmarking, plus tools for coding agents.
# Safe to re-run: installs only missing packages without triggering an unguarded -Syu
# (system updates always go through sys-update).
set -euo pipefail

pkgs=(
  neovim      # TTY/SSH/diff $EDITOR (`nvim -d` for pacdiff)
  lazygit     # terminal UI for git staging, rebasing, reflog
  github-cli  # `gh`: PRs, issues, CI logs
  btop        # Gruvbox resource monitor (also launched by sysmon-menu top)
  xh          # fast, colorized HTTP/REST client
  go-yq       # `yq`: YAML/TOML/XML counterpart to jq
  shellcheck  # static analysis for scripts/ and bin/.local/bin/ (used by scripts/check.sh)
  tokei       # codebase language/LOC stats
  hyperfine   # CLI and shell startup benchmarking
  atuin       # searchable shell history with folder and exit code (local only, see atuin/)

  # for coding agents
  bubblewrap  # Claude Code's sandbox: isolates the filesystem
  socat       # Claude Code's sandbox: carries network traffic to its proxy
  just        # task runner: `just` lists a project's commands (this repo has a justfile)
  ast-grep    # syntax-aware search and rewrite
  gitleaks    # scan for secrets before committing (this repo is public)
  git-absorb  # `git absorb`: turn staged fixes into fixup! commits for the right earlier commits
  actionlint  # lint GitHub Actions workflows
  shfmt       # shell formatter
)

sudo pacman -S --needed "${pkgs[@]}"

# stow dotfiles (includes nvim, lazygit, btop, atuin)
"$(dirname "$0")/stow.sh"

echo
echo "dev CLI tier installed: ${pkgs[*]}"
echo "optional, once: copy your existing shell history into atuin with 'atuin import zsh'"
