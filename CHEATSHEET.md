# Cheat sheet

Getting around this setup. `SUPER` is the Windows/logo key. **`SUPER + /` shows every keybind on
screen.** Details and the "why" are in the
[README](README.md).

## Windows and workspaces

| Keys | Does |
|---|---|
| `SUPER + Return` | terminal (kitty) |
| `SUPER + SHIFT + Return` | persistent terminal (tmux in the scratchpad): show / hide |
| `SUPER + D` | app launcher (press again to close) |
| `SUPER + E` | files (nautilus) |
| `SUPER + Q` | close window |
| `SUPER + H` / `J` / `K` / `L` | focus left / down / up / right |
| `SUPER + SHIFT + H` / `J` / `K` / `L` | move window left / down / up / right |
| `SUPER + 1`–`9` | go to workspace |
| `SUPER + SHIFT + 1`–`9` | move window to workspace |
| `SUPER + F` | float / tile window |
| `SUPER + SHIFT + F` | fullscreen |
| `SUPER + M` | maximize (keeps the bar) |
| `SUPER + Space` | flip split direction |
| `` SUPER + ` `` | show / hide scratchpad workspace |
| `` SUPER + SHIFT + ` `` | send window to scratchpad |
| `SUPER + drag` | move window with the mouse |
| `SUPER + right-drag` | resize window with the mouse |

## Overview and gestures

| Do | Gets |
|---|---|
| `SUPER + Tab` or 3-finger swipe **up** | workspace overview |
| 3-finger swipe **down**, `Esc`, or click | close overview |
| in the overview: click a workspace | switch to it |
| in the overview: drag a window onto a workspace | move it there |
| 3-finger swipe left / right | previous / next workspace |

Scrolling is traditional (content moves opposite to your fingers).

## System

| Keys | Does |
|---|---|
| `SUPER + Escape` | lock |
| `SUPER + SHIFT + P` | power menu (also the red button at the right end of the bar) |
| `SUPER + /` | show all keybinds |
| `SUPER + A` | quick settings: wifi, do not disturb, keep awake, night light, mic, sliders, taskbar options |
| `SUPER + P` | displays: switch monitor layout (both / monitor only / laptop only) |
| `SUPER + N` | notification panel (has a brightness slider) |
| `SUPER + SHIFT + N` | do not disturb on/off |
| `SUPER + V` | clipboard history (pick to copy) |
| `SUPER + S` | screenshot a region to `~/Pictures` |
| `SUPER + SHIFT + S` | screenshot a window to `~/Pictures` |
| `SUPER + C` | screenshot a region to the clipboard |
| `SUPER + SHIFT + B` | re-apply wallpaper |
| `SUPER + SHIFT + C` | reload Hyprland config |
| `SUPER + SHIFT + Escape` | reset widgets (if a menu or overlay gets stuck on screen) |
| volume / mute / mic / brightness / media keys | work as labelled (volume up also unmutes and stops at 100%, brightness stops at 1%) |

## Power menu

Open with `SUPER + SHIFT + P` or the bar's power button. Close with `Esc`, the same keys again, or
a click outside it.

| Key | Does |
|---|---|
| `L` | lock |
| `S` | suspend |
| `E` | log out (press twice) |
| `R` | reboot (press twice) |
| `P` | power off (press twice) |
| `W` | toggle **Reopen windows at next login** |

Clicking works the same way: log out, reboot and power off turn red on the first click and run
on the second.

## Top bar (waybar)

Hover any module for details.

| Module | Left click | Right click | Middle click | Scroll |
|---|---|---|---|---|
| now playing (left) | player card: artwork, seek, controls, player picker | next track | play / pause | |
| CPU % · temp | system monitor: graphs, temps, fan, disks, busiest processes | | | |
| updates (number) | pending updates, last health check, update button | | | |
| workspaces | switch | | | previous / next workspace on that screen |
| bell | notification panel | do not disturb | | |
| clipboard | pick from history | delete one entry | **wipe history** (asks first) | |
| volume | sound menu: sliders, output/input devices, per-app volume | mute | mute mic | volume |
| wifi | wifi menu: on/off, networks, click to join | connection editor | | |
| bluetooth | bluetooth menu: on/off, connect, pair, forget | bluetooth manager | | |
| battery | battery menu: both batteries, charge limit, power profile | | | |
| brightness | panel with slider | | | brightness |
| clock | GNOME Calendar | month / year view | back to today | change month |
| settings icon | quick settings | | | |
| power (red) | power menu | | | |

