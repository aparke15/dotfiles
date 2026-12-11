# Spec 04: Containers & Local Services (Rootless Podman + Distrobox)

## Goal & Motivation

Provide disposable local databases, caches, and isolated Linux environments (e.g., Postgres, Redis, Ubuntu/Debian test targets) without running a permanent root daemon or polluting Arch's host packages, tuned for the ThinkPad T480's battery, thermal envelope, and 32 GiB RAM + 8 GiB zram budget.

## Current State

- No container runtime (`podman` or `docker`) or `distrobox` is tracked in `scripts/bootstrap.sh` or `system/`.
- Firewall is managed via UFW/nftables (`scripts/bootstrap.sh:36`), where rootful Docker notoriously bypasses UFW rules by mutating iptables directly.
- Host storage is `ext4` on LVM (`volgroup0-lv_home`, 2.0 TB free), ideal for overlayfs container storage under `~/.local/share/containers/`.

## Proposed Design

### 1. Rootless Podman (Opt-In Dev Profile)

Why **rootless Podman** over Docker Engine on this machine:
- **Zero idle daemon overhead:** No background daemon consuming RAM or waking the CPU on battery when no containers are running.
- **Firewall-safe:** Rootless Podman with `pasta` (`passt`) does not tamper with host `ufw`/`nftables` chains.
- **No root escalation:** Runs under `aaron` with user namespaces (`subuid`/`subgid`).

Packages (Arch official `extra`):
- `podman`, `podman-compose`, `podman-docker` (optional `docker` CLI shim), `passt` (fast rootless networking), `fuse-overlayfs` (fallback), `distrobox`.

System prerequisites (automated in `scripts/dev-setup.sh` or `scripts/system-setup.sh`):
- Ensure `/etc/subuid` and `/etc/subgid` contain an allocation for `$USER`:
  ```bash
  grep -q "^${USER}:" /etc/subuid || sudo usermod --add-subuids 100000-165535 --add-subgids 100000-165535 "$USER"
  ```
- Enable on-demand socket activation (only runs when tools like VS Code Dev Containers or Testcontainers talk to `DOCKER_HOST`):
  ```bash
  systemctl --user enable --now podman.socket
  ```
- Export `DOCKER_HOST=unix://${XDG_RUNTIME_DIR}/podman/podman.sock` in `environment/.config/environment.d/10-session.conf` (only if opted in, or in `zsh/.zshenv` guarded on the socket).

### 2. Safe Defaults (`podman/.config/containers/containers.conf`)

Create a Stow package `podman` with sensible laptop defaults:
```toml
[containers]
tz = "local"
pids_limit = 2048
# Prevent runaway containers from starving the T480 desktop
default_sysctls = []

[engine]
compose_warning_logs = false
events_logger = "file"

[network]
default_rootless_network_cmd = "pasta"
```

And document strict project-level conventions:
- **Loopback-only port publishing:** Always bind ports as `127.0.0.1:5432:5432` (never `0.0.0.0:5432:5432`) so local dev databases are never exposed on coffee-shop/office Wi-Fi.
- **Explicit memory caps:** Set `--memory=2g` (or `deploy.resources.limits.memory` in compose files) on database/search containers so a heavy stack leaves headroom for VS Code + Brave + builds.
- **Battery hygiene:** Stop compose stacks when moving onto battery (`podman ps` quick check, or an optional `dev-stop-containers` helper).

### 3. Distrobox for Non-Arch Dev Environments

- Use `distrobox` (backed by rootless Podman) whenever a project requires Ubuntu/Debian packages, an older `glibc`, or vendor installers that conflict with Arch rolling updates.
- Track a declarative `~/.config/distrobox/distrobox.ini` template (e.g., an `ubuntu-24` box with isolated `$HOME` under `~/boxes/ubuntu-24` so it doesn't clutter `~` dotfiles).

### 4. Storage Hygiene

- Add a weekly user timer or `sys-update` reminder to check `podman system df` and prune dangling images (`podman system prune --filter "until=168h"`), keeping `~/.local/share/containers` tidy.

## Dotfiles Changes

| Action | File |
|---|---|
| Add | `podman/.config/containers/containers.conf` |
| Add | `scripts/dev-setup.sh` (or `--dev` flag in `scripts/bootstrap.sh`) installing `podman`, `podman-compose`, `passt`, `distrobox` and configuring `/etc/subuid` + `podman.socket` |
| Edit | `scripts/stow.sh` — add `podman` (or stow conditionally when installed) |
| Edit | `README.md`, `CHEATSHEET.md` — document loopback binding, memory limits, `podman.socket`, and `distrobox` |

## Verification

- [ ] `podman info --format '{{.Host.Security.Rootless}}'` returns `true`.
- [ ] `podman run --rm -p 127.0.0.1:8080:80 docker.io/library/alpine true` runs without `sudo` and without adding host `ufw` rules.
- [ ] `systemctl --user status podman.socket` is active and responds to `curl --unix-socket "$XDG_RUNTIME_DIR/podman/podman.sock" http://d/_ping`.
- [ ] `distrobox create --name test-ubuntu --image ubuntu:24.04` starts cleanly and exits cleanly when removed.
