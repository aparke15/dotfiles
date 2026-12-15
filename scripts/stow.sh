#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

packages=(
  atuin
  ccache
  fonts
  environment
  hypr
  kanshi
  kitty
  mise
  pacman
  podman
  swaync
  tmux
  waybar
  wofi
  zsh
  eww
  git
  nvim
  lazygit
  btop
  bin
  apps
)

# a real folder, not a link into the repo: `systemctl --user enable` writes its links there
mkdir -p "$HOME/.config/systemd/user"

# plain stow leaves existing links alone. (not stow -R: that unlinks and relinks everything,
# and Hyprland's auto-reload can catch ~/.config/hypr missing and fall back to a default config.)
# if stow reports a conflict, a real file is in the way of a link: move it aside and re-run.
stow -t "$HOME" "${packages[@]}"

# remove links left behind by files that were deleted from the repo
repo="$(pwd -P)"
search_dirs=()
for d in "$HOME/.config" "$HOME/.local/bin" "$HOME/.local/share/applications" "$HOME/.oh-my-zsh/custom"; do
  [[ -d "$d" ]] && search_dirs+=("$d")
done

while IFS= read -r -d '' link; do
  if [[ "$(realpath -m "$link")" == "$repo"/* ]]; then
    printf '%s\n' "$link"
    rm -f "$link"
  fi
done < <(
  find "$HOME" -maxdepth 1 -type l -xtype l -print0
  if ((${#search_dirs[@]})); then
    find "${search_dirs[@]}" -maxdepth 3 -type l -xtype l -print0
  fi
)
echo "stowed: ${packages[*]}"
