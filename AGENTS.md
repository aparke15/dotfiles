# Working in this repo

Arch + Hyprland dotfiles for one laptop, managed with GNU Stow. The repo is public.
[README.md](README.md) explains how each piece works and why: read its section on whatever you're
changing, and update it and [CHEATSHEET.md](CHEATSHEET.md) when the behaviour they describe changes.
The README is long: find the section with `grep -n '^##' README.md` and read only those lines.

## Layout

- Each top-level folder listed in `scripts/stow.sh` is a stow package mirroring `$HOME`. Add new
  packages to that list.
- `system/` mirrors `/` and is copied there by `scripts/system-setup.sh`.
- The other folders aren't stowed: `specs/` is design notes, `ssh/` a template `bootstrap.sh` copies.

## Where it runs

- The desktop uses the links in `~`, which point into `~/dotfiles`. Edits there are live at once. In
  any other checkout or worktree you can lint and test, but the desktop isn't running that code.
- Some checkouts are on other machines, including Windows, where the scripts don't run. Anything that
  needs the live desktop (`hyprctl`, eww, waybar) has to be tried on the laptop.

## Validate every change

- `./scripts/check.sh`: offline, needs no desktop, and runs in CI. It prints `SKIP` for tools that
  aren't installed, so report those as not checked.
- That takes about ten seconds, most of it tests. While you're still editing, run only the test file
  that covers your change, then `check.sh` once before you commit:
  `python3 -IB -m unittest discover -s tests -p test_power_mode.py`, or for one class of the big file
  `python3 -IB -m unittest discover -s scripts -p test_dotfiles.py -k WifiMenuTest`.
- After editing `hyprland.lua`, where Hyprland is installed, also run
  `Hyprland --verify-config -c hypr/.config/hypr/hyprland.lua`. It exits 1 even on a good config:
  `plugin.overview.*` "unknown config key" lines are expected, anything else is a real error.
  (`sys-update verify` checks the live `~/.config/hypr`, not your worktree.)
- Put tests in `tests/test_*.py`, with temporary folders and mocked desktop commands.

## Don't sit and wait

- **CI takes about a minute.** Wait for it in the background (`gh run watch <id> --exit-status`, or your
  tool's own way of watching a PR) and carry on. Don't add it to the end of a command whose output you
  need, or send it alongside other tool calls: they can all be held until it ends.
- **No fixed `sleep`** after a push or merge. Check for what you need, and retry every second or two.
- **One `gh` call for many items**: `gh issue list --state all --json number,title,body` (or `gh pr list`),
  not a loop of `gh issue view`. Each call takes a second or two.

## Leave to the owner

- Anything that needs sudo: `bootstrap.sh`, `system-setup.sh`, `dev-setup.sh`,
  `dev-containers-setup.sh`, and applying changes under `system/`. Say what to run after merging.
- System updates go through `sys-update`, which snapshots first and checks the result. Don't run
  `pacman -Syu` or `paru -Syu` yourself.

## Things that break the desktop

- Link packages with `scripts/stow.sh`, never `stow -R`: it briefly removes `~/.config/hypr`, and
  Hyprland can reload into its default config.
- Replace `Hyprspace.so` by copying to a new name and renaming. Overwriting the loaded file can crash
  Hyprland.
- In `eww.yuck`, an `:onclick` / `:onchange` that calls one of our scripts must end in `&` (or
  `(a; b) &`). The scripts call back into eww, which is waiting for them, so it can deadlock.

## Conventions

- **Keybinds** in `hyprland.lua` go through `bind(keys, action, "Group|label")`, which feeds the
  `SUPER + /` overlay. Only keys inside a submap use `hl.bind` directly.
- **New bar item**: `modules.jsonc`, a section in `layouts.json`, and `ITEMS` in `bar-menu`.
- **New popup**: a `popup-<name>` window in `eww.yuck`, plus `POPUPS` and `WIDTH` in `bar-popup`
  (the width must match).
- The window class **`dev-scratch`** has to match in `scratch-term`, `hyprland.lua` and `EXCLUDE` in
  `session`.

## Public repo

Keep hostnames, network names, keys and other personal details out of files, commits and PRs. They
belong in the gitignored `*.local.*` files. If `.gitignore` blocks a file, don't force-add it.
