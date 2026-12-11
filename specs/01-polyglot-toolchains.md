# Spec 01: Unified Polyglot Toolchains (`mise` + `uv` + `direnv`)

## Goal & Motivation

Replace the slow, Node-only `nvm` + `zsh/.config/zsh/nvm-auto-use.zsh` setup with a fast, deterministic, polyglot toolchain layer that keeps interactive shell startup under 50 ms and makes per-project environments reproducible across Node, Python, Rust, and Go.

## Current State

- `scripts/bootstrap.sh:74-76` installs `nvm` (`v0.39.7`, from 2023) via `curl | bash`.
- `zsh/.zshrc:76-79` eagerly sources `$NVM_DIR/nvm.sh`, `$NVM_DIR/bash_completion`, and `zsh/.config/zsh/nvm-auto-use.zsh` on every shell start.
- `zsh/.zshrc:82-86` adds `$HOME/.local/share/pnpm` to `PATH`, while `nvm-auto-use.zsh:24` only runs `corepack enable` after a version switch.
- Limitations:
  - Noticeable shell startup penalty on every Kitty split/tab.
  - Entering a directory with an uninstalled `.nvmrc` silently downloads Node over the network.
  - Leaving a project directory does not restore the default Node version.
  - No unified management for Python virtualenvs/interpreters or project `.env` variables.

## Proposed Design

### 1. Runtime & Tool Version Manager: `mise` (Arch `extra/mise`)

- Use `mise` as the single version manager for Node, `pnpm`, Python (when needed), and project CLIs (`go`, `rust`, `jq`, etc. when pinned per repo).
- `mise` natively reads `.nvmrc`, `.node-version`, `.python-version`, `.tool-versions`, and `mise.toml`.
- Activation in `zsh/.zshrc`:
  ```zsh
  if command -v mise >/dev/null 2>&1; then
    eval "$(mise activate zsh)"
  fi
  ```
- Global defaults in a new Stow package `mise/.config/mise/config.toml`:
  ```toml
  [settings]
  idiomatic_version_file_enable_tools = ["node", "python"]
  auto_install = false          # explicit `mise install` instead of surprise network downloads on cd
  not_found_auto_install = false

  [tools]
  node = "lts"
  pnpm = "latest"
  ```
- **Why `auto_install = false`:** Prevents surprise downloads/stalls when `cd`ing into a repo on battery or offline. `mise` prints a clear one-liner (`mise install`) when a pinned version isn't installed yet.
- **Deterministic fallback:** Leaving a project directory automatically reverts `PATH` to the global `node = "lts"` and `pnpm` defined in `~/.config/mise/config.toml`.

### 2. Python Workflows: `uv` (Arch `extra/uv`)

- Install `uv` for Python project management, virtualenvs (`uv venv`), fast dependency resolution (`uv sync`), and isolated CLI tools (`uv tool install ...`).
- Never `pip install` into Arch's system Python (`/usr/bin/python3`, used by all `bin/.local/bin/*` desktop helpers).
- Add `$HOME/.local/bin` (already on `PATH`) for `uv tool` shims.

### 3. Project Environment Variables: `direnv` (Arch `extra/direnv`)

- Install `direnv` and hook it in `zsh/.zshrc`:
  ```zsh
  if command -v direnv >/dev/null 2>&1; then
    eval "$(direnv hook zsh)"
  fi
  ```
- Allows per-repo `.envrc` files (explicitly opt-in via `direnv allow`) to load local `.env` files, set `AWS_PROFILE` / `DATABASE_URL`, or activate project virtualenvs automatically.
- Ensure `.gitignore` ignores `.env`, `.env.*`, and `.envrc.local` (while allowing `!.env.example`).

### 4. Rust & Other Native Toolchains (Optional Dev Tier)

- Record `rustup` (or `mise` rust backend) and `github-cli` in the optional dev package list (`scripts/dev-setup.sh` or `bootstrap.sh --dev`), keeping host packages declarative.

## Dotfiles Changes

| Action | File |
|---|---|
| Add | `mise/.config/mise/config.toml` |
| Edit | `scripts/stow.sh` — add `mise` to `packages=(...)` |
| Edit | `scripts/bootstrap.sh` — add `mise`, `uv`, `direnv`; remove `curl \| bash` `nvm` block |
| Edit | `zsh/.zshrc` — replace `nvm.sh` + `nvm-auto-use.zsh` + manual `PNPM_HOME` with `mise activate zsh` and `direnv hook zsh` |
| Remove | `zsh/.config/zsh/nvm-auto-use.zsh` |
| Edit | `.gitignore` — ignore `.env`, `.env.*`, `!.env.example` |
| Edit | `README.md`, `CHEATSHEET.md` — document `mise install`, `uv`, `direnv` |

## Migration & Rollback

1. Install `mise`, `uv`, `direnv` via `pacman -S --needed mise uv direnv`.
2. Run `mise install` to install global `node` (`lts`) and `pnpm`.
3. Update `.zshrc`, stow `mise`, open a new Kitty shell, and verify `which node pnpm uv`.
4. Only after verifying all active projects work, remove `~/.nvm` and `~/.local/share/pnpm` (or keep `~/.nvm` as a temporary backup).
5. **Rollback:** `git checkout` the previous `zsh/.zshrc` and `nvm-auto-use.zsh` while `~/.nvm` is still present.

## Verification

- [ ] `time zsh -i -c exit` completes in <50 ms.
- [ ] `cd` into a directory with `.nvmrc` switches `node -v`; `cd ~` restores global LTS.
- [ ] Entering a directory with an uninstalled `.nvmrc` does **not** hang or download silently; `mise install` installs it cleanly.
- [ ] `uv --version` and `pnpm --version` resolve without touching `/usr/bin/python3` or system packages.
- [ ] `bin/.local/bin/*` Python helpers continue using `/usr/bin/python3` cleanly (`sys-update check` passes).
