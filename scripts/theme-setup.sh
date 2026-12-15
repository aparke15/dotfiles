#!/usr/bin/env bash
set -euo pipefail

# -------- config knobs --------
GTK_THEME_NAME="Gruvbox-Yellow-Dark-Compact-Medium"
ICON_THEME_NAME="Gruvbox-Plus-Dark"
CURSOR_THEME_NAME="phinger-cursors-gruvbox-material"
CURSOR_SIZE="24"

# -------- pins --------
# upstream code runs or is copied only at these versions. to update one:
#   gtk/icons: read `git log -p <old>..<new>` in a clone (for gtk, themes/install.sh and gtkrc.sh
#              above all), then set the new full commit sha.
#   cursors:   set the new release asset url and the `sha256sum` of a download you looked at.
#              the checksum only catches the file changing later. it doesn't vouch for the file.
# then remove the installed theme's directory and re-run this script.
GTK_REPO_URL="https://github.com/Fausto-Korpsvart/Gruvbox-GTK-Theme.git"
GTK_COMMIT="578cd220b5ff6e86b078a6111d26bb20ec8c733f"     # 2025-10-23
ICONS_REPO_URL="https://github.com/SylEleuth/gruvbox-plus-icon-pack.git"
ICONS_COMMIT="6d095f5b6d0c7ca392adf9a8bf1522759dc6cc1e"   # 2026-02-06
CURSOR_ASSET_URL="https://github.com/rehanzo/phinger-cursors-gruvbox-material/releases/download/3328966123/phinger-cursors-variants.tar.bz2"
CURSOR_SHA256="a80106637074b69844c1819f864279e79c8b800bb59df9428ea08e7d9f2f8c81"

# where to install
THEMES_DIR="$HOME/.local/share/themes"
ICONS_DIR="$HOME/.local/share/icons"
# the session env vars for these live in the repo (stowed), not written by this script:
# editing the stowed file with sed -i would replace its symlink and make stow.sh abort.
REPO="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$REPO/environment/.config/environment.d/10-session.conf"
HYPR_FILE="$REPO/hypr/.config/hypr/hyprland.lua"

# -------- helpers --------
# warn (don't edit) if the repo's env settings don't match the theme installed here
check_env() {
  local key="$1" value="$2"
  grep -qx "${key}=${value}" "$ENV_FILE" \
    || echo "warning: set ${key}=${value} in ${ENV_FILE#"$REPO/"}" >&2
  grep -qF "hl.env(\"${key}\", \"${value}\")" "$HYPR_FILE" \
    || echo "warning: set hl.env(\"${key}\", \"${value}\") in ${HYPR_FILE#"$REPO/"}" >&2
}

have_theme_dir() {
  [[ -d "$THEMES_DIR/$GTK_THEME_NAME" ]] && [[ -f "$THEMES_DIR/$GTK_THEME_NAME/index.theme" ]]
}

have_icon_dir() {
  [[ -d "$ICONS_DIR/$ICON_THEME_NAME" ]] && [[ -f "$ICONS_DIR/$ICON_THEME_NAME/index.theme" ]]
}

have_cursor_dir() {
  [[ -d "$ICONS_DIR/$CURSOR_THEME_NAME" ]] && [[ -f "$ICONS_DIR/$CURSOR_THEME_NAME/index.theme" ]]
}

# check out one commit, named by its full sha (a branch or tag name is refused)
fetch_commit() {
  local url="$1" commit="$2" dir="$3"
  git init -q "$dir"
  git -C "$dir" fetch -q --depth 1 "$url" "$commit"
  if [[ "$(git -C "$dir" rev-parse FETCH_HEAD)" != "$commit" ]]; then
    echo "error: $url: '$commit' is not a full commit sha" >&2
    exit 1
  fi
  git -C "$dir" checkout -q --detach "$commit"
}

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# -------- gtk theme --------
mkdir -p "$THEMES_DIR" "$ICONS_DIR"

if ! have_theme_dir; then
  # the theme's installer would otherwise run `sudo pacman -S --noconfirm sassc` itself
  command -v sassc >/dev/null 2>&1 || sudo pacman -S --needed sassc
  fetch_commit "$GTK_REPO_URL" "$GTK_COMMIT" "$tmp/Gruvbox-GTK-Theme"
  (
    cd "$tmp/Gruvbox-GTK-Theme/themes"
    ./install.sh \
      --dest "$THEMES_DIR" \
      --name Gruvbox \
      --theme yellow \
      --color dark \
      --size compact \
      --tweaks medium \
      --libadwaita
  )
fi

# -------- icons --------
if ! have_icon_dir; then
  fetch_commit "$ICONS_REPO_URL" "$ICONS_COMMIT" "$tmp/gruvbox-plus-icon-pack"
  cp -R "$tmp/gruvbox-plus-icon-pack"/Gruvbox-Plus* "$ICONS_DIR"/
fi

# -------- cursors --------
if ! have_cursor_dir; then
  file="$tmp/cursors.tar"
  curl -fsSL "$CURSOR_ASSET_URL" -o "$file"
  if ! echo "$CURSOR_SHA256  $file" | sha256sum --check --quiet -; then
    echo "error: $CURSOR_ASSET_URL doesn't match CURSOR_SHA256. nothing was extracted." >&2
    exit 1
  fi

  # GNU tar auto-detects gzip/xz/etc.; extract once
  tar -xf "$file" -C "$ICONS_DIR"

  if ! have_cursor_dir; then
    echo "error: cursor theme did not install correctly. expected:" >&2
    echo "  $ICONS_DIR/$CURSOR_THEME_NAME/index.theme" >&2
    exit 1
  fi
fi

# -------- apply settings --------
gsettings set org.gnome.desktop.interface color-scheme "prefer-dark" || true
gsettings set org.gnome.desktop.interface gtk-theme "$GTK_THEME_NAME" || true
gsettings set org.gnome.desktop.interface icon-theme "$ICON_THEME_NAME" || true
gsettings set org.gnome.desktop.interface cursor-theme "$CURSOR_THEME_NAME" || true
gsettings set org.gnome.desktop.interface cursor-size "$CURSOR_SIZE" || true

# env fallbacks (for xwayland + non-gsettings paths) are committed in the repo; just check them
check_env "GTK_THEME" "$GTK_THEME_NAME"
check_env "GTK_ICON_THEME" "$ICON_THEME_NAME"
check_env "XCURSOR_THEME" "$CURSOR_THEME_NAME"
check_env "XCURSOR_SIZE" "$CURSOR_SIZE"

echo "theme setup complete:"
echo "  gtk:    $GTK_THEME_NAME"
echo "  icons:  $ICON_THEME_NAME"
echo "  cursor: $CURSOR_THEME_NAME ($CURSOR_SIZE)"
echo "relog recommended."