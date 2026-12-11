#!/usr/bin/env bash
set -euo pipefail

# usage: hypr-dim.sh dim|restore
act="${1:-dim}"

# detect ac online (1=ac, 0=battery)
ac_path="/sys/class/power_supply/AC/online"
if [[ ! -f "$ac_path" ]]; then
  # fallback scan if ac is named oddly
  for d in /sys/class/power_supply/*/online; do
    [[ -e "$d" ]] || continue
    base="$(basename "$(dirname "$d")")"
    if [[ "$base" =~ ^AC|ACAD|AC0$ ]]; then
      ac_path="$d"
      break
    fi
  done
fi
ac_val="0"
[[ -f "$ac_path" ]] && ac_val="$(cat "$ac_path" 2>/dev/null || echo 0)"

# panel backlight via sysfs; fallback name
dev=""
for _d in /sys/class/backlight/*; do
  [[ -e "$_d" ]] && { dev="$(basename "$_d")"; break; }
done
dev="${dev:-intel_backlight}"

state="${XDG_RUNTIME_DIR:-/run/user/$UID}/.hypridle-bright"

case "$act" in
  dim)
    # only dim on battery; on AC there is nothing to save or lower
    if [[ "$ac_val" == "1" ]]; then
      exit 0
    fi
    cur="$(brightnessctl --device="$dev" g)"
    printf "%s:%s\n" "$dev" "$cur" > "$state"
    brightnessctl --device="$dev" set 20%
    ;;
  restore)
    # restore regardless of AC state, but only if we actually dimmed earlier;
    # with no saved state this is a no-op (never force a hardcoded level)
    if [[ -f "$state" ]]; then
      IFS=: read -r sdev cur < "$state"
      brightnessctl --device="${sdev:-$dev}" set "$cur"
      rm -f "$state"
    fi
    ;;
  *)
    echo "usage: $(basename "$0") {dim|restore}" >&2
    exit 2
    ;;
esac