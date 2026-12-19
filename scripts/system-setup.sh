#!/usr/bin/env bash
# system-level setup: login screen (greetd), battery care and power profiles (TLP), zram swap,
# earlyoom,
# mirror refresh, /boot backups before kernel updates, package-cache cleanup, compiler tools,
# and firmware updates.
# files in system/ are COPIED into / (not stowed): /home is a separate volume, and some of
# these are read at boot before /home is mounted, so a symlink into the repo would dangle.
# copies are also root-owned, so nothing running as your user can change them.
# only files tracked by git are copied, after showing what would change and asking once.
# safe to re-run.
set -euo pipefail

usage() {
  echo "usage: $0 [--dry-run] [--force]"
  echo "  --dry-run  only show how system/ differs from /: no sudo, no changes"
  echo "  --force    install uncommitted changes to tracked files (untracked files are never installed)"
}

dry_run=0 force=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) dry_run=1 ;;
    --force) force=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

cd "$(dirname "$0")/.."
dest_root="${SYSTEM_SETUP_ROOT:-}"   # only set by the tests
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

as_root() { if ((dry_run)); then "$@"; else sudo "$@"; fi; }

dirty="$(git status --porcelain --untracked-files=all -- system)"
if [[ -n "$dirty" ]]; then
  printf 'system/ has uncommitted changes (untracked files, marked ??, are never installed):\n%s\n' "$dirty" >&2
  if ((!force && !dry_run)); then
    echo "refusing to install: commit or remove them, or use --force" >&2
    exit 1
  fi
fi

# work from a copy, so an edit made while the prompt is open can't get installed
files=() modes=()
# commands in usr/ come before the configs that use them
{ git ls-files -z -- system/usr; git ls-files -z -- system ':!system/usr'; } > "$tmp/list"
while IFS= read -r -d '' f; do
  if [[ ! -f "$f" || -L "$f" ]]; then
    echo "skipping $f: not a regular file in this checkout" >&2
    continue
  fi
  mode=644; [[ -x "$f" ]] && mode=755
  cp -a --parents -- "$f" "$tmp"
  files+=("$f") modes+=("$mode")
done < "$tmp/list"
((${#files[@]})) || { echo "no tracked files in system/" >&2; exit 1; }

# without root, a file in a directory we can't search looks missing
can_look_up() {
  local dir="${1%/*}"
  while [[ -n "$dir" && ! -e "$dir" ]]; do dir="${dir%/*}"; done
  [[ -x "${dir:-/}" ]]
}

# print a diff for every file that differs. sets changed (by index) and unreadable.
changed=() unreadable=()
show_changes() {
  local i f dest old mode status
  for i in "${!files[@]}"; do
    f="${files[i]}" dest="$dest_root/${files[i]#system/}"
    old="$dest" status=0
    if as_root test -L "$dest"; then
      echo "replace symlink $dest -> $(as_root readlink -- "$dest")"
      old=/dev/null
    elif ! as_root test -e "$dest"; then
      if ((dry_run)) && ! can_look_up "$dest"; then unreadable+=("$dest"); continue; fi
      echo "new file $dest (mode ${modes[i]})"
      old=/dev/null
    else
      if ((dry_run)) && [[ ! -r "$dest" ]]; then unreadable+=("$dest"); continue; fi
      mode="$(as_root stat -c %a -- "$dest")"
      if [[ "$mode" != "${modes[i]}" ]]; then
        echo "change mode of $dest: $mode -> ${modes[i]}"
        changed[i]=1
      fi
    fi
    as_root diff -u --label "$old" --label "$f" -- "$old" "$tmp/$f" || status=$?
    if ((status > 1)); then echo "couldn't compare $dest" >&2; exit 1; fi
    if ((status)) || [[ "$old" == /dev/null ]]; then changed[i]=1; fi
  done
}

preview() {
  show_changes > "$tmp/preview"
  # no control characters: an escape sequence in a file could hide part of its diff
  tr '\000-\010\013-\037\177' '?' < "$tmp/preview"
}

if ((dry_run)); then
  preview
  if ((${#unreadable[@]})); then
    echo "couldn't read without root, so not compared:" >&2
    printf '  %s\n' "${unreadable[@]}" >&2
  fi
  echo "${#changed[@]} of ${#files[@]} files would change"
  exit 0
fi

sudo pacman -S --needed tlp zram-generator pacman-contrib fwupd earlyoom reflector ccache mold rsync uwsm

# the packages come first, so this compares against their stock configs
preview
if ((${#changed[@]})); then
  if [[ ! -t 0 ]]; then
    echo "refusing to install without a terminal to confirm on. nothing was copied." >&2
    exit 1
  fi
  reply=
  read -rp "copy these ${#changed[@]} file(s) into / as root? [y/N] " reply || true
  if [[ "$reply" != [yY] && "$reply" != [yY][eE][sS] ]]; then
    echo "stopped: nothing was copied" >&2
    exit 1
  fi
fi

# copy config files. the first time one would replace a different file (e.g. a package's stock
# config), that file is kept as *.orig. a symlink (from the old stow setup) is just replaced.
# unchanged files are copied too, which resets their owner.
for i in "${!files[@]}"; do
  f="$tmp/${files[i]}" dest="$dest_root/${files[i]#system/}"
  # never point the login screen at a command that isn't there
  if [[ "$dest" == "$dest_root/etc/greetd/config.toml" ]] &&
    ! sudo test -x "$dest_root/usr/local/bin/hyprland-login"; then
    echo "kept $dest: $dest_root/usr/local/bin/hyprland-login isn't installed" >&2
    continue
  fi
  if sudo test -f "$dest" && ! sudo test -L "$dest" && ! sudo test -e "$dest.orig" && ! sudo cmp -s "$f" "$dest"; then
    sudo cp -a "$dest" "$dest.orig"
    echo "backed up $dest to $dest.orig"
  fi
  sudo install -DTm"${modes[i]}" "$f" "$dest"
  if [[ -n "${changed[i]:-}" ]]; then echo "installed $dest"; fi
done

# TLP: power saving + charge thresholds. it manages radios itself, so mask systemd-rfkill
sudo systemctl mask systemd-rfkill.service systemd-rfkill.socket
sudo systemctl enable --now tlp.service
sudo tlp start >/dev/null   # apply the thresholds now

# zram swap + its sysctl tuning
sudo systemctl daemon-reload
sudo systemctl start systemd-zram-setup@zram0.service
sudo sysctl -q --system

# TLP profile for docked / plugged in / on battery: at boot, after resume, and from udev
sudo udevadm control --reload
sudo systemctl enable --now power-mode-tlp.service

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
