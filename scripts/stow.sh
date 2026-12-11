#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

packages=(
  fonts
  environment
  hypr
  kanshi
  kitty
  mise
  swaync
  waybar
  wofi
  zsh
  eww
  git
  bin
  apps
)

# plain stow leaves existing links alone. (not stow -R: that unlinks and relinks everything,
# and Hyprland's auto-reload can catch ~/.config/hypr missing and fall back to a default config.)
# if stow reports a conflict, a real file is in the way of a link: move it aside and re-run.
stow "${packages[@]}"

# remove links left behind by files that were deleted from the repo
repo="$(pwd)"
find "$HOME" -maxdepth 1 -xtype l -lname "*${repo#$HOME/}/*" -print -delete
find "$HOME/.config" "$HOME/.local/bin" "$HOME/.local/share/applications" -maxdepth 2 \
  -xtype l -lname "*${repo#$HOME/}/*" -print -delete 2>/dev/null || true
echo "stowed: ${packages[*]}"