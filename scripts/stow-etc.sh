#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
sudo stow -t / etc
# remove links left behind by files that were deleted from etc/
sudo find /etc -maxdepth 3 -xtype l -lname "*$(basename "$(pwd)")/etc/*" -print -delete