Menus that drop down from the bar close with `Esc` or a click anywhere else.

## Terminal (kitty)

| Keys | Does |
|---|---|
| `Ctrl + Shift + Enter` | new split window |
| `Ctrl + Shift + T` / `W` | new tab / close window |
| `Ctrl + Shift + ]` / `[` | next / previous tab |
| `Ctrl + Shift + C` / `V` | copy / paste |

## Persistent terminal (tmux)

`SUPER + SHIFT + Return` opens it. What runs in it keeps running when the window closes or Hyprland
restarts (not through a reboot). The prefix is `Ctrl + Space`: press it, let go, then press the key.
The session name at the top left turns orange while tmux waits for that key.

| Keys | Does |
|---|---|
| prefix, `f` | switch project (fzf): opens or creates its session. `dev-session` does the same in any terminal |
| prefix, `L` / `s` | back to the previous session / pick from all sessions |
| prefix, `\|` / `-` | split side by side / top and bottom, in the same folder |
| prefix, `h` / `j` / `k` / `l` | focus pane left / down / up / right |
| prefix, `z` | zoom the pane to the full window, and back |
| prefix, `c` / `1`–`9` | new window / go to window |
| prefix, `[` | scroll and copy: `v` select, `Ctrl + V` block, `y` copy, `q` leave |
| drag with the mouse | select and copy |
| `Shift` + drag | kitty's own selection, ignoring tmux |
| prefix, `d` | detach (leaves everything running) |
| prefix, `r` / `?` | reload `tmux.conf` / list every key |

## Shell

| Type | Gets |
|---|---|
| `Ctrl + R` | search command history (atuin if installed, otherwise fzf) |
| `Ctrl + T` | fuzzy pick a file, insert its path |
| `Alt + C` | fuzzy pick a folder and cd into it |
| `cd foo` | zoxide: jumps to the best match for "foo" among folders you've visited |
| `zi` | zoxide, pick interactively |
| `zz` | back to the previous folder |
| `ls` / `ll` / `lt` | eza: list / long list with hidden files and git status / 2-level tree |
| `cat file` | bat with syntax highlighting |
| `rg text` | ripgrep, including hidden files (not `.git`) |
| `fda name` | fd, including hidden and ignored files |
| `gs` / `gst` | `git status -sb` / `git status` |
| `g`, `ga`, `gc`, `gco`, `gsw`, `gd`, `gl`, `gp`, `glog` | short git aliases (defined in `~/.zshrc`) |
| `gds` | plain unified git diff (`git plain-diff`), no pager/delta/difftastic |
| `git dft` / `git dlog` / `git dshow` | diff / log -p / show through difftastic (structural diffs) |
| `git lg` | last 25 commits as a one-line graph |
| `git undo` | undo the last commit, keep its changes staged |
| `git wip` | commit all tracked changes as "wip", skipping hooks |
| `DELTA_FEATURES=+side-by-side git diff` | side-by-side delta view (wide monitors) |
| `ssh-add -l` | list keys in the systemd user ssh-agent (`$XDG_RUNTIME_DIR/ssh-agent.socket`) |
| `lg` | `lazygit` (interactive git TUI with delta diffs) |
| `v` | `nvim` (zero-plugin Gruvbox terminal editor; `Ctrl+h/j/k/l` moves splits) |
| a folder name on its own | cd into it |

**Dev CLI suite** (`./scripts/dev-setup.sh`, opt-in): installs `neovim`, `lazygit`, `gh`, `btop`, `xh` (HTTP client), `yq` (YAML/TOML/XML), `shellcheck`, `tokei` (LOC stats), `hyperfine` (benchmarking), `atuin` (shell history), and tools for coding agents.

