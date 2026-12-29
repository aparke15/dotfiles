#!/usr/bin/env bash
set -euo pipefail

include_dev=0
for arg in "$@"; do
  case "$arg" in
    --dev) include_dev=1 ;;
    -h|--help)
      echo "usage: $0 [--dev]"
      echo "  --dev  also install optional dev toolchains (rustup, github-cli)"
      exit 0
      ;;
    *)
      echo "unknown option: $arg" >&2
      echo "usage: $0 [--dev]" >&2
      exit 2
      ;;
  esac
done

# safe to re-run. the full system upgrade only happens on the first run (a fresh install has
# nothing to break); after that, updates go through sys-update and its checks.
MARKER="${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles/bootstrapped"
if [[ ! -f "$MARKER" ]]; then
  sudo pacman -Syu --noconfirm
else
  echo "already bootstrapped: skipping the system upgrade (use sys-update for that)."
  echo "installing any missing packages against the current package database..."
fi

pkgs=(
  # hypr stack (uwsm runs the session under systemd)
  uwsm
  hyprland hyprpaper hyprlock hypridle hyprsunset waybar wofi swaync hyprshot
  wl-clipboard cliphist xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk
  polkit-gnome pipewire pipewire-pulse wireplumber pavucontrol   # pipewire-pulse: waybar volume + pactl
  alsa-utils   # alsamixer, speaker-test: for debugging sound below PipeWire
  networkmanager nm-connection-editor
  bluez bluez-utils blueman upower
  brightnessctl playerctl kitty kanshi jq
  xorg-xwayland

  # used directly by the scripts in bin/ (bar popups, sys-update, power menu)
  python libnotify libpulse btop
  python-gobject libadwaita   # bar-menu settings: the Taskbar options window (gobject: wifi-menu and bluetooth-menu too)

  # theming/fonts
  noto-fonts noto-fonts-cjk noto-fonts-emoji ttf-jetbrains-mono-nerd inter-font
  qt6ct qt5ct kvantum nwg-look ttf-firacode-nerd

  # dev ergonomics
  zsh zsh-completions zsh-autosuggestions zsh-syntax-highlighting starship tmux
  fzf ripgrep fd bat git-delta difftastic zoxide eza mise uv direnv

  # firewall
  ufw

  # misc
  nautilus gvfs gvfs-afc gvfs-mtp file-roller gnome-calendar
  curl git stow openssh
  base-devel
  greetd greetd-tuigreet gnome-keyring
)

dev_pkgs=(
  rustup
  github-cli
)
if (( include_dev )); then
  pkgs+=("${dev_pkgs[@]}")
fi

sudo pacman -S --needed "${pkgs[@]}"

sudo systemctl enable --now NetworkManager

# the unit only runs if /sys/class/bluetooth exists. without an adapter systemd skips it, which
# isn't a failure, and it starts by itself once there is one
sudo systemctl enable --now bluetooth.service

# retire the standalone firewall unit enabled by older bootstrap runs
if systemctl is-enabled --quiet nftables.service || systemctl is-active --quiet nftables.service; then
  sudo systemctl disable --now nftables.service
fi

# use UFW's packaged defaults on fresh installs and keep saved rules and policies on re-runs
ufw_status="$(sudo env LC_ALL=C ufw status)"
if [[ "$ufw_status" == 'Status: inactive' ]]; then
  sudo ufw --force enable
fi
sudo systemctl enable --now ufw.service


# install paru if missing. a PKGBUILD runs arbitrary code, and paru isn't here yet to show it.
if ! command -v paru >/dev/null 2>&1; then
  tmp="$(mktemp -d)"
  git clone https://aur.archlinux.org/paru-bin.git "$tmp/paru-bin"
  echo "files in paru-bin:"
  git -C "$tmp/paru-bin" ls-files
  for f in "$tmp/paru-bin/PKGBUILD" "$tmp/paru-bin"/*.install; do
    [[ -f "$f" ]] || continue
    echo "==== ${f##*/}"
    cat -v "$f"   # -v: escape sequences can't hide lines
  done
  reply=
  read -rp "build and install paru-bin from this? [y/N] " reply || true
  if [[ "$reply" != [yY] && "$reply" != [yY][eE][sS] ]]; then
    rm -rf "$tmp"
    echo "stopped: paru was not installed" >&2
    exit 1
  fi
  (cd "$tmp/paru-bin" && makepkg -si)
  rm -rf "$tmp"
fi

aur_pkgs=(
  brave-bin
  zen-browser-bin
  visual-studio-code-bin
  eww               # widgets (power menu)
)

# only install AUR packages that are missing: --needed would also upgrade outdated ones,
# which is an update that skips sys-update's checks. no --noconfirm: it skips paru's PKGBUILD review
missing_aur=()
for p in "${aur_pkgs[@]}"; do pacman -Qq "$p" >/dev/null 2>&1 || missing_aur+=("$p"); done
if ((${#missing_aur[@]})); then
  paru -S "${missing_aur[@]}"
fi

# stow user config
"$(dirname "$0")/stow.sh"

# ssh: user ssh-agent (SSH_AUTH_SOCK is set in environment.d and hyprland.lua), plus a starter
# ~/.ssh/config from ssh/config.example if you have none. an existing config is never touched.
# (enabling ssh-agent.service also enables ssh-agent.socket via its Also= line)
systemctl --user enable --now ssh-agent.service || true
install -d -m 0700 "$HOME/.ssh" "$HOME/.ssh/config.d"
if [[ ! -e "$HOME/.ssh/config" ]]; then
  install -m 0600 "$(dirname "$0")/../ssh/config.example" "$HOME/.ssh/config"
fi

# install default runtimes from ~/.config/mise/config.toml (node, pnpm)
if command -v mise >/dev/null 2>&1; then
  mise install
fi

# swaync runs as its systemd user service: hyprland.lua starts it after importing the session
# environment, and D-Bus starts the same service on demand. keep it out of graphical-session:
# uwsm waits for WAYLAND_DISPLAY before that target, but a plain Hyprland login (the fallback)
# doesn't, and swaync would be skipped there.
systemctl --user disable swaync.service 2>/dev/null || true

# greetd config, battery care, zram swap, pacman cache cleanup, fwupd
"$(dirname "$0")/system-setup.sh"

systemctl --user restart xdg-desktop-portal xdg-desktop-portal-hyprland || true

mkdir -p "$(dirname "$MARKER")" && touch "$MARKER"

echo "done. relog for environment.d, select hyprland session."
echo "greetd: sudo systemctl enable --now greetd"
