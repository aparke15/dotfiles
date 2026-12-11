# Spec 05: Memory, Build & Mirror Guardrails (`systemd-oomd`, `ccache`/`mold`, `reflector`)

## Goal & Motivation

Prevent desktop freezes during heavy developer workloads on the ThinkPad T480 (31 GiB RAM + 8 GiB compressed zram swap, no disk swap), speed up C++/Rust/Hyprspace rebuilds, and keep Arch mirror latency fast automatically.

## Current State

- `system/etc/systemd/zram-generator.conf` configures 8 GiB zstd zram swap with no disk swap.
- `system/etc/sysctl.d/99-vm-zram-parameters.conf` sets `vm.swappiness = 180` and aggressive zram tuning.
- No userspace OOM daemon (`systemd-oomd` or `earlyoom`) is enabled — if a runaway Webpack/Rust/TypeScript/container process fills RAM + zram, the desktop can thrash/freeze for minutes before the kernel OOM killer triggers.
- `bin/.local/bin/sys-update:182` compiles `Hyprspace` from scratch (`make -C ~/src/Hyprspace all`) on every Hyprland ABI bump without `ccache`.
- Mirror list freshness is manual; `pacman` downloads can slow down or hit stale mirrors over time.

## Proposed Design

### 1. Desktop Freeze Protection (`earlyoom` or `systemd-oomd`)

Choose **one** (recommended: **`earlyoom`** for immediate simplicity + desktop notifications, OR **`systemd-oomd`** for cgroup-aware per-app/per-slice killing):

- **Option A — `earlyoom` (recommended for single-user Hyprland laptops without full systemd-scoped app slices):**
  - Package: `earlyoom` (Arch `extra`).
  - Config in `system/etc/default/earlyoom`:
    ```sh
    # Trigger SIGTERM at 5% free RAM and 10% free swap; SIGKILL at half that.
    # Prefer killing runaway compilers/browsers/node over compositor/login/terminal.
    EARLYOOM_ARGS="-m 5 -s 10 -r 3600 --avoid '(^|/)(Hyprland|greetd|systemd|sshd|waybar|kitty|tmux)$' --prefer '(^|/)(cc1plus|clang|rustc|cargo|node|esbuild|vite|webpack|brave|code)$'"
    ```
  - Enable via `scripts/system-setup.sh`: `sudo systemctl enable --now earlyoom.service`.
- **Option B — `systemd-oomd` (built into systemd):**
  - Enable `systemd-oomd.service` and configure `system/etc/systemd/oomd.conf.d/10-desktop.conf` (`SwapUsedLimit=90%`, `DefaultMemoryPressureLimit=80%`), best paired with launching heavy GUI apps in systemd scopes (`uwsm` or `systemd-run --user --scope`).

### 2. Faster Native & Hyprspace Builds (`ccache` + `mold`)

- Packages (Arch `extra`): `ccache`, `mold`.
- **ccache:**
  - Config in `ccache/.config/ccache/ccache.conf` (or env vars in `zsh/.zshenv` / `environment.d`):
    ```ini
    max_size = 5G
    compression = true
    ```
  - For `makepkg` (AUR builds like `paru` packages), enable `ccache` in `~/.config/pacman/makepkg.conf` (user-level override, no `/etc/makepkg.conf` edits needed!):
    ```bash
    BUILDENV=(!distcc color ccache check !sign)
    MAKEFLAGS="-j$(nproc)"
    ```
  - In `bin/.local/bin/sys-update:182`, prepend `/usr/lib/ccache/bin` to `PATH` when running `make -C "$PLUGIN_SRC" all` so Hyprspace rebuilds reuse unchanged objects.
- **mold:**
  - Use `mold` in Rust (`~/.cargo/config.toml`) and C/C++ dev projects (`-fuse-ld=mold`) to cut link times drastically.

### 3. Automatic Fast Arch Mirrors (`reflector.timer`)

- Package: `reflector` (Arch `extra`).
- Config in `system/etc/xdg/reflector/reflector.conf`:
  ```text
  --save /etc/pacman.d/mirrorlist
  --protocol https
  --country US,CA
  --latest 15
  --age 12
  --sort rate
  ```
- Enable weekly refresh in `scripts/system-setup.sh`: `sudo systemctl enable --now reflector.timer`.
- Note: Keep `reflector` running on a timer (never inside `sys-update` pre-flight, so offline checks stay fast).

### 4. Battery-Aware Build Concurrency Hint

- Remember T480 thermal limits: on battery (or when TLP is in `power-saver`), building with all 8 threads spikes temps above `sysmon-menu`'s 88°C red threshold. Document `MAKEFLAGS="-j4"` / `CARGO_BUILD_JOBS=4` on battery or a tiny `battery-jobs` shell helper.

## Dotfiles Changes

| Action | File |
|---|---|
| Add | `system/etc/default/earlyoom` |
| Add | `system/etc/xdg/reflector/reflector.conf` |
| Add | `pacman/.config/pacman/makepkg.conf` (user-level `MAKEFLAGS` + `ccache`) |
| Add | `ccache/.config/ccache/ccache.conf` |
| Edit | `scripts/system-setup.sh` — install & enable `earlyoom.service` and `reflector.timer` |
| Edit | `scripts/stow.sh` — add `pacman`, `ccache` |
| Edit | `bin/.local/bin/sys-update` — add `/usr/lib/ccache/bin` to `PATH` for Hyprspace build, and verify `earlyoom.service` in `post_check` |

## Verification

- [ ] `systemctl is-active earlyoom.service` and `systemctl is-enabled reflector.timer` both return active/enabled.
- [ ] `ccache -s` shows cache hits on a second `make -C ~/src/Hyprspace` or AUR rebuild.
- [ ] `sys-update check` passes with zero failed units.
- [ ] Test `earlyoom` dry-run/thresholds via `journalctl -u earlyoom -n 20`.
