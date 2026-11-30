#!/usr/bin/env bash
# system-level setup: battery care (TLP), zram swap, package-cache cleanup, firmware updates.
# files in system/ are COPIED into /etc (not stowed): /home is a separate volume, and some of
# these are read at boot before /home is mounted, so a symlink into the repo would dangle.
# safe to re-run.
set -euo pipefail
cd "$(dirname "$0")/.."

sudo pacman -S --needed tlp zram-generator pacman-contrib fwupd

# copy config files
while IFS= read -r -d '' f; do
  sudo install -Dm644 "$f" "/${f#system/}"
  echo "installed /${f#system/}"
done < <(find system -type f -print0)

# TLP: power saving + charge thresholds. it manages radios itself, so mask systemd-rfkill
sudo systemctl mask systemd-rfkill.service systemd-rfkill.socket
sudo systemctl enable --now tlp.service
sudo tlp start >/dev/null   # apply the thresholds now

# zram swap + its sysctl tuning
sudo systemctl daemon-reload
sudo systemctl start systemd-zram-setup@zram0.service
sudo sysctl -q --system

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
