#!/usr/bin/env bash
set -euo pipefail

if (( EUID == 0 )) || [[ ! -d "${XDG_RUNTIME_DIR:-}" ]]; then
  echo "Run this from your regular user's login session." >&2
  exit 1
fi

# Serialize setup runs for this user.
exec {setup_lock}>"$XDG_RUNTIME_DIR/dotfiles-dev-containers.lock"
flock "$setup_lock"

login=$(id -un)
packages=(podman podman-compose passt fuse-overlayfs distrobox)
missing=()
for package in "${packages[@]}"; do
  pacman -Qq "$package" >/dev/null 2>&1 || missing+=("$package")
done
if (( ${#missing[@]} )); then
  # Use the existing sync database. Refresh and upgrade together through sys-update.
  sudo pacman -S --needed "${missing[@]}"
fi

missing_subid_range() {
  local subid_file=$1 accounts_file=$2
  local source=$subid_file
  [[ -e "$source" ]] || source=/dev/null

  # Reserve a 65,536-ID block in Arch's default subordinate-ID pool.
  # Account IDs are off limits too, even if they are outside the usual login range.
  awk -F: -v login="$login" -v uid="$EUID" '
    FILENAME == ARGV[1] {
      if ($3 ~ /^[0-9]+$/) {
        first[++n] = $3 + 0
        last[n] = first[n]
      }
      next
    }
    NF == 3 && $2 ~ /^[0-9]+$/ && $3 ~ /^[0-9]+$/ && $3 > 0 {
      if ($1 == login || ($1 ~ /^[0-9]+$/ && $1 + 0 == uid)) existing = 1
      first[++n] = $2 + 0
      last[n] = first[n] + $3 - 1
    }
    END {
      if (existing) exit
      start = 100000
      for (i = 1; i <= n; i++) {
        if (first[i] <= start + 65535 && last[i] >= start) {
          start = last[i] + 1
          # Earlier entries can overlap the new candidate in an unsorted file.
          i = 0
        }
      }
      if (start + 65535 > 600100000) exit 1
      printf "%.0f-%.0f\n", start, start + 65535
    }
  ' "$accounts_file" "$source" || {
    printf 'Could not find an available subordinate ID range in %s.\n' "$subid_file" >&2
    return 1
  }
}

subuids=$(missing_subid_range /etc/subuid /etc/passwd)
subgids=$(missing_subid_range /etc/subgid /etc/group)
mappings=()
[[ -z "$subuids" ]] || mappings+=(--add-subuids "$subuids")
[[ -z "$subgids" ]] || mappings+=(--add-subgids "$subgids")
if (( ${#mappings[@]} )); then
  sudo usermod "${mappings[@]}" -- "$login"
fi

systemctl --user enable --now podman.socket
