#!/usr/bin/env bash
# system-level setup: login screen (greetd), battery care (TLP), zram swap, earlyoom,
# mirror refresh, /boot backups before kernel updates, package-cache cleanup, compiler tools,
# and firmware updates.
# files in system/ are COPIED into / (not stowed): /home is a separate volume, and some of
# these are read at boot before /home is mounted, so a symlink into the repo would dangle.
# copies are also root-owned, so nothing running as your user can change them.
# safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."

sudo pacman -S --needed tlp zram-generator pacman-contrib fwupd earlyoom reflector ccache mold rsync uwsm

# copy config files. the first time one would replace a different file (e.g. a package's stock
# config), that file is kept as *.orig. a symlink (from the old stow setup) is just replaced.
while IFS= read -r -d '' f; do
  dest="/${f#system/}"
  if [[ -f "$dest" && ! -L "$dest" && ! -e "$dest.orig" ]] && ! sudo cmp -s "$f" "$dest"; then
    sudo cp -a "$dest" "$dest.orig"
    echo "backed up $dest to $dest.orig"
  fi
  # never point the login screen at a command that isn't there
  if [[ "$dest" == /etc/greetd/config.toml && ! -x /usr/local/bin/hyprland-login ]]; then
    echo "kept $dest: /usr/local/bin/hyprland-login isn't installed" >&2
    continue
  fi
  mode=644; [[ -x "$f" ]] && mode=755
  sudo install -Dm"$mode" "$f" "$dest"
  echo "installed $dest"
done < <(find system/usr system/etc -type f -print0)   # commands before the configs that use them

# TLP: power saving + charge thresholds. it manages radios itself, so mask systemd-rfkill
sudo systemctl mask systemd-rfkill.service systemd-rfkill.socket
sudo systemctl enable --now tlp.service
sudo tlp start >/dev/null   # apply the thresholds now

# zram swap + its sysctl tuning
sudo systemctl daemon-reload
sudo systemctl start systemd-zram-setup@zram0.service
sudo sysctl -q --system

# respond to memory pressure and refresh the pacman mirror list weekly
sudo systemctl enable --now earlyoom.service reflector.timer

# weekly pacman cache cleanup (keeps the last 3 versions of each package)
sudo systemctl enable --now paccache.timer
sudo paccache -rq

echo
echo "battery thresholds:"
for b in /sys/class/power_supply/BAT*; do
  echo "  $(basename "$b"): $(cat "$b/charge_control_start_threshold")-$(cat "$b/charge_control_end_threshold")%"
done
echo "swap:"
swapon --show
echo
echo "firmware: run 'fwupdmgr refresh && fwupdmgr get-updates' to see what's available."
echo "apply with 'fwupdmgr update' when you're plugged in and ready to reboot."
