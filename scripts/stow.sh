#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

packages=(
  fonts
  environment
  hypr
  kanshi
  kitty
  swaync
  waybar
  wofi
  zsh
  git
  bin
  apps
)

stow "${packages[@]}"
echo "stowed: ${packages[*]}"