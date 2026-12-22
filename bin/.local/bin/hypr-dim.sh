#!/usr/bin/env bash
set -euo pipefail

# usage: hypr-dim.sh dim|restore
# hypridle runs it, only in the power modes that dim (its condition_cmd)
act="${1:-dim}"

# panel backlight via sysfs; fallback name
dev=""
for _d in /sys/class/backlight/*; do
  [[ -e "$_d" ]] && { dev="$(basename "$_d")"; break; }
done
dev="${dev:-intel_backlight}"

state="${XDG_RUNTIME_DIR:-/run/user/$UID}/.hypridle-bright"

case "$act" in
  dim)
    cur="$(brightnessctl --device="$dev" g)"
    low=$(( $(brightnessctl --device="$dev" m) / 5 ))
    # already that dim, by hand or by an earlier timer: nothing to save or lower
    if ((cur <= low)); then
      exit 0
    fi
    printf "%s:%s\n" "$dev" "$cur" > "$state"
    brightnessctl --device="$dev" set "$low"
    ;;
  restore)
    # in any mode, but only if we actually dimmed earlier;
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
