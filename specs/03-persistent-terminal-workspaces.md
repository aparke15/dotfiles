# Spec 03: Persistent Terminal Workspaces (`tmux` in Hyprland Scratchpad)

## Goal & Motivation

Make long-running developer processes (dev servers, test watchers, database tunnels, SSH sessions, AI CLI agents) survive Hyprland restarts, crashes, and monitor hotplugs, while giving instant single-key access via the existing Hyprland scratchpad.

## Current State

- `bin/.local/bin/session:113-117` restores Kitty windows in their last shell directory (`kitty --directory <cwd>`), but cannot restore running foreground processes inside terminals.
- `hypr/.config/hypr/hyprland.lua:262-263` already defines a scratchpad workspace (`special:scratch`) bound to `` SUPER + ` `` and `` SUPER + SHIFT + ` ``.
- `kitty/.config/kitty/kitty.conf` defines native Kitty splits/tabs (`Ctrl+Shift+Enter`, `Ctrl+Shift+T`), which live in the GUI Kitty process and die when Hyprland exits.

## Proposed Design

### 1. Terminal Multiplexer: `tmux` (Arch `extra/tmux`)

*(Alternative: `zellij` if you prefer discoverable on-screen keybind hints over classic `tmux` bindings; `tmux` is recommended here for lower memory footprint, universal SSH familiarity, and rock-solid stability.)*

- Create a new Stow package `tmux/.config/tmux/tmux.conf` styled in the repo's exact Gruvbox dark palette (`#1d2021`, `#282828`, `#3c3836`, `#ebdbb2`, `#fabd2f`, `#fe8019`, `#a89984`):
  - Prefix: `Ctrl + Space` (ergonomic, avoids colliding with readline `Ctrl + A` / `Ctrl + B`).
  - Truecolor + Kitty passthrough (`default-terminal "tmux-256color"`, `terminal-overrides ",xterm-kitty:RGB"`, `allow-passthrough on`).
  - Mouse support on (`set -g mouse on`), `escape-time 0`, `history-limit 50000`, `base-index 1`, `pane-base-index 1`, `renumber-windows on`.
  - Vim-style pane navigation (`h/j/k/l`) and intuitive splits (`|` horizontal, `-` vertical) inheriting `#{pane_current_path}`.
  - Copy mode integrated with Wayland clipboard (`wl-copy`).
  - Minimal Gruvbox status bar at top or bottom (matching Waybar's aesthetic: yellow active window pill, session name, host/git-dir).

### 2. Scratchpad Integration in `hyprland.lua`

- Add a tiny launcher script `bin/.local/bin/scratch-term`:
  - Checks if a window with class `dev-scratch` already exists via `hyprctl clients -j`.
  - If yes, toggles `special:scratch`.
  - If no, launches `kitty --class dev-scratch -e tmux new-session -A -s main` into `special:scratch`.
- Add a window rule in `hypr/.config/hypr/hyprland.lua`:
  ```lua
  hl.window_rule({
      name = "scratch-term",
      match = { class = "^(dev-scratch)$" },
      float = true,
      size = "85% 80%",
      center = true,
  })
  ```
- Bind `SUPER + SHIFT + Return` (or make `` SUPER + ` `` launch it if `special:scratch` is empty) with a `"Apps|Persistent terminal (tmux)"` description so it appears automatically in `keybinds-menu`.
- Add `"dev-scratch"` to `EXCLUDE` in `bin/.local/bin/session` so session restore doesn't spawn duplicate scratch terminals (and optionally re-attach cleanly on login).

### 3. Project Session Launcher (`bin/.local/bin/dev-session`)

- Add a lightweight `fzf`-powered project switcher (`dev-session` / `tmux-sessionizer` pattern):
  - Scans configured project roots (e.g., `~/src`, `~/projects`, `~/work`, `~/dotfiles`) via `fd --type d --max-depth 2`.
  - Picks a directory with `fzf`, creates or attaches to a named `tmux` session (`<repo-name>`).
  - If the repo contains a local `.tmux-layout.sh` (or `mise.toml` / `package.json`), optionally creates standard windows (`editor`, `server`, `shell`).
- Bind inside `tmux` (`prefix + f` via `display-popup -E ~/.local/bin/dev-session`) for zero-friction project switching.

### 4. Optional Reboot Persistence

- Keep reboot persistence simple and explicit: a `tmux-resurrect` (or tiny 30-line script saving `tmux list-panes -a` working directories to `~/.local/state/tmux/layout.tsv`) restores named sessions & directories after a full reboot without adding heavy plugin managers.

## Dotfiles Changes

| Action | File |
|---|---|
| Add | `tmux/.config/tmux/tmux.conf` |
| Add | `bin/.local/bin/scratch-term` |
| Add | `bin/.local/bin/dev-session` |
| Edit | `scripts/stow.sh` — add `tmux` to `packages=(...)` |
| Edit | `scripts/bootstrap.sh` — add `tmux` to dev packages |
| Edit | `hypr/.config/hypr/hyprland.lua` — add `dev-scratch` window rule & bind |
| Edit | `bin/.local/bin/session` — add `"dev-scratch"` to `EXCLUDE` |
| Edit | `CHEATSHEET.md`, `README.md` — document scratchpad `tmux` & `dev-session` |

## Verification

- [ ] Pressing the scratchpad bind spawns a centered Gruvbox `tmux` Kitty window (`session: main`); pressing again hides/shows it instantly.
- [ ] Closing Kitty or restarting Hyprland and re-opening `scratch-term` re-attaches to the live `tmux` session with running processes intact.
- [ ] Copying text in `tmux` copy mode populates the Wayland clipboard (`wl-paste`).
- [ ] `dev-session` switches between repos cleanly both inside and outside `tmux`.
