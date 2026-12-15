# shortcuts for this repo's scripts. run `just` to list them.

_default:
    @just --list --unsorted

# run the offline checks (no desktop needed)
check:
    ./scripts/check.sh

# scan the whole git history for secrets
secrets:
    gitleaks git --redact --verbose --no-banner

# check the live Hyprland, greetd and kernel config, and rebuild Hyprspace if Hyprland changed
verify:
    sys-update verify

# link every package into $HOME (only from ~/dotfiles: links have to point at the live checkout)
stow:
    @[ "$(pwd -P)" = "$(realpath ~/dotfiles)" ] || { echo "run this in ~/dotfiles, not a worktree" >&2; exit 1; }
    ./scripts/stow.sh
