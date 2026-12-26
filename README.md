# dotfiles

Arch + Hyprland on a ThinkPad T480 (14" 2560x1440, two batteries), gruvbox everywhere.
Managed with [GNU Stow](https://www.gnu.org/software/stow/): each top-level folder is a package
whose contents mirror `$HOME`. The exception is `system/`, which is copied into `/` (see
[System config](#system-config-system)).

**Day-to-day keys, gestures and commands: [CHEATSHEET.md](CHEATSHEET.md).**

- [Install on a new machine](#install-on-a-new-machine)
- [Validate the checkout offline](#validate-the-checkout-offline)
- [What's in here](#whats-in-here)
- [How the desktop fits together](#how-the-desktop-fits-together)
- [Shell](#shell)
- [Containers and local services](#containers-and-local-services)
- [Coding agents](#coding-agents)
- [Updating: `sys-update`](#updating-sys-update)
- [System config (`system/`)](#system-config-system)
- [Native builds](#native-builds)
- [Hyprspace (workspace overview plugin)](#hyprspace-workspace-overview-plugin)
- [When things break](#when-things-break)
  - [Roll back the whole system](#roll-back-the-whole-system)
- [Hardware notes](#hardware-notes)

## Install on a new machine

Clone to `~/dotfiles` (scripts and a few configs assume that path and the user `aaron`), then:

```bash
./scripts/bootstrap.sh       # packages, services, paru, AUR apps, stow, mise runtimes, system-setup
./scripts/bootstrap.sh --dev # same, plus optional dev toolchains (rustup, github-cli)
./scripts/dev-setup.sh       # optional: terminal dev CLI suite (neovim, lazygit, gh, xh, yq, ...)
./scripts/theme-setup.sh     # gtk/icon/cursor themes, at the versions pinned in the script
sudo systemctl enable --now greetd   # login screen
sys-update verify            # builds the Hyprspace plugin for the installed Hyprland
```

Log in through greetd (tuigreet), which starts Hyprland under `uwsm` ([how](#how-the-desktop-fits-together)).

Every script is safe to re-run:

- `bootstrap.sh` only does the full `pacman -Syu` on its first run. It leaves a marker in
  `~/.local/state/dotfiles/bootstrapped`, and after that only installs packages that are missing,
  so updates always go through `sys-update`. It shows paru's PKGBUILD and asks before building it,
  and paru then shows the PKGBUILDs of the AUR apps.
- `stow.sh` leaves existing links alone and removes links to files deleted from the repo.
  It avoids `stow -R` on purpose: that briefly removes `~/.config/hypr`, which Hyprland's
  auto-reload can catch, falling back to a default config.

Each can also be run on its own:

| Script | Does |
|---|---|
| `scripts/stow.sh` | stow every `$HOME` package (add new packages to its list) |
| `scripts/dev-setup.sh` | opt-in developer CLI tier (`neovim`, `lazygit`, `github-cli`, `btop`, `xh`, `go-yq`, `shellcheck`, `tokei`, `hyperfine`, `atuin`) and [tools for coding agents](#coding-agents); uses `pacman -S --needed`, never `-Syu` |
| `scripts/system-setup.sh` | copies `system/` into `/` (greetd, TLP and its [power modes](#power-modes), zram, earlyoom, Reflector, `/boot` backup hook), sets up services, and installs ccache, mold, and rsync (needs sudo) |
| `scripts/theme-setup.sh` | installs the GTK theme, icons and cursors, then sets gsettings and env vars |
| `scripts/dev-containers-setup.sh` | optionally install rootless Podman, Compose and Distrobox |

## Validate the checkout offline

Run `./scripts/check.sh` in a Git checkout with Bash, Zsh, and Python 3.11 or newer. It works from
a TTY or CI without a live desktop or network access. It checks shell syntax, compiles Python
scripts, and parses the greetd, Starship, mise, and Podman TOML, Waybar and SwayNC JSON/JSONC, and
Fontconfig XML. The `bar-menu`, `sys-update`, `boot-backup`, `session`, `scratch-term`, and
`dev-session` tests use temporary state and mock desktop, LVM, and package commands, as do those for
the bootstrap, theme, and system setup scripts. With `tmux`
installed, `tmux.conf` and `dev-session` are also tested on a private tmux server. The tests run side
by side (`scripts/run_tests.py`), so each one needs its own folder, socket or port.

Install `shellcheck` for Bash and other supported shells, `ruff` for Python linting, `luac` for
Hyprland Lua syntax, and `desktop-file-validate` for desktop entries. Zsh uses `zsh -n`. The XML
check uses `xmllint` when available and Python's XML parser otherwise. If SwayNC's installed
`configSchema.json` is present, Python `jsonschema` 4.18 or newer in the active interpreter is
required for schema validation. On Arch this is available as `python-jsonschema`.

The checker reports unavailable optional checks, continues after failures, and exits nonzero if
any check fails. Fixtures and compilation output are cleaned up from the checkout on exit.

GitHub Actions runs it on every pull request and on pushes to `main`, in an Arch container with all
the optional tools (`.github/workflows/check.yml`). A merge that leaves `main` with exactly the files
the pull request's own run passed on isn't checked again.

`./scripts/install-hooks.sh` optionally installs git hooks. Name the ones you want, or none for all:

- `pre-commit` scans staged changes with `gitleaks` (if installed) and then runs the checker.
  `git commit --no-verify` skips it once.
- `post-merge` and `post-rewrite` reload Hyprland after a pull that changed `hyprland.lua`. Without
  them, a pull can leave it on the old config, including T3 Code's automatic ones.

They cover every worktree of the clone and won't replace a hook you already have. Delete the file in
`.git/hooks` to remove one.

## What's in here

| Package | Configures | Notes |
|---|---|---|
| `hypr` | `~/.config/hypr/` | `hyprland.lua` (the live config, Lua format), `hypridle.conf`, `hyprlock.conf`, `hyprpaper.conf` |
| `waybar` | `~/.config/waybar/` | top bar: `modules.jsonc` (module definitions), `layouts.json` (default items for small/large screens; your changes go to the gitignored `layouts.local.json`), `style.css`. waybar runs a config generated from these by `bar-menu` |
| `swaync` | `~/.config/swaync/` | notification daemon + panel (with a brightness slider) |
| `wofi` | `~/.config/wofi/` | app launcher, also used as a menu for clipboard history |
| `eww` | `~/.config/eww/` | widgets: the power menu and the bar popups (`eww.yuck` layout, `eww.scss` gruvbox styles) |
| `kitty` | `~/.config/kitty/kitty.conf` | terminal, gruvbox colours, FiraCode Nerd Font |
| `tmux` | `~/.config/tmux/tmux.conf` | gruvbox status bar, `Ctrl + Space` prefix, Wayland clipboard: [Persistent terminals](#how-the-desktop-fits-together) |
| `kanshi` | `~/.config/kanshi/config` | monitor profiles: `undocked` (laptop at 1.25x) and `office` (DP-5 + laptop) |
| `zsh` | `~/.zshrc`, `~/.zshenv`, `~/.config/starship.toml` | see [Shell](#shell) |
| `mise` | `~/.config/mise/config.toml` | Node (`lts`) and pnpm (`latest`), reads `.nvmrc`, `.node-version`, `.python-version`, `mise.toml` |
| `atuin` | `~/.config/atuin/config.toml` | searchable shell history on `Ctrl + R`, local only (no sync, no update checks) |
| `podman` | `~/.config/containers/containers.conf`, `~/.config/distrobox/distrobox.ini` | rootless Podman defaults and an Ubuntu 24.04 box template |
| `ccache` | `~/.config/ccache/ccache.conf` | compressed 5 GB compiler cache |
| `pacman` | `~/.config/pacman/makepkg.conf` | enables ccache and parallel make jobs for AUR builds |
| `git` | `~/.gitconfig`, `~/.config/git/ignore` | Gruvbox delta as pager and for `git add -p`, difftastic aliases (`git dft`), histogram diffs, `zdiff3` conflicts, rerere, rebase-on-pull, global ignore file; machine-local overrides in `~/.gitconfig.local` |
| `nvim` | `~/.config/nvim/init.lua` | zero-plugin Gruvbox Dark Neovim config (Kitty truecolor + bare TTY `TERM=linux` fallback, `nvim -d` for `pacdiff`) |
| `lazygit` | `~/.config/lazygit/config.yml` | terminal git UI with `delta --dark --paging=never` diff renderer and Gruvbox borders |
| `btop` | `~/.config/btop/btop.conf` | resource monitor with `gruvbox_dark_v2` theme and transparent background |
| `fonts` | `~/.config/fontconfig/fonts.conf` | JetBrains Mono Nerd Font (mono), Inter (sans), Noto Serif, with emoji/CJK fallbacks |
| `environment` | `~/.config/environment.d/10-session.conf`, `~/.config/uwsm/env`, a `wayland-wm@.service` drop-in | Wayland/theme env vars, `PATH` and `SSH_AUTH_SOCK` for systemd user services and Hyprland under uwsm (`hyprland.lua` has a copy for a plain login) |
| `apps` | `~/.config/brave-flags.conf`, `code-flags.conf`, `kitty-here.desktop` | Wayland flags read by Arch's Brave and VS Code launchers; "Open in Kitty" for file managers |
| `bin` | `~/.local/bin/` | scripts below |
| `system` | `/etc/greetd`, `/etc/pam.d`, `/etc/tlp.d`, `/etc/systemd`, `/etc/udev`, `/etc/sysctl.d`, `/etc/default/earlyoom`, `/etc/xdg/reflector`, `/etc/pacman.d/hooks`, `/usr/local/bin` | copied, not stowed: [System config](#system-config-system) |

This repo is public. `.gitignore` blocks common secret files (`.env`, `.env.*`, `.envrc.local`,
`*.pem`, `*.key`, anything named `*secret*` / `*token*` / `*credentials*`) and local-only
overrides (`*.local.*`, `*-local.*`), while allowing `.env.example` and `.env.sample`.
Check before committing anything new.

### Git and SSH

`git/.gitconfig` ends with `[include] path = ~/.gitconfig.local`, so anything private stays out of this
public repo. That file is gitignored (`*.local.*`) and never stowed. To sign commits with an SSH key,
put this in `~/.gitconfig.local`:

```ini
[gpg]
	format = ssh
[user]
	signingkey = ~/.ssh/id_ed25519.pub
[commit]
	gpgsign = true
[gpg "ssh"]
	allowedSignersFile = ~/.config/git/allowed_signers
```

(`allowedSignersFile` lines look like `you@example.com ssh-ed25519 AAAA...`; create it yourself so
`git log --show-signature` can verify.) A work identity can go in `~/.gitconfig-work.local` with an
`[includeIf "gitdir:~/work/"]` block in `~/.gitconfig.local`.

`bootstrap.sh` installs `openssh` and runs `systemctl --user enable --now ssh-agent.service`. Arch's unit
listens on `$XDG_RUNTIME_DIR/ssh-agent.socket`, and `SSH_AUTH_SOCK` points there from both
`environment.d/10-session.conf` (systemd user services) and `hyprland.lua` (everything Hyprland
launches). `ssh-add -l` works right after login; with `AddKeysToAgent yes` a key is loaded the first
time you use it.

SSH config is deliberately **not** a stow package: stowing `.ssh` could symlink the whole `~/.ssh`
directory into this repo, and private keys would land in a public checkout. Instead `ssh/config.example`
is a non-secret template that `bootstrap.sh` copies to `~/.ssh/config` only if you don't already have
one (OpenSSH wants `~/.ssh` at `0700` and `config` at `0600`; the script sets both). It pulls in
`~/.ssh/config.d/*.local.conf`, which is where private hostnames, bastions and per-host keys belong.

Scripts in `bin/.local/bin/`:

| Script | Used by | Does |
|---|---|---|
| `sys-update` | you | safe system update: [Updating](#updating-sys-update) |
| `wallpaper-apply` | `SUPER + SHIFT + B` | restarts hyprpaper so it re-reads `hyprpaper.conf` |
| `wofi-toggle` | `SUPER + D` | opens the app launcher, or closes it if open |
| `scratch-term` | `SUPER + SHIFT + Return` | shows or hides the persistent terminal: kitty in the scratchpad, attached to the tmux session `main` |
| `dev-session` | you, tmux `prefix + f` | fzf project switcher: one tmux session per project |
| `wt` | you, agents | one git worktree per branch, next to the repo: [Coding agents](#coding-agents) |
| `agent-run` | you | runs a command with a memory cap: [Coding agents](#coding-agents) |
| `cliphist-menu` | `SUPER + V`, waybar clipboard module | `pick` copies a clipboard history entry, `delete` removes one, `wipe` clears everything after asking; cancelling with `Esc` changes nothing |
| `cliphist-store` | `wl-paste --watch`, from login | saves each copy to the clipboard history (last 200), except what a password manager marks as secret |
| `bar-menu` | login, kanshi, quick settings | builds waybar's config per screen size from `layouts.json`, starts/reloads waybar, runs the Taskbar options window |
| `bar-popup` | waybar clicks | opens an eww popup under the clicked bar module, closes it on outside click / `Esc` |
| `keybinds-menu` | `SUPER + /` | keybind overlay: reads every bind's description live from Hyprland |
| `session` | login, power menu, quick settings | saves open windows every 5 min and before logout/reboot/poweroff; offers to reopen them after login |
| `eww-ok` | widget scripts, `SUPER + SHIFT + Escape` | makes sure one responsive eww daemon runs (restarts a wedged one); `--reset` clears stuck overlays |
| `display-menu` | Displays popup (`SUPER + P`) | connected screens and the kanshi layouts that fit them; switch, reload, edit |
| `sysmon-menu` | waybar CPU/temp + popup | CPU, per-core, memory/zram, temperatures, fan, disks, busiest processes; graphs |
| `media-menu` | waybar now-playing + popup | any MPRIS player via playerctl: card, controls, seek, player picker |
| `updates-menu` | waybar update status + popup | cached update checks (hourly, in the background), desktop-critical flags, last update and health check |
| `quick-menu` | quick settings panel | panel state and toggles (wifi, do not disturb, keep awake, night light, mic, power saver); reuses the other menus' data |
| `battery-menu` | battery popup | both batteries (charge, health, cycles), charge limit, TLP power profile |
| `audio-menu` | volume popup | outputs/inputs, default device switching, per-app volume; follows PipeWire live while open |
| `volume-ctl` | volume and mute keys, waybar volume module, `audio-menu` | changes volume or mute and shows it in a notification that updates in place; volume up also unmutes |
| `wifi-menu` | wifi popup | lists networks, joins them (wofi password prompt for new secured ones), on/off, disconnect |
| `bluetooth-menu` | bluetooth popup | on/off, paired devices (connect, disconnect, forget), scanning and pairing, over BlueZ's D-Bus API |
| `power-menu` | `SUPER + SHIFT + P`, waybar power button | opens/closes the eww power menu and runs its actions |
| `wofi-power` | `power-menu` | plain wofi power menu, used when eww isn't installed |
| `hypr-dim.sh` | hypridle | dims the laptop screen to 20%, restores the previous level |
| `power-mode` | login, hypridle, popups | docked / plugged in / on battery, what each does, and starting hypridle with those times: [Power modes](#power-modes) |
| `modes-menu` | Power modes popup (from the battery popup) | shows and changes what each [power mode](#power-modes) does |

## How the desktop fits together

**At login** `hyprland.lua` starts: polkit agent, desktop portals, hyprpaper, hypridle, waybar,
swaync, the eww daemon, kanshi, `power-mode watch`, clipboard history (`wl-paste --watch cliphist-store`), and the post-update health
check. It also loads the Hyprspace plugin.

**Idle** (`hypridle.conf`), by [power mode](#power-modes). These are the defaults; the Power modes
popup changes them:

| After | Docked | Plugged in | On battery |
|---|---|---|---|
| 5 min | – | – | dim to 20% (restored on input) |
| 15 min | – | lock | lock |
| 30 min | lock | – | – |
| 35 min | screens off | – | – |
| 60 min | – | – | screen off |
| 120 min | – | – | suspend |

For 2 seconds after an idle lock, moving the mouse or pressing a key unlocks without the password
(`hyprlock --grace 2`). Every other lock goes through `loginctl lock-session` and needs the password
at once: `SUPER + Escape`, the power menu, and the lock before sleep. All the lock commands are
guarded, so you never get two lock screens.

**Power menu** (eww):

- `power-menu` opens it on the focused monitor and switches Hyprland into a `power` submap, so
  `L` / `S` / `E` / `R` / `P` / `Esc` work while it's open. Normal keybinds are off until it closes.
- Log out, reboot and power off need a second press. The first press sets the eww variable
  `confirm`, which turns the button red.
- To add more widgets, define windows in `eww/.config/eww/eww.yuck` and open them with
  `eww open <name>`.

**Taskbar options** (quick settings → **Taskbar options**, or `bar-menu settings`):

- A normal window (GTK4 + libadwaita, floated by a Hyprland window rule) listing every bar item,
  with a checkbox for whether it shows on **Small screens** (logical width under
  `small_max_width`, 2200 px: the laptop at 1.25×) or **Large screens** (the 2560 monitor). It
  opens on the size of the screen the cursor is on. Changes apply immediately.
- **Small screens** has two columns: **With others** (other screens are in use too) and **Alone**
  (it's the only screen in use: the laptop undocked, or docked with the monitor disabled). The line
  under the tabs says which one the laptop is using now. Alone copies With others until you first
  change it (`small_alone` in the layout files).
- **Reordering**: drag a row onto another (the line shows whether it lands above or below), or
  onto a section's name to put it at the end of that section. Order is shared by both screen
  sizes; only what's hidden differs. It's a real window rather than an eww popup because drag and
  drop doesn't work in eww's layer-shell popups.
- **Using items**: clicking a row does what clicking that item on the bar does (opens its menu,
  calendar, and so on), so hidden items are still reachable. The ⋮ button has the bar's right and
  middle clicks. The commands are read from `modules.jsonc`; waybar's own actions (workspace
  switching, the clock's calendar modes) only work on the bar.
- **How it works**: waybar can't hide its built-in modules at runtime, so `bar-menu` generates
  waybar's real config, `~/.cache/waybar/config.jsonc` (not in the repo), from the layout files
  and `modules.jsonc`. It gets one bar per screen size: small screens by output name, everything
  else (`"!eDP-1", "*"`) as large. A small screen that's the only one in `hyprctl monitors` gets
  the Alone list. It then reloads waybar.
- **When it rebuilds**: at login (`bar-menu start`, which also launches waybar), and whenever
  kanshi switches layouts (each profile runs `bar-menu apply`), so plugging in a screen gets the
  right bar.
- **Editing**:
  - `layouts.json` (in git) holds the defaults: bar settings, `small_max_width`, item order
    (`sections`) and hidden items per size (`hidden`).
  - The window saves your order and hidden items to `layouts.local.json` next to it, which is
    gitignored, so ticking boxes doesn't leave the repo with changes. It's written on your first
    change; until then the defaults apply. Bar settings always come from the defaults.
  - An item added to the defaults later still appears for you, after the item it follows in the
    defaults (and hidden wherever the defaults hide it). Items removed from the defaults are
    dropped. Delete `layouts.local.json` to go back to the defaults.
  - To add a bar item, define it in `modules.jsonc`, add it to a section in `layouts.json`,
    and give it a name, icon and click descriptions in `ITEMS` in `bin/.local/bin/bar-menu`.
  - Run `bar-menu apply` after editing by hand.

**Bar popups** (eww): clicking some waybar modules drops down a small menu under them.

- `bar-popup toggle <name>` opens the eww window `popup-<name>`, centred under the cursor, on
  the monitor that was clicked. A transparent full-screen `popup-backdrop` window closes it on
  any outside click, and Hyprland's `popup` submap closes it on `Esc`.
- If `~/.local/bin/<name>-menu` exists, it runs with `refresh` before the window shows (so data is
  never stale) and with `open` in the background afterwards (for slow things like a wifi scan).
- **Wi-Fi**: on/off, the current network with Disconnect, and nearby networks (one row per network
  at its strongest signal; hidden networks skipped). A secured and an open network with the same
  name get separate rows, and only the one a saved profile fits is marked saved. Click a row to join:
  - saved networks activate their profile (by UUID), so a look-alike with other security is never used
  - open networks connect straight away
  - new secured ones ask for the password with a hidden wofi prompt
  - enterprise (802.1X) networks point you to the connection editor
  - a failed join deletes the profile it created (by UUID, so never one you already had), and a
    wrong password isn't kept

  New networks are joined over NetworkManager's D-Bus API (libnm, via `python-gobject`), not
  `nmcli`, so the password never shows up in a process's arguments.
- **Bluetooth** (`bluetooth-menu`, over BlueZ's D-Bus API): on/off, paired devices with battery level
  when they report one, and nearby devices while scanning.
  - Click a paired device to connect or disconnect it. The bin asks before forgetting one.
  - The scan button looks for 30 s. The scan belongs to the process behind the open popup, and BlueZ
    ends it when that process goes away, so closing the popup always stops it. Devices without a name
    are only counted.
  - Click a nearby device to pair, trust and connect it. A phone's code has to be confirmed in wofi
    (`No` is the first choice), and a keyboard's code to type is shown in a notification.
  - Pairing registers an agent for that one device and doesn't ask to be the default one, so requests
    from other devices are refused here and still reach blueman's applet when it runs. The laptop never
    becomes discoverable: to pair from the other device's side, use `blueman-manager`.
  - Device names are chosen by strangers, so click handlers only carry an id.
- **Sound**:
  - output and input volume sliders with mute buttons
  - every usable output and input as a row (e.g. Speakers, and Headphones once plugged in); click
    one to make it the default
  - a per-app volume section while anything is playing
  - while it's open, `audio-menu open` follows `pactl subscribe`, so the sliders track the volume
    keys
  - the sliders call `pactl` directly and only act when dragged, never when the data refreshes
- **Battery**:
  - overall charge and what's happening ("charging", "on battery", "not charging (over 80%)"),
    with watts and time left or time to the limit
  - a card per battery (front/internal BAT0 and rear/removable BAT1) with charge, health
    (capacity vs. design), capacity in Wh, and cycle count
  - **Charge to 100%** / **Restore limit**
  - the TLP power profile: **Auto** follows the [power mode](#power-modes) (docked, plugged in,
    on battery), and the profile it has picked gets an outline; Performance, Balanced or Saver
    stay pinned until reboot
  - **Power modes** opens the popup that changes what each [mode](#power-modes) does
  - these buttons need root, so they close the popup and ask for your password with `pkexec`
  - the data refreshes every 3 seconds while it's open
- **Quick settings** (`SUPER + A` or the bar's settings icon), pinned to the right edge:
  - **Tiles**: Wi-Fi, Do not disturb, Keep awake, Night light, Microphone, Power saver. Tiles
    with an arrow open the matching detail popup.
  - **Keep awake** holds a `systemd-inhibit` idle lock, which hypridle respects. It stays on after
    the panel closes, until you turn it off.
  - **Night light** runs `hyprsunset` at 4000K. Bootstrap installs `hyprsunset`.
  - **Power saver** pins TLP's power-saver profile (password via `pkexec`); off goes back to Auto.
  - Below the tiles: volume and brightness sliders, and a battery line that opens the battery
    popup.
  - While it's open, the volume, battery and panel data stay live (`<menu> open popup-quick`).
- **Media** (now playing, left of the bar next to the workspaces; hidden when nothing plays):
  - works with any MPRIS player (Spotify, browser tabs, mpv, …) through `playerctl`
  - the card shows artwork, title, artist, album, the player, a seek bar, and shuffle / previous /
    play-pause / next / repeat (off → all → one). Shuffle and repeat are dimmed for players
    that don't support them.
  - when several players are open, chips pick which one the card controls
  - artwork from `file://` URLs is used directly; web artwork is cached in `~/.cache/media-art/`
    (up to 5 MB each, deleted after 30 days without use)
  - the bar module streams `playerctl --follow`, so it updates instantly. Its `playerctl` child
    exits with it, so waybar reloads don't leave processes behind.
- **System monitor** (`CPU% temp°` at the left of the bar's right side, updated every 3 s):
  - the module turns yellow when the CPU is busy (80%+) or warm (75°C+), and red when hot (88°C+).
    The thresholds are at the top of `sysmon-menu`.
  - the popup shows:
    - CPU % with per-core bars, frequency, load, and a 60-second graph
    - memory and zram swap, with a graph
    - CPU and SSD temperatures, and the fan (rpm, or "off (auto)")
    - `/` and `/home` usage (same maths as `df`)
    - the five busiest processes right now (% of one core, like `top`)
    - **Open task manager…** (`btop` if installed, else `top`)
  - everything is read from `/proc` and `/sys`. Sensors are found by hwmon name (`coretemp`,
    `nvme`, `thinkpad`), because the `hwmonN` numbers can change between boots.
- **Adding a popup**:
  1. Add a `popup-<name>` window to `eww.yuck`.
  2. Add `<name>` and its width to `POPUPS` / `WIDTH` in `bar-popup`.
  3. Optionally add a `<name>-menu` script.
  4. Point the waybar module's `on-click` at `bar-popup toggle <name>`.

**Keybind overlay** (`SUPER + /`, or the keyboard icon in quick settings):

- A full-screen list of every keybind, grouped. Close it with `Esc`, `SUPER + /` again, or a click.
- It's built live from `hyprctl binds`, so it can't drift from the config. Every bind in
  `hyprland.lua` goes through a small `bind(keys, action, "Group|what it does")` helper that sets
  Hyprland's bind description.
- Binds that share a description become one row (`SUPER + 1–9`, `SUPER + H J K L`).
- Submap keys (the ones that only work while a menu is open) are left out. Touchpad gestures
  aren't binds, so `keybinds-menu` lists them itself: keep its `GESTURES` in sync with
  `hl.gesture()`.
- **Adding a keybind**: use `bind(...)` with a `"Group|label"` description, and it shows up in the
  overlay automatically. A new group name gets its own section; add it to `GROUP_ORDER` in
  `keybinds-menu` to control where it goes.

**Window sessions** (`session`): reopen windows as they were after a restart.

- **Saving**: every 5 minutes, and right before log out / reboot / power off from either power
  menu or `sys-update`. It records:
  - each window's app, title, workspace, and floating size/position
  - for kitty, the folder its shell is in
  - which monitor each workspace is on

  Files go in `~/.local/state/session/`, one per Hyprland run (the last 5 kept), so logging in
  never overwrites the session you'd want back. An empty session is never saved. They hold window
  titles and folders, so only you can read them.
- **When windows come back on their own**: after a **restart or log out you start**, from the
  power menu or `sys-update`:
  - **Power menu**: the **Reopen windows at next login** toggle, which is on by default and
    remembered (`W` flips it, or run `session pref on|off`).
  - **`sys-update`**: asks "reopen your windows after the reboot? [Y/n]".
  - The restart leaves a marker (`~/.local/state/session/restore-next`), and at login
    `session login` restores automatically, with no prompt.
  - After a power off, or a crash, nothing reopens by itself. Use the restore icon in the
    quick settings header, or `session restore`.
- **Restoring**:
  1. Apps that are already open: moves their windows back to their saved workspaces, paired by
     title. They aren't started again, so windows they're missing are reported as not reopened.
     A kitty window is reused only if its shell is in the saved folder.
  2. Starts each other app once on its saved workspace, without stealing focus.
  3. Waits until each app's windows have all appeared and their titles have settled (VS Code
     shows a generic title until its folder loads), then pairs them to the saved windows by
     title and moves each to its workspace.
  4. Puts floating windows back at their size and position.
  5. Moves each workspace back to the monitor it was on, if that monitor is connected.
  6. Switches back to the workspaces that were showing.
- **What comes back**:
  - VS Code reopens its own windows.
  - Brave does too, if *Settings → On startup → Continue where you left off* is on.
  - kitty windows reopen in their folder, but programs that were running inside them don't.
  - One-off windows (the update terminal, task manager, nmtui, password prompts) and the
    persistent terminal (tmux keeps it, see below) are never restored: see `EXCLUDE` in `bin/.local/bin/session`. Neither are windows opened by a script
    (Python, node, a shell), because only the interpreter's name would be saved.
- `session list` shows what's saved.

**Persistent terminals** (`tmux`): for dev servers, test watchers, SSH and anything else that should
outlive its window.

- `SUPER + SHIFT + Return` (`scratch-term`) opens a floating kitty window in the scratchpad
  (`special:scratch`), attached to the tmux session `main`. Pressing it again hides or shows it. If
  you moved the window to another workspace, it focuses it there.
- tmux runs separately from kitty and Hyprland, so closing the window or restarting Hyprland leaves
  everything in it running, and the same key re-attaches. A reboot does end it.
- The window's class, `dev-scratch`, is in three places: `scratch-term`, the window rule in
  `hyprland.lua`, and `EXCLUDE` in `session`.
- `dev-session` switches projects, inside tmux (`prefix + f`) or from any terminal. It lists folders
  up to two levels deep in `~/src`, `~/projects` and `~/work`, plus `~/dotfiles` (change `ROOTS` at
  the top of the script). Folders inside a git repo aren't listed.
- Each project gets a session named after its folder (`api`, or `work/api` if another `api` is open).
  The first time:
  - a project with a `package.json` or `mise.toml` gets the windows `editor`, `server` and `shell`
  - one with a `.tmux-layout.sh` can set up its own. `dev-session` asks before running it, because
    it's code from the repo. It runs in the project folder with the session name as `$1`, e.g.
    `tmux new-window -t "$1:" -n tests "npm test -- --watch"`.
- After a Hyprland restart, new tmux windows get the new `WAYLAND_DISPLAY` and
  `HYPRLAND_INSTANCE_SIGNATURE`. Shells that were already running keep the old ones, so run
  `hyprctl` from a new window.

**Notifications and desktop portals** run as systemd user services. At login, `hyprland.lua`
imports the session environment into D-Bus and systemd, starts `swaync.service`, then restarts
`xdg-desktop-portal-hyprland.service` before `xdg-desktop-portal.service`. D-Bus uses the same
services for on-demand activation.

**If a widget gets stuck on screen**: `SUPER + SHIFT + Escape` restarts eww and resets the keyboard
(`eww-ok --reset`). The widget scripts also run `eww-ok` first, which replaces an eww daemon that
stops answering instead of hanging. When adding widgets: every `:onclick` / `:onchange` that calls
our scripts must end in `&` (or `(a; b) &`). eww waits for the command, and the scripts call back
into eww, so a foreground command can deadlock the daemon. That's how the power menu once got stuck.

**Session**: the greeter runs `/usr/local/bin/hyprland-login`, which starts Hyprland as a systemd user
service through [uwsm](https://github.com/Vladimir-csp/uwsm). If uwsm is missing or can't start it,
you get plain Hyprland instead. `F3` on the login screen also offers plain **Hyprland**.

- **Variables** live in `environment.d/10-session.conf`. `~/.config/uwsm/env` applies it again at
  login, because uwsm prefers the login shell's `PATH`. `hyprland.lua` sets its own copies only for a
  plain login, and a test keeps the two equal.
- **`hyprland.lua` must run `uwsm finalize`** at start. Hyprland doesn't export `WAYLAND_DISPLAY`
  itself when systemd started it, and without that uwsm ends the session after 30 seconds. A
  `hyprland.lua` that doesn't load has the same effect: use the plain login to fix it.
- **Log out** with the power menu or `uwsm stop`, not by exiting Hyprland.
- uwsm also starts the apps in `/etc/xdg/autostart`, which a plain login doesn't: here that's the
  Bluetooth tray applet and a location agent. To turn one off, copy its file to
  `~/.config/autostart/` and add `Hidden=true`.

**PATH**: a plain login starts Hyprland without your shell's `PATH`, so `hyprland.lua` adds
`~/.local/bin` itself. Everything Hyprland launches (binds, waybar actions) can call the scripts by name.

**Wallpaper**: `~/Pictures/wallpapers/current.jpg` on every monitor (`hyprpaper.conf`, also the
lock screen background). Replace the file, then press `SUPER + SHIFT + B`.

**Monitors**: kanshi switches layouts (profiles) when displays are plugged in or out. It applies
the **first** profile whose outputs match what's connected.

- **Profiles**:
  - `undocked`: laptop alone
  - `office`: DP-5 + laptop, the default when docked
  - `office-external`: monitor only, laptop screen off (e.g. lid closed)
  - `office-laptop`: laptop only, monitor off
- **Switching**: the docked variants only apply when you switch to them, with the **Displays**
  popup (`SUPER + P`, or the tile in quick settings) or `kanshictl switch <profile>`.
- **Labels**: a `# label: Name` comment above a profile is the name the popup shows.
- **Adding a layout**: get output names with `hyprctl monitors`, edit `kanshi/.config/kanshi/config`,
  then `kanshictl reload` (or **Reload** in the popup). The popup offers every profile whose
  outputs are exactly the connected ones.
- **Caveats**: kanshi can't mirror screens. When a screen is turned off, Hyprland moves its
  workspaces to the remaining screen, and they don't move back automatically.

**Window rules**: picture-in-picture, pavucontrol, blueman and nm-connection-editor float; file
managers open at 1200x800; kitty is slightly transparent; Brave is always opaque and unblurred.

**Brave / VS Code** run natively on Wayland via `~/.config/brave-flags.conf` and
`~/.config/code-flags.conf` (one flag per line). Restart the app after editing.

### Power modes

`power-mode` sorts the laptop into one of three modes. It reads only sysfs, so the same rules also
work for the root side, which runs without a desktop:

- **Docked**: on AC with an external screen connected, whatever the kanshi layout (even
  **Monitor only** with the lid closed).
- **Plugged in**: on AC, laptop screen only.
- **On battery**.

The defaults:

| | Docked | Plugged in | On battery |
|---|---|---|---|
| TLP profile | performance | balanced | power-saver |
| Idle | lock at 30 min, screens off at 35 | lock at 15 | dim, lock, screen off, suspend (above) |
| Blur and animations | on | on | off |
| Laptop brightness | as you set it | as you set it | capped at 50%, given back when AC returns |

**To change them**: battery icon → **Power modes** (or `bar-popup open modes`), with a tab per mode.
The outlined tab is the mode you're in now.

- Idle times, effects and the brightness limit apply within about 3 seconds. Only what differs from
  the defaults is saved, in `~/.config/hypr/power-modes.local.json` (gitignored). **Reset this mode
  to defaults** drops a mode's changes. `power-mode set MODE KEY VALUE` does the same from a
  terminal, and takes values between the popup's steps.
- The power profile asks for your password: `power-mode-tlp set` keeps it in
  `/etc/power-mode-tlp.conf`, which only root can write. The buttons are off until
  `system-setup.sh` has installed a `power-mode-tlp` that can do this.
- The defaults are `DEFAULTS` in `power-mode`, plus the same idle times in `hypridle.conf` (a test
  compares them) and the profiles in `power-mode-tlp`.

- **TLP** needs root, so `power-mode-tlp` (in `/usr/local/bin`, from `system/`) sets it.
  `power-mode-tlp.service` runs it at boot and after resume, and a udev rule
  (`90-power-mode.rules`) starts it whenever AC or a screen is plugged in or out. It waits 2 seconds
  for a dock's burst of events to settle. Each `tlp <profile>` puts TLP in manual mode, so TLP's own
  AC/battery switch stays out of the way. Until `system-setup.sh` has installed it, TLP switches
  between its AC and battery settings by itself, as before.
- **The desktop side** is `power-mode watch`, started at login. It checks every 3 seconds. When
  the mode or its settings change it calls `power_effects()` in `hyprland.lua` through
  `hyprctl eval`, and caps or gives back the brightness. The brightness only comes back if it's
  still at the cap, so a level you picked on battery stays. It notes the effects in
  `$XDG_RUNTIME_DIR/power-mode-effects`, which `hyprland.lua` reads on every load, so
  `hyprctl reload` gets them right.
- **hypridle** is started by `power-mode idle`. With the default times it runs `hypridle.conf` as it
  is. Otherwise it runs `~/.cache/power-mode/hypridle.conf`: the general section of
  `hypridle.conf` with listeners for your times. `power-mode watch` restarts it when a time changes.
- Each listener asks `power-mode is <mode>...` in its `condition_cmd` when its timeout is reached.
  It also covers the modes whose own time has already passed, so undocking while idle still locks
  at the next lock time of any mode.
- **Pinning**: the battery popup's Perf / Balanced / Saver (or the quick settings **Power saver**
  tile) pin a profile until reboot. **Auto** follows the mode again. Only the TLP profile is
  pinned: idle, effects and brightness still follow the mode.
- Run `power-mode` to see the mode, and `power-mode-tlp mode` for the one the root side sees (they
  use the same rules, kept in step by hand). The panel only does 60 Hz, so the refresh rate
  doesn't change. Hyprland's variable refresh (`misc.vfr`, on by default) already skips frames
  when nothing moves.

## Shell

Lightweight zsh without oh-my-zsh: daily-cached `compinit`, essential `git` aliases,
system-installed autosuggestions and syntax highlighting, fzf, zoxide, and a starship prompt.
`~/.zshenv` adds `~/.local/bin`, the mise shims and pnpm's global binaries to `PATH` and sets
`VISUAL`/`EDITOR` (`code --wait` in a local graphical session, otherwise nvim/vim/nano on a TTY or
over SSH).

**Agents and scripts** get plain commands. Claude Code and Codex source `~/.zshrc` from a
non-interactive shell and copy its aliases, so the aliases (including `cd` as zoxide's `z`) and
`mise activate` are only set at a real prompt. Without a terminal, `VISUAL`/`EDITOR` is
`~/.local/bin/tty-editor`, which leaves the file unchanged instead of blocking on a VS Code window.
It decides when it runs, so a VS Code or other GUI app that inherits it still gets a real editor
in its terminals.

- **mise** (`~/.config/mise/config.toml`) manages Node (`lts` by default), `pnpm` (`latest`),
  and any per-repo runtimes pinned in `mise.toml`, `.tool-versions`, `.nvmrc`, `.node-version`,
  or `.python-version`. Leaving a project restores the global defaults. Both `auto_install` and
  `not_found_auto_install` are off so `cd` never triggers surprise downloads; run `mise install`
  in a project to install a missing version.
  At a prompt `mise activate` puts the real tools on `PATH`; everything else (Hyprland apps, systemd
  user services, agents, `zsh -c`) uses the shims in `~/.local/share/mise/shims`, which pick the
  version from the current folder.
- **`PNPM_HOME`** (`~/.local/share/pnpm`) and its `bin` stay on `PATH` for `pnpm add -g` binaries.
- **uv** handles Python project environments (`uv venv`, `uv sync`, `uv run`) and isolated Python
  CLIs (`uv tool install ...`, whose shims live in `~/.local/bin`), keeping Arch's `/usr/bin/python3`
  untouched for the `bin/.local/bin/*` desktop helpers.
- **direnv** (`direnv hook zsh`) loads per-project `.envrc` files once opted in with
  `direnv allow` (e.g., loading `.env` / `.envrc.local` or activating a project virtualenv) and
  unloads them on leaving the directory.
- **Dev CLI suite** (`./scripts/dev-setup.sh`, opt-in): installs `neovim`, `lazygit`, `github-cli`
  (`gh`), `btop`, `xh`, `go-yq` (`yq`), `shellcheck`, `tokei`, `hyperfine`, `atuin` and the
  [tools for coding agents](#coding-agents), then stows their configs.
- **atuin** takes over `Ctrl + R` when it's installed; otherwise fzf keeps it. It records the folder
  and exit code of each command in `~/.atuin` and sends nothing anywhere. Its built-in filter skips
  commands containing common token formats (AWS, GitHub, Slack, Stripe), but not every secret: start
  a command with a space to keep it out. Run `atuin import zsh` once to bring in existing history.
- Aliases and fzf keys are in the [cheat sheet](CHEATSHEET.md#shell).

## Containers and local services

Run this from your regular login session after updating Arch through `sys-update`:

```bash
stow -t "$HOME" podman
./scripts/dev-containers-setup.sh
```

Setup uses sudo for missing packages and missing local subordinate UID or GID ranges. It uses
the existing pacman sync database and enables the user unit `podman.socket` for on-demand API
access. If Podman was already running when the ranges were added, reboot to refresh its rootless
namespace. The Stow package sets the host timezone, a limit of 2,048 processes per container,
file-backed events, and `pasta` for rootless networking.

Run Podman and Compose as your regular user. Zsh sets `DOCKER_HOST` for clients launched from it
when the socket exists and the variable is unset or empty. Open a new shell after setup. Check
rootless mode and the socket with:

```bash
podman info --format '{{.Host.Security.Rootless}}'
curl --unix-socket "$XDG_RUNTIME_DIR/podman/podman.sock" http://localhost/_ping
```

Publish local service ports on `127.0.0.1` so other devices on Wi-Fi cannot reach them. Give
database and search containers an explicit memory cap, starting at 2 GiB per service to leave
room for the desktop and builds. Use `--memory=2g` with `podman run`:

```bash
podman run --rm --publish 127.0.0.1:6379:6379 --memory=2g docker.io/library/redis:7
```

The same limits in a project's `compose.yaml`:

```yaml
services:
  redis:
    image: docker.io/library/redis:7
    ports:
      - "127.0.0.1:6379:6379"
    deploy:
      resources:
        limits:
          memory: 2g
```

Run `podman-compose up -d` from the project directory. Before switching to battery, check
`podman ps` and run `podman-compose stop` in projects you can pause. Run `podman-compose down`
to remove a project's containers and networks while keeping its named data volumes.

Use the Distrobox manifest for projects that need Ubuntu packages:

```bash
distrobox assemble create --file ~/.config/distrobox/distrobox.ini
distrobox enter ubuntu-24
```

The box uses `~/boxes/ubuntu-24` as its home for dotfiles, and Distrobox still mounts your host
home. [Distrobox custom home documentation](https://distrobox.it/usage/distrobox-create/#extra)

Use `distrobox stop ubuntu-24` and then `distrobox rm ubuntu-24` to remove the box. The home
under `~/boxes` is kept on disk.

`sys-update` reminds you to check container storage with `podman system df`. Use
`podman image prune --filter "until=168h"` to remove dangling images older than a week.
`podman system prune --filter "until=168h"` also clears unused resources such as stopped
containers, which can include a stopped Distrobox. Review the confirmation before proceeding.

## Coding agents

`./scripts/dev-setup.sh` installs what agents use: `bubblewrap` and `socat` (Claude Code's sandbox),
`just`, `ast-grep`, `gitleaks`, `git-absorb`, `actionlint` and `shfmt`. In this repo, `just` lists the
common commands.

**Parallel work** (`wt`): `wt add feat/x` makes a worktree in `../<repo>-feat-x` and prints its path,
`wt` lists them, and `wt rm feat/x` removes one but keeps the branch. `dev-session` names sessions
after folders, so `dev-session "$(wt add feat/x)"` opens it in its own tmux session.

**Memory cap** (`agent-run`): `agent-run claude` limits the agent and everything it starts to 12 GiB of
RAM and 2 GiB of swap, with half the usual CPU share when the CPU is busy. Over the cap, the kernel
kills a process inside it, usually the runaway compiler, and the agent carries on. That should happen
well before earlyoom has to act on the whole system. Use `--mem 6G` for another size.

**Claude Code settings**: `claude/settings.example.json` is a starting point to merge by hand into
`~/.claude/settings.json`. It isn't stowed, because Claude Code writes to that file itself. Add its
entries to the lists you already have.

- `permissions.deny` stops Claude's own file tools, and shell commands it recognises such as `cat`,
  from reading SSH and GPG keys, saved window sessions and `.env` files. It also stops edits to them.
- Deny rules alone **don't** stop a script that opens the file itself, or a command that never names
  it (`grep -r`). The sandbox does: it applies the same rules to every process a command starts. It
  also limits writes to the project folder and asks about new network hosts.
- `failIfUnavailable` makes Claude Code refuse to start if the sandbox can't, instead of quietly
  running without it. The `ask` rule prompts when Claude wants to rerun a command outside the sandbox.
- Not covered: hooks and MCP servers, commands you approve outside the sandbox, secrets in environment
  variables, other credentials (npm, `gh`), and `.env` names not on the list (`.env.staging`). The
  docs say the sandbox [isn't a security boundary](https://code.claude.com/docs/en/sandboxing): use a
  container or VM for code you don't trust.

## Updating: `sys-update`

Run `sys-update` instead of `paru -Syu`. It exists because Hyprland updates can change the config
format: one update left the session on a default config. It walks through:

1. **Pre-flight**: refuses to run as root; warns on battery; needs 5G free and network; shows Arch
   news (read anything about manual intervention); lists pending updates and calls out
   desktop-critical ones (Hyprland stack, waybar, kernels, mesa, grub, greetd, …).
2. **Snapshot**: backs up `/boot`, takes a [system snapshot](#system-snapshots), and writes the
   exact rollback commands to `~/.local/state/sys-update/last-snapshot.txt`. If it can't take one,
   it says why and carries on.
3. **Update**: `paru -Syu` (repo + AUR, interactive), then `flatpak update`. Each Arch update
   saves its own package snapshots and rollback metadata.
4. **Verify before reboot**:
   - `hyprland.lua` is checked with the **new** Hyprland (`Hyprland --verify-config`).
   - `hypridle.conf` and `hyprpaper.conf` are checked with the installed daemons.
   - `/etc/greetd/config.toml` must parse, and the commands it starts must be installed. A dry run
     checks that uwsm can start Hyprland.
   - Every installed kernel has a matching `/boot/vmlinuz-*` and a newer initramfs.
   - Hyprspace is rebuilt if Hyprland's ABI changed, using ccache when installed.
   - You're warned if grub was updated (Arch doesn't reinstall it), and about `.pacnew` files.
5. If anything **failed**, it says don't reboot, prints the snapshot rollback steps, and points to
   `~/.local/state/sys-update/rollback.sh` when previous package archives are available.
   The script covers all changed Arch packages with cached archives and warns about any
   missing archives or newly installed packages that need separate review.
6. Otherwise it offers to **reboot**. At the next login it **health-checks the session**
   automatically and sends a notification.

The health check (`sys-update check`, runnable any time) confirms:

- `hyprland.lua` is valid, Hyprland reports no errors and is running the version on disk, and
  **your** keybinds are loaded (not a fallback config). A `git pull` can leave Hyprland on the old
  config with a red "cannot open hyprland.lua" banner: `hyprctl reload config-only` fixes that, and
  [a git hook](#validate-the-checkout-offline) does it for you.
- Hyprspace is loaded.
- waybar, swaync, hypridle, hyprpaper, kanshi, the portal and clipboard history are running.
- The running kernel matches the installed modules, and no system or user services have failed.
- Network and audio work. A muted output adds a warning; having only the dummy output is a problem.
- The battery charge limits and zram swap are active.
- `earlyoom.service` is active. An inactive service adds a warning.
- No LVM snapshot is 70% full or more. In a terminal, it also offers to remove pre-update snapshots
  that are no longer needed.

**In the bar**: an update icon with a number appears when updates are waiting.

- **Colours**: yellow means updates are available. Orange means some are desktop-critical
  (`sys-update watchlist`). Red means the last health check failed, or a reboot is needed to
  finish an update. The icon is hidden when there's nothing to report.
- **Clicking it** shows:
  - when you last updated (from `/var/log/pacman.log`)
  - the last health check result, with a **Run** button
  - every pending package, critical ones first
  - **Update with sys-update…**, which opens it in a terminal
- **How it checks**: `checkupdates` + `paru -Qua`, at most hourly, in the background, cached in
  `~/.cache/updates-menu.json`. `sys-update` saves each run's result (`last-check.json`, etc.) and
  tells the widget to recheck.

| Command | Does |
|---|---|
| `sys-update` | the full flow above |
| `sys-update verify` | only the pre-reboot checks (e.g. after editing `hyprland.lua`) |
| `sys-update check` | only the session health check |
| `sys-update snapshot` | only the `/boot` backup and system snapshot |
| `sys-update snapshot clean` | remove pre-update snapshots once a healthy boot has made them unnecessary (`--force` for the rest too) |
| `sys-update watchlist` | the desktop-critical packages it flags |

Logs, version snapshots and the rollback commands live in `~/.local/state/sys-update/`.

### System snapshots

`rollback.sh` only downgrades packages, which can fail if their dependencies changed too. A snapshot
returns all of `/` (packages, `/etc`, `/var`) to the moment before the update. `/home` isn't included.

- **LVM** is the default: a snapshot of `volgroup0/lv_root` named `snap_pre_YYYYMMDD_HHMM`, with
  10G for changes. It needs 15G unallocated in the volume group (`sudo vgs volgroup0`, the `VFree`
  column).
- **Timeshift** is used instead when LVM can't and Timeshift is set up in RSYNC mode.
- **`/boot`** is a separate partition that LVM snapshots don't cover, so `/usr/local/bin/boot-backup`
  copies it to `/var/backups/boot-pre-update/` first. The snapshot then contains the `/boot` that
  belongs to it.

A snapshot stores the old version of everything that changes on `/`, and **becomes useless when it's
full**. `sys-update check` warns from 70%. Remove it once the update has proved itself:
`sys-update snapshot clean` only offers snapshots taken before a boot that passed its health check.
`sys-update` holds at most two and never deletes one for you, except when the update turned out to
change nothing.

#### Making room for snapshots

If `sys-update` says there isn't enough unallocated space, pick one:

**Shrink `/home` once** (30G is enough for two snapshots). It can't be mounted while shrinking, so
back it up, boot an Arch live USB, and run as root:

```bash
cryptsetup open /dev/nvme0n1p3 cryptlvm
vgchange -ay volgroup0
lvreduce --resizefs -L -30G volgroup0/lv_home   # minus 30G: shrinks the filesystem, then the volume
vgs volgroup0                                   # VFree should now be 30G
reboot
```

**Or use Timeshift**, without touching partitions: `paru -S timeshift`, run `timeshift-launcher`,
choose **RSYNC** and the `lv_home` device, and leave home directories excluded. `sys-update` takes a
snapshot with it before each update. Don't add `timeshift-autosnap`, which would take a second one.

## System config (`system/`)

`system/` holds files for `/etc` and `/usr/local` that `system-setup.sh` **copies** into place rather than
stowing. `/home` is a separate volume, and some of these are read at boot before it's mounted,
so a symlink into this repo would point at nothing. The copies are also owned by root, so a
program running as your user can't change them. After editing one, commit it and re-run
`./scripts/system-setup.sh`. The first time it would replace a different file, such as the stock
config from a package, it keeps that file next to the new one as `*.orig`.

It shows a diff of everything that would change and asks once before copying. Only files tracked
by git are copied, and it refuses to run while `system/` has uncommitted changes. `--force` allows
those for tracked files, but never copies untracked ones. `--dry-run` only shows the diffs, without
sudo. Deleting a file from `system/` doesn't remove its copy in `/`.

- **Login screen** (`greetd/config.toml`): tuigreet on VT 1. It remembers the last user and
  launches `hyprland-login` (in `/usr/local/bin`): [Session](#how-the-desktop-fits-together).
- **Power modes** (`usr/local/bin/power-mode-tlp`, `systemd/system/power-mode-tlp.service`,
  `udev/rules.d/90-power-mode.rules`): picks TLP's profile for docked, plugged in or on battery.
  See [Power modes](#power-modes).
- **TLP** (`tlp.d/10-battery-care.conf`): power saving, and both batteries charge only between
  75% and 80% to slow wear. For a full charge before a trip, use **Charge to 100%** in the
  battery popup, or run `sudo tlp fullcharge BAT0 && sudo tlp fullcharge BAT1`. Plain
  `tlp fullcharge` only does BAT0, the small front battery. The limits come back on the next
  boot, or with the popup's **Restore limit**.
- **zram** (`systemd/zram-generator.conf`, `sysctl.d/99-vm-zram-parameters.conf`): compressed
  swap in RAM, half of RAM up to 8 GiB. There's no disk swap on this machine.
- **earlyoom** (`default/earlyoom`): sends SIGTERM when available RAM and free swap fall below
  5% and 10%, respectively, with SIGKILL thresholds at half those values. It favors terminating
  compilers, browsers and Node processes and tries to spare the compositor, login services and
  terminal. Check activity with `systemctl is-active earlyoom.service` and see recent reports
  with `journalctl -u earlyoom -n 20`. After changing and copying the config, restart the service
  with `sudo systemctl restart earlyoom.service` to load it.
- **Reflector** (`xdg/reflector/reflector.conf`): `reflector.timer` refreshes
  `/etc/pacman.d/mirrorlist` weekly. It ranks up to 15 recently synced US and Canadian HTTPS
  mirrors by download rate and considers mirrors synced within the last 12 hours. Check the next
  run with `systemctl list-timers reflector.timer`.
- **Keyring unlock** (`pam.d/greetd`): the stock greetd PAM file plus two `optional`
  `pam_gnome_keyring.so` lines, so logging in unlocks GNOME Keyring's `login` keyring and Brave
  doesn't ask for your password. Both lines are optional, so a failure there can't block login.
  This only works if the keyring's password is your login password.
- **`/boot` backup** (`pacman.d/hooks/05-boot-backup.hook`, `/usr/local/bin/boot-backup`): copies
  `/boot` to `/var/backups/boot-pre-update/` before pacman changes a kernel, microcode or anything
  that rebuilds the initramfs, including with plain `pacman`. It must sort before mkinitcpio's
  `60-mkinitcpio-remove.hook`, which deletes the old kernel from `/boot` before the update starts. If
  `/boot` isn't mounted or is incomplete, the previous backup is kept. A failed backup doesn't stop
  pacman.
- **paccache.timer**: trims the pacman package cache weekly, keeping the last 3 versions.
- **fwupd**: BIOS / Thunderbolt firmware from Lenovo via LVFS. Check with
  `fwupdmgr refresh && fwupdmgr get-updates`, and apply with `fwupdmgr update`. BIOS updates
  need the EFI partition (`nvme0n1p1`) mounted.

## Native builds

`./scripts/system-setup.sh` installs `ccache` and `mold`. `./scripts/stow.sh` links the user
configs for `ccache` and `makepkg`. The compiler cache uses compression and is capped at 5 GB.
`makepkg` uses ccache for eligible C/C++ compilation and defaults to `MAKEFLAGS="-j$(nproc)"`.
`sys-update` adds `/usr/lib/ccache/bin` to the Hyprspace build's `PATH` when ccache is installed.
Run `ccache -s` after repeated builds to see cache hits.

Select `mold` per project with `-fuse-ld=mold` in the C or C++ link flags. For Rust projects
using the system C compiler driver to link, set `rustflags = ["-C", "link-arg=-fuse-ld=mold"]`
under `[target.x86_64-unknown-linux-gnu]` in the project's `.cargo/config.toml`.

On battery or in TLP's **Saver** profile, stick to four jobs to reduce heat on the T480.
Use `MAKEFLAGS=-j4 make` or `CARGO_BUILD_JOBS=4 cargo build`. For AUR builds, temporarily set
`MAKEFLAGS="-j4"` in `~/.config/pacman/makepkg.conf` and restore the default after the build.

## Hyprspace (workspace overview plugin)

`hyprland.lua` loads [Hyprspace](https://github.com/KZDKM/Hyprspace) from
`~/.local/lib/hyprland/Hyprspace.so`. The compiled plugin is **not** in this repo, and a plugin
only loads into the exact Hyprland build it was compiled against. When it's missing or out of
date, nothing crashes: the overview just won't open.

**`sys-update` handles this**: after any Hyprland update it rebuilds the plugin from
`~/src/Hyprspace` (cloning it the first time). It records what it was built for in
`~/.local/lib/hyprland/Hyprspace.abi`. To do it by hand, run `sys-update verify`, or:

```bash
git clone https://github.com/KZDKM/Hyprspace ~/src/Hyprspace   # first time only
cd ~/src/Hyprspace && git pull && make all
# copy then rename: overwriting the .so in place can crash the running Hyprland
cp Hyprspace.so ~/.local/lib/hyprland/Hyprspace.so.new
mv ~/.local/lib/hyprland/Hyprspace.so.new ~/.local/lib/hyprland/Hyprspace.so
```

Then log out and back in. If the build fails, Hyprspace doesn't support that Hyprland yet. Check
the note at the top of its README.

The 3-finger swipes go through `hl.gesture` rather than the plugin's own gesture support
(`disableGestures = true`), because the plugin's built-in swipe never fired on this setup.
Hyprland's plugin manager (`hyprpm`) is an alternative to building by hand. If you switch, remove
the `hl.plugin.load(...)` line and follow the
[Hyprland wiki](https://wiki.hypr.land/Plugins/Using-Plugins/).

## When things break

**Hyprland starts but looks default / keybinds don't work**: the config failed to load.

- Open a terminal with `SUPER + Return`. If that doesn't work, Hyprland's default terminal bind
  is usually `SUPER + Q`.
- Run `sys-update check`. `hyprctl configerrors` alone can miss errors, because any later
  `hyprctl dispatch` (opening a bar popup, for example) empties its list. Run
  `hyprctl reload config-only` right before it to get them back.
- Check the config against the installed Hyprland: `Hyprland --verify-config -c ~/.config/hypr/hyprland.lua`.
  Lines about `plugin.overview` keys are expected in verify mode.
- Hyprland's own log: `$XDG_RUNTIME_DIR/hypr/*/hyprland.log`.

**Hyprland won't start at all**:

1. Switch to a text console with `Ctrl + Alt + F2` and log in.
2. Roll back the last update with `sh ~/.local/state/sys-update/rollback.sh`, or pick
   older versions from `/var/cache/pacman/pkg/` with `sudo pacman -U`. If that fails or isn't
   enough, [roll back the whole system](#roll-back-the-whole-system).
3. Back on `Ctrl + Alt + F1`, log in again.

**The system won't boot**: in the GRUB menu, open *Advanced options* and pick the other kernel.
Both `linux` and `linux-lts` are installed so one can stand in for the other. If neither boots,
[roll back from a live USB](#roll-back-the-whole-system).

**Broke a config file**: everything here is in git. Run `git -C ~/dotfiles diff`, then
`git -C ~/dotfiles checkout -- <file>`.

### Roll back the whole system

This returns `/` and `/boot` to the moment before the update. Anything changed on `/` since then is
lost. `/home` isn't touched.

1. Switch to a text console with `Ctrl + Alt + F2` and log in.
2. Run `cat ~/.local/state/sys-update/last-snapshot.txt`. It has the commands below with the real
   names filled in. If it says there's no snapshot, use `rollback.sh` instead. If it describes a
   Timeshift snapshot, follow its commands and skip the rest of this section.
3. Run these one at a time, and **stop if one fails**. Nothing on `/` changes before `lvconvert`.

   ```bash
   SNAP=snap_pre_YYYYMMDD_HHMM          # from last-snapshot.txt, or: sudo lvs
   sudo mount -o ro /dev/volgroup0/$SNAP /mnt
   sudo rsync -aHAXx --delete --exclude=/lost+found /mnt/var/backups/boot-pre-update/ /boot/
   sudo umount /mnt
   sudo lvconvert --merge volgroup0/$SNAP
   sudo reboot
   ```

   - `/boot` is restored from **inside the snapshot**: that copy always matches it, while the one in
     the running system may have been replaced by a later update. The kernels in `/boot` must match the
     modules in `/`, so don't skip it.
   - `lvconvert` says the merge is delayed until the next activation. That's the reboot. The merge
     runs in the background while you use the system, and the snapshot disappears when it's done.
   - If you ran `grub-install` after the update, run it again right after the `rsync`. Otherwise
     GRUB's modules in `/boot` won't match the part on the EFI partition.
4. Log in and run `sys-update verify`. It rebuilds Hyprspace, which lives in `/home`, for the older
   Hyprland.

**If it doesn't boot at all**, or the console is too broken for these commands, start an Arch live
USB and run as root:

```bash
cryptsetup open /dev/nvme0n1p3 cryptlvm
vgchange -ay volgroup0
lvs                                  # find the snapshot's name
SNAP=snap_pre_YYYYMMDD_HHMM
mkdir -p /mnt/snap /mnt/boot
mount -o ro /dev/volgroup0/$SNAP /mnt/snap
mount /dev/nvme0n1p2 /mnt/boot
rsync -aHAXx --delete --exclude=/lost+found /mnt/snap/var/backups/boot-pre-update/ /mnt/boot/
umount /mnt/snap /mnt/boot
lvconvert --merge volgroup0/$SNAP    # wait for it to finish
reboot
```

## Hardware notes

### Bluetooth

`bootstrap.sh` enables `bluetooth.service`. Without an adapter systemd skips it, which is harmless.
With one, it starts at boot and powers the adapter on. Many T480 Wi-Fi cards include Bluetooth as a
USB device: `rfkill list bluetooth` shows `hci0` if there's an adapter, and whether it's blocked.
Pair devices from the Bluetooth popup in the bar, or with `blueman-manager` (right click).

The popup's switch sets BlueZ's `Powered`, which needs no root, and leaves rfkill alone except to lift a
block when you turn Bluetooth on. Off lasts until the next restart: BlueZ powers adapters on when it
starts (`AutoEnable`, its default). An rfkill block is different: systemd's saved state is masked here
and TLP isn't set to switch radios, but ThinkPad firmware can remember its own Bluetooth switch. The
popup then says "blocked".

### Corsair M65 Pro RGB: wheel click (middle click) does nothing

Found 2026-11-30. Middle click works on the TrackPoint, but not on the Corsair (USB `1b1c:1b2e`).

**What was checked:**

- The kernel sees the mouse as a normal mouse (`ID_INPUT_MOUSE=1`, not a joystick, even though it
  also gets a `js0` handler). It advertises 32 buttons, codes 272–303, which includes middle (274).
  Check with:
  `awk 'BEGIN{RS=""} /Corsair/' /proc/bus/input/devices`.
- With a logger on **every** button code from 274 to 303 (below), clicking the Corsair's wheel
  logged **nothing**. The same logger caught the TrackPoint's middle button straight away.
- So the mouse sends no button event at all for the wheel click. No Hyprland or libinput setting
  can remap it, because nothing arrives.

**Likely causes** (not yet confirmed):

1. **The mouse's onboard profile.** The M65 stores button mappings in the mouse itself. If iCUE
   ever remapped the wheel click (to DPI switching, a macro, or "disabled"), that follows the
   mouse to every computer. A hint: clicking the wheel changes pointer speed or the DPI light.
2. **A worn switch.** If the click feels mushy, or doesn't work on another computer either, it's
   the hardware.

**Fixes to try:**

- **ckb-next** (open-source Corsair tool, in Arch's main repos): `sudo pacman -S ckb-next`, then
  run `ckb-next`. It can show the mouse's button bindings and set the wheel click back to middle
  click, or reset the profile. Its daemon needs to be running:
  `sudo systemctl enable --now ckb-next-daemon`.
- Or reset the onboard profile with iCUE on a Windows/Mac machine.

**How to see which button a mouse actually sends** (reusable for any mouse). This adds temporary
loggers that don't block clicks; `hyprctl reload` removes them:

```bash
: > /tmp/buttons.log
hyprctl dispatch 'function() for c = 272, 303 do hl.bind("mouse:" .. c, hl.dsp.exec_cmd("echo \"$(date +%T) button " .. c .. "\" >> /tmp/buttons.log"), { non_consuming = true }) end end'
# click the buttons you want to identify, then:
cat /tmp/buttons.log
hyprctl reload
```

Codes: 272 left, 273 right, 274 middle, 275/276 side (back/forward). If a button logs a code,
Hyprland can bind it (`hl.bind("mouse:<code>", ...)`). If it logs nothing, the device isn't
sending it.
