# Developer Environment Specs

Implementation specs for leveling up this Arch + Hyprland dotfiles repo on the ThinkPad T480 (32 GiB RAM, 8 GiB zram, LVM + `ext4` on `/` and `/home`, dual batteries, Gruvbox everywhere).

These specs build on the bug fixes and repo improvements tracked in GitHub issues `#1`–`#19`. They live in `specs/` at the repo root (not listed in `scripts/stow.sh`, so GNU Stow ignores this directory).

## Specs Index

| # | Spec | Scope | Effort | Depends On |
|---|---|---|---|---|
| 01 | [Polyglot Toolchains](01-polyglot-toolchains.md) | Replace eager `nvm` + `nvm-auto-use.zsh` with `mise` + `uv` + `direnv` | Medium | `#17`, `#19` |
| 02 | [Git & SSH Workflow](02-git-and-ssh-workflow.md) | Modern `.gitconfig`, Gruvbox `delta`, `difftastic` alias, SSH commit signing, systemd `ssh-agent` | Small | `#2` |
| 03 | [Persistent Terminal Workspaces](03-persistent-terminal-workspaces.md) | `tmux` (or `zellij`) inside the Hyprland scratchpad + project launcher + `session` harmony | Small–Medium | `#11` |
| 04 | [Containers & Local Services](04-containers-and-local-services.md) | Optional rootless Podman + Compose + Distrobox with loopback defaults & T480 resource budgets | Medium | `#6` |
| 05 | [Memory & Build Guardrails](05-memory-and-build-guardrails.md) | `systemd-oomd` / `earlyoom`, `ccache` + `mold` for native/Hyprspace builds, `reflector.timer` | Small | `#3`, `#6` |
| 06 | [Atomic Rollbacks & Snapshots](06-atomic-rollbacks-and-snapshots.md) | Pre-update snapshots on current LVM/`ext4` (`lvcreate -s` / `timeshift`) + future Btrfs `snapper` blueprint | Medium–Large | `#3` |
| 07 | [Terminal Dev Suite & TTY Editor](07-terminal-dev-suite-and-tty-editor.md) | Gruvbox Neovim TTY/SSH `$EDITOR` fallback, modern CLI tools (`lazygit`, `gh`, `xh`, `btop`, `atuin`), optional dev package tier | Small–Medium | `#2`, `#6`, `#16` |

## Recommended Rollout Order

1. **Quick wins (day 1):** `02-git-and-ssh-workflow` → `07-terminal-dev-suite-and-tty-editor` → `05-memory-and-build-guardrails`.
2. **Core daily ergonomics:** `01-polyglot-toolchains` → `03-persistent-terminal-workspaces`.
3. **Infrastructure & safety:** `04-containers-and-local-services` → `06-atomic-rollbacks-and-snapshots`.

## Conventions Shared Across Specs

- **Stow-safe:** New user-level configs become top-level Stow packages added to `packages=(...)` in `scripts/stow.sh` (using `stow -t "$HOME"`).
- **System files copied, not stowed:** Root-owned `/etc` files go under `system/etc/` and are installed via `scripts/system-setup.sh`.
- **Optional dev layer:** Heavy or workflow-specific packages belong in an opt-in `--dev` flag or `scripts/dev-setup.sh` so base desktop bootstrap stays lean.
- **Public repo hygiene:** Never commit private keys, tokens, or `.env*` files. Machine-local overrides use `*.local.*` (already ignored in `.gitignore`).
