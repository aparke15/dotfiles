#!/usr/bin/env bash
# Opt-in developer CLI tier: terminal editor, git TUI, GitHub CLI, system monitor,
# HTTP/YAML helpers, linter, LOC counter, and benchmarking.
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
)

sudo pacman -S --needed "${pkgs[@]}"

# stow dotfiles (includes nvim, lazygit, btop)
"$(dirname "$0")/stow.sh"

echo
echo "dev CLI tier installed: ${pkgs[*]}"
echo "optional: for SQLite-backed, directory-aware command history (enhances Ctrl+R),"
echo "  sudo pacman -S --needed atuin"
echo "  # then add 'eval \"\$(atuin init zsh)\"' to ~/.zshrc (or a local override)"