**Coding agents** ([details](README.md#coding-agents)):

| Type | Gets |
|---|---|
| `wt add feat/x` / `wt` / `wt rm feat/x` | make / list / remove a git worktree next to the repo |
| `dev-session "$(wt add feat/x)"` | the same, opened in its own tmux session |
| `agent-run claude` | run an agent with a 12 GiB memory cap (`--mem 6G` to change it) |
| `just` | list the project's commands, if it has a `justfile` |

**Polyglot toolchains (`mise`, `uv`, `direnv`):**

- **mise** (`~/.config/mise/config.toml`) manages Node (`lts`), `pnpm` (`latest`), and per-project
  versions from `.nvmrc`, `.node-version`, `.python-version`, `.tool-versions`, or `mise.toml`
  (reverting to global defaults when you leave). Auto-install is off: run `mise install` when a
  project asks for a version you haven't installed yet.
- **uv** handles Python projects (`uv venv`, `uv sync`, `uv run`) and isolated Python CLIs
  (`uv tool install <pkg>` into `~/.local/bin`) — never `pip install` into Arch's `/usr/bin/python3`.
- **direnv** loads per-project `.envrc` files once opted in with `direnv allow` (and unloads them
  when you leave). Keep local secrets in `.env` or `.envrc.local` (both gitignored).

## Common tasks

| Want to | Do |
|---|---|
| update the system | click the update number in the bar → **Update with sys-update…**, or run `sys-update` (never plain `paru -Syu`) |
| check everything's healthy | `sys-update check` |
| check config after editing `hyprland.lua` | `sys-update verify` |
| snapshot the system before something risky | `sys-update snapshot` |
| drop the pre-update snapshot once all is well | `sys-update snapshot clean` |
| connect to wifi | click the wifi icon and pick a network (or run `nmtui`) |
| connect or pair a Bluetooth device | click the bluetooth icon and pick it. New device: put it in pairing mode and press the scan button first |
| change audio output / input | click the volume icon and pick a device |
| charge to 100% for a trip | battery icon → **Charge to 100%** (back to 80% after reboot or **Restore limit**) |
| stop the screen locking (presentation, download) | `SUPER + A` → **Keep awake** (turn it off after) |
| save battery / go faster | battery icon → power profile **Saver** / **Perf** (**Auto** to go back to following docked / plugged in / battery) |
| see which power mode it's in | `power-mode` (docked, plugged, battery) |
| change idle times, effects, brightness limit or profile for docked / plugged in / battery | battery icon → **Power modes** |
| change wallpaper | replace `~/Pictures/wallpapers/current.jpg`, then `SUPER + SHIFT + B` |
| get my windows back after a reboot | restart or log out from the power menu (with **Reopen windows at next login** on) or `sys-update`: they come back on their own. Otherwise `SUPER + A` → restore icon (or `session restore`) |
| switch monitor layout | `SUPER + P` → pick one (e.g. **Monitor only** with the lid closed) |
| set up a new monitor layout | `SUPER + P` → **Edit layouts…** (`hyprctl monitors` for names), then **Reload** |
| check for firmware updates | `fwupdmgr refresh && fwupdmgr get-updates` |
| reload the bar / notifications | `bar-menu apply` (or `pkill -SIGUSR2 waybar`) / `swaync-client -R && swaync-client -rs` |
| hide, show or reorder bar items | `SUPER + A` → **Taskbar options**: tick or untick (separately for large screens, and for small screens with others or alone), drag rows to reorder. Click a row to use an item that's hidden from the bar |
| update Zen Browser on Arch | run `sys-update`; its AUR package is included with the other system updates |
| change Brave / VS Code launch flags | edit `~/.config/brave-flags.conf` / `code-flags.conf`, restart the app |
| edit any config | edit it in `~/dotfiles` (everything in `~` links there), then commit |

## Local containers

See [Containers and local services](README.md#containers-and-local-services) for setup and a Compose example.

| Want to | Do |
|---|---|
| set up rootless Podman and Distrobox | from the repo, run `stow -t "$HOME" podman` then `./scripts/dev-containers-setup.sh` |
| check the Docker-compatible API socket | `systemctl --user status podman.socket` |
| publish a local database port | bind `127.0.0.1:5432:5432` in Compose or use `-p 127.0.0.1:5432:5432` with Podman |
| cap database or search memory | `--memory=2g` with Podman, or `deploy.resources.limits.memory: 2g` in Compose |
| save battery | check `podman ps`, then `podman-compose stop` in the project directory |
| remove a Compose stack and keep named volumes | `podman-compose down` |
| create or enter the Ubuntu box | `distrobox assemble create --file ~/.config/distrobox/distrobox.ini`, then `distrobox enter ubuntu-24` |
| remove the Ubuntu box and keep its home | `distrobox stop ubuntu-24`, then `distrobox rm ubuntu-24` |
| check container disk use or prune old dangling images | `podman system df` or `podman image prune --filter "until=168h"` |

## Memory, builds and mirrors

| Want to | Do |
|---|---|
| check memory protection | `sys-update check` reports `earlyoom.service` status. `journalctl -u earlyoom -n 20` shows recent memory reports. |
| see the next mirror refresh | `systemctl list-timers reflector.timer`. It updates `/etc/pacman.d/mirrorlist` weekly with US and Canadian HTTPS mirrors sorted by download rate. |
| check compiler cache hits | `ccache -s`. AUR C/C++ builds and `sys-update` Hyprspace rebuilds use the compressed 5 GB cache when ccache is installed. |
| link with mold | use `-fuse-ld=mold` in C/C++ link flags or `-C link-arg=-fuse-ld=mold` in Rust flags when using the system C compiler driver |
| limit build heat on battery or in TLP Saver | `MAKEFLAGS=-j4 make` or `CARGO_BUILD_JOBS=4 cargo build`. For AUR builds, temporarily replace the all-CPU default with `MAKEFLAGS="-j4"` in `~/.config/pacman/makepkg.conf`. |

## Where things are

| What | Where |
|---|---|
| Hyprland config | `~/.config/hypr/hyprland.lua` |
| update logs + rollback commands | `~/.local/state/sys-update/` |
| system rollback steps for the last update | `~/.local/state/sys-update/last-snapshot.txt` |
| `/boot` from before the last kernel update | `/var/backups/boot-pre-update/` |
| Hyprland log | `$XDG_RUNTIME_DIR/hypr/*/hyprland.log` |
| screenshots | `~/Pictures` |
| Hyprspace plugin source / build | `~/src/Hyprspace` → `~/.local/lib/hyprland/Hyprspace.so` |
| compiler cache and AUR build settings | `~/.config/ccache/ccache.conf` and `~/.config/pacman/makepkg.conf` |
| memory and mirror settings | `/etc/default/earlyoom` and `/etc/xdg/reflector/reflector.conf`, copied by `scripts/system-setup.sh` |

## If it breaks

| Symptom | Try |
|---|---|
| a menu / dimmed overlay won't go away | `SUPER + SHIFT + Escape` |
| desktop looks default, keys don't work | `SUPER + Return` (or `SUPER + Q`) for a terminal, then `sys-update check` |
| red "cannot open hyprland.lua" banner | `hyprctl reload config-only` |
| Hyprland won't start | `Ctrl + Alt + F2`, log in, `sh ~/.local/state/sys-update/rollback.sh`. If that isn't enough: [undo a whole update](#undo-a-whole-update) |
| login returns to the login screen | `F3` there, pick plain **Hyprland**, then `journalctl --user -b -t uwsm` to see why |
| machine won't boot | GRUB → *Advanced options* → the other kernel (`linux` / `linux-lts`). If neither works: [undo a whole update](#undo-a-whole-update) from a live USB |
| overview won't open | `sys-update verify` (rebuilds Hyprspace), then log out and in |
| broke a config file | `git -C ~/dotfiles diff`, then `git -C ~/dotfiles checkout -- <file>` |

### Undo a whole update

`Ctrl + Alt + F2`, log in, then `cat ~/.local/state/sys-update/last-snapshot.txt` for these commands
with the real snapshot name. Run them one at a time and stop if one fails:

```bash
SNAP=snap_pre_YYYYMMDD_HHMM          # from last-snapshot.txt, or: sudo lvs
sudo mount -o ro /dev/volgroup0/$SNAP /mnt
sudo rsync -aHAXx --delete --exclude=/lost+found /mnt/var/backups/boot-pre-update/ /boot/
sudo umount /mnt
sudo lvconvert --merge volgroup0/$SNAP    # "delayed" is expected: it happens on the reboot
sudo reboot
```

Puts `/` and `/boot` back, leaves `/home` alone. Afterwards run `sys-update verify`. No boot at all,
or no snapshot: [README](README.md#roll-back-the-whole-system).
