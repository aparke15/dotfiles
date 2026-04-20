#!/usr/bin/env bash
set -euo pipefail

# -------- config knobs --------
GTK_THEME_NAME="Gruvbox-Yellow-Dark-Compact-Medium"
ICON_THEME_NAME="Gruvbox-Plus-Dark"
CURSOR_THEME_NAME="phinger-cursors-gruvbox-material"
CURSOR_SIZE="24"

GTK_REPO_URL="https://github.com/Fausto-Korpsvart/Gruvbox-GTK-Theme.git"
ICONS_REPO_URL="https://github.com/SylEleuth/gruvbox-plus-icon-pack.git"

# set this to a direct download url for the cursor release asset you want.
# example shape:
# https://github.com/rehanzo/phinger-cursors-gruvbox-material/releases/download/<tag>/<file>.tar.gz
CURSOR_ASSET_URL="${CURSOR_ASSET_URL:-}"

# where to install
THEMES_DIR="$HOME/.local/share/themes"
ICONS_DIR="$HOME/.local/share/icons"
ENV_DIR="$HOME/.config/environment.d"
ENV_FILE="$ENV_DIR/10-session.conf"

# -------- helpers --------
ensure_line() {
  local key="$1"
  local value="$2"
  mkdir -p "$ENV_DIR"
  touch "$ENV_FILE"
  if grep -qE "^${key}=" "$ENV_FILE"; then
    # replace existing
    sed -i "s|^${key}=.*|${key}=${value}|" "$ENV_FILE"
  else
    printf "%s=%s\n" "$key" "$value" >>"$ENV_FILE"
  fi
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

# -------- gtk theme --------
mkdir -p "$THEMES_DIR" "$ICONS_DIR"

if ! have_theme_dir; then
  tmp="$(mktemp -d)"
  git clone --depth 1 "$GTK_REPO_URL" "$tmp/Gruvbox-GTK-Theme"
  (
    cd "$tmp/Gruvbox-GTK-Theme"
    chmod +x install.sh
    ./install.sh \
      --dest "$THEMES_DIR" \
      --name Gruvbox \
      --theme yellow \
      --color dark \
      --size compact \
      --tweaks medium \
      --libadwaita
  )
  rm -rf "$tmp"
fi

# -------- icons --------
if ! have_icon_dir; then
  tmp="$(mktemp -d)"
  git clone --depth 1 "$ICONS_REPO_URL" "$tmp/gruvbox-plus-icon-pack"
  cp -r "$tmp/gruvbox-plus-icon-pack"/Gruvbox-Plus* "$ICONS_DIR"/
  rm -rf "$tmp"
fi

# -------- cursors --------
if ! have_cursor_dir; then
  if [[ -z "$CURSOR_ASSET_URL" ]]; then
    echo "error: CURSOR_ASSET_URL is not set." >&2
    echo "set it like:" >&2
    echo "  CURSOR_ASSET_URL=https://github.com/rehanzo/phinger-cursors-gruvbox-material/releases/download/<tag>/<asset>.tar.gz \\" >&2
    echo "  ./scripts/theme-setup.sh" >&2
    exit 2
  fi

  tmp="$(mktemp -d)"
  file="$tmp/cursors.tar"
  curl -fsSL "$CURSOR_ASSET_URL" -o "$file"

  # try common formats; ignore failures and try next
  tar -xf "$file" -C "$ICONS_DIR" 2>/dev/null || true
  tar -xzf "$file" -C "$ICONS_DIR" 2>/dev/null || true
  tar -xJf "$file" -C "$ICONS_DIR" 2>/dev/null || true

  rm -rf "$tmp"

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

# env fallbacks (for xwayland + non-gsettings paths)
ensure_line "GTK_THEME" "$GTK_THEME_NAME"
ensure_line "GTK_ICON_THEME" "$ICON_THEME_NAME"
ensure_line "XCURSOR_THEME" "$CURSOR_THEME_NAME"
ensure_line "XCURSOR_SIZE" "$CURSOR_SIZE"

echo "theme setup complete:"
echo "  gtk:    $GTK_THEME_NAME"
echo "  icons:  $ICON_THEME_NAME"
echo "  cursor: $CURSOR_THEME_NAME ($CURSOR_SIZE)"
echo "relog recommended."