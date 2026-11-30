# dotfiles

Arch + Hyprland setup (gruvbox), managed with [GNU Stow](https://www.gnu.org/software/stow/).
Each top-level folder is a stow package that mirrors `$HOME`, except `etc/`, which mirrors `/`.

## Setup

```bash
./scripts/bootstrap.sh       # install packages, enable services, then stow everything
./scripts/stow.sh            # just (re)stow the $HOME packages
sudo ./scripts/stow-etc.sh   # stow etc/ into / (greetd config)
./scripts/theme-setup.sh     # gtk/icon/cursor themes (needs CURSOR_ASSET_URL, see the script)
./scripts/system-setup.sh    # battery care, zram swap, pacman cache cleanup, fwupd (needs sudo)
```

## Keybinds

Defined in `hypr/.config/hypr/hyprland.lua`.

| Keys | Action |
|---|---|
| `SUPER + Return` / `D` / `E` | terminal (kitty) / app launcher / files (nautilus) |
| `SUPER + Q` | close window |
| `SUPER + F` | toggle floating |
| `SUPER + SHIFT + F` / `SUPER + M` | fullscreen / maximize (keeps the bar) |
| `SUPER + Space` | toggle split direction |
| `SUPER + H J K L` (+ `SHIFT`) | focus (move) window left / down / up / right |
| `SUPER + 1–9` (+ `SHIFT`) | go to (move window to) workspace |
| `SUPER + `` ` `` (+ `SHIFT`) | show/hide scratchpad (send window to it) |
| `SUPER + Tab`, 3-finger swipe up/down | workspace overview (Hyprspace) |
| 3-finger swipe left/right | switch workspace |
| `SUPER + drag` / `SUPER + right-drag` | move / resize window |
| `SUPER + S` / `SHIFT + S` / `C` | screenshot region / window to ~/Pictures, region to clipboard |
| `SUPER + V` | clipboard history |
| `SUPER + N` / `SHIFT + N` | notification panel / do-not-disturb |
| `SUPER + Escape` / `SUPER + SHIFT + P` | lock / power menu |
| `SUPER + SHIFT + B` / `SHIFT + C` | re-apply wallpaper / reload Hyprland |

## System config (`system/`)

`system/` holds files for `/etc` that `system-setup.sh` **copies** into place rather than
stowing. `/home` is a separate volume, and some of these are read at boot before it's mounted,
so a symlink into this repo would point at nothing. After editing one, re-run
`./scripts/system-setup.sh`.

- **TLP** (`tlp.d/10-battery-care.conf`): power saving, and both batteries charge only between
  75% and 80% to slow wear. For a full charge before a trip, run `sudo tlp fullcharge`. The
  limits come back on the next boot.
- **zram** (`systemd/zram-generator.conf`, `sysctl.d/99-vm-zram-parameters.conf`): compressed
  swap in RAM, half of RAM up to 8 GiB. There's no disk swap on this machine.
- **paccache.timer**: trims the pacman package cache weekly, keeping the last 3 versions.
- **fwupd**: BIOS / Thunderbolt firmware from Lenovo via LVFS. Check with
  `fwupdmgr refresh && fwupdmgr get-updates`, and apply with `fwupdmgr update`.

## Hyprspace (workspace overview plugin)

`hypr/.config/hypr/hyprland.lua` loads the [Hyprspace](https://github.com/KZDKM/Hyprspace)
plugin from `~/.local/lib/hyprland/Hyprspace.so`. The compiled plugin is **not** in this repo,
so it has to be built:

- on a new machine
- after every Hyprland update, because a plugin only loads into the exact Hyprland version it
  was built against

When it's missing or out of date, nothing crashes: the overview just won't open, and
`hyprctl plugin list` won't show Hyprspace.

### Build / rebuild

Needs `base-devel` and the Hyprland headers (they come with the `hyprland` package).

```bash
git clone https://github.com/KZDKM/Hyprspace ~/src/Hyprspace   # first time only
cd ~/src/Hyprspace
git pull
make all
mkdir -p ~/.local/lib/hyprland
cp Hyprspace.so ~/.local/lib/hyprland/
```

Then log out and back in, so Hyprland loads the new build.

If Hyprspace doesn't support your Hyprland version yet, the build fails. Check the note at the
top of its README for the latest supported version.

### Controls

- `SUPER + Tab`: toggle the overview
- 3-finger swipe up / down: open / close it
- click a workspace to switch to it, or drag a window onto one to move it there
- Esc or a click closes it

The swipes go through `hl.gesture` rather than the plugin's own gesture support
(`disableGestures = true`), because the plugin's built-in swipe never fired on this setup.

### Alternative: hyprpm

Hyprland's plugin manager can rebuild plugins automatically after updates:

```bash
sudo pacman -S hyprpm
hyprpm update
hyprpm add https://github.com/KZDKM/Hyprspace
hyprpm enable Hyprspace
```

If you switch to it, remove the `hl.plugin.load(...)` line in `hyprland.lua` so the plugin isn't
loaded twice, and follow the [Hyprland wiki](https://wiki.hypr.land/Plugins/Using-Plugins/) for
loading hyprpm plugins at startup.
