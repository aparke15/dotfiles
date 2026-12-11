# Spec 07: Terminal Dev Suite & Gruvbox TTY Editor

## Goal & Motivation

Complete the developer CLI toolchain around the repo's existing `ripgrep`/`fd`/`bat`/`eza`/`delta`/`fzf` foundation, provide a clean Gruvbox terminal editor (`neovim`) for TTY/SSH/quick edits (solving the `EDITOR="code --wait"` failure outside Hyprland), and split heavy developer packages into an opt-in bootstrap layer.

## Current State

- `zsh/.zshenv:2-3` hardcodes `VISUAL="code"` and `EDITOR="code --wait"`, which fails on TTY recovery (`Ctrl+Alt+F2`), over SSH, and under `sudo DIFFPROG=... pacdiff` (Issues `#2`, `#3`).
- `scripts/bootstrap.sh:31-33` already installs `zsh`, `starship`, `fzf`, `ripgrep`, `fd`, `bat`, `git-delta`, `difftastic`, `zoxide`, `eza`.
- Missing everyday developer tools referenced or complementary to this stack: `neovim`, `btop` (referenced in `bin/.local/bin/sysmon-menu:237`), `lazygit`, `github-cli` (`gh`), `xh`, `tokei`, `hyperfine`, `shellcheck`, `jq`/`yq`.

## Proposed Design

### 1. Context-Aware `EDITOR` / `VISUAL` (`zsh/.zshenv`)

Use `code --wait` inside a graphical session (if preferred for GUI edits), and automatically fall back to `nvim` on TTY, SSH, or root sessions:
```zsh
export PATH="$HOME/.local/bin:$PATH"

if [[ -n "${WAYLAND_DISPLAY:-}${DISPLAY:-}" && -z "${SSH_CONNECTION:-}" ]] && command -v code >/dev/null 2>&1; then
  export VISUAL="code --wait"
  export EDITOR="nvim"   # fast terminal default for git commit / quick edits, or "code --wait" if preferred
else
  export VISUAL="nvim"
  export EDITOR="nvim"
fi
```
*(Note: setting `EDITOR="nvim"` and `VISUAL="code --wait"` gives instant terminal `git commit` when invoked via `$EDITOR` while GUI launchers use `code --wait`; or set both to `code --wait` in GUI and `nvim` on TTY/SSH — pick whichever matches your muscle memory.)*

### 2. Minimal, Fast Gruvbox Neovim Config (`nvim/.config/nvim/init.lua`)

Keep it zero-bloat and instant-start (no sprawling plugin framework required unless desired):
- Single-file `nvim/.config/nvim/init.lua` (plus optional `lazy.nvim` only for `gruvbox.nvim` + `treesitter` if desired, or pure built-in Neovim 0.10+ settings + Gruvbox colorscheme).
- Sensible defaults:
  - Truecolor (`termguicolors = true`), line numbers + relative numbers, `signcolumn = "yes"`, `ignorecase`/`smartcase`, `undofile = true`, `clipboard = "unnamedplus"` (integrates with `wl-clipboard` automatically on Wayland!).
  - Clean 2/4-space indentation defaults, highlight on yank, split navigation with `Ctrl + h/j/k/l`.
  - Works offline and on a bare TTY (`Ctrl+Alt+F2`) without crashing if plugins aren't installed yet.
- Also makes `sudo DIFFPROG='nvim -d' pacdiff` work reliably!

### 3. Curated Developer CLI Suite (Opt-In `scripts/dev-setup.sh` or `bootstrap.sh --dev`)

Group optional developer tools separately from base desktop packages so `bootstrap.sh` stays lean:

| Tool | Arch Package | Purpose |
|---|---|---|
| `neovim` | `extra/neovim` | Fast TTY/SSH/diff `$EDITOR` (`nvim -d` for `pacdiff`) |
| `lazygit` | `extra/lazygit` | Terminal UI for interactive staging, rebasing, reflog, cherry-picking |
| `gh` | `extra/github-cli` | PRs, issues, CI logs, and repo management from Kitty |
| `btop` | `extra/btop` | Resource monitor launched by `sysmon-menu top` (already referenced in repo!) |
| `xh` | `extra/xh` | Fast, colorized HTTP/REST client (Rust `httpie` compatible) |
| `yq` | `extra/go-yq` | YAML/TOML/XML counterpart to `jq` |
| `shellcheck` | `extra/shellcheck` | Static analysis for `scripts/` and `bin/.local/bin/` (used by Issue `#18`) |
| `tokei` | `extra/tokei` | Instant codebase language/LOC stats |
| `hyperfine` | `extra/hyperfine` | CLI/script benchmarking (great for benchmarking Zsh startup & builds) |
| `atuin` *(optional)* | `extra/atuin` | SQLite-backed, directory-aware, fuzzy command history (replaces/enhances `Ctrl+R`) |

### 4. Matching Gruvbox Configs for `lazygit` & `btop`

- `lazygit/.config/lazygit/config.yml`: use `delta --dark --paging=never` as custom pager and Gruvbox border colors (`#fabd2f` active, `#a89984` inactive).
- `btop/.config/btop/btop.conf`: set `color_theme = "gruvbox_dark_v2"` and `theme_background = False` so Kitty's subtle transparency shines through.

## Dotfiles Changes

| Action | File |
|---|---|
| Add | `nvim/.config/nvim/init.lua` |
| Add | `lazygit/.config/lazygit/config.yml` |
| Add | `btop/.config/btop/btop.conf` |
| Add | `scripts/dev-setup.sh` (or `--dev` mode in `scripts/bootstrap.sh`) |
| Edit | `scripts/stow.sh` — add `nvim`, `lazygit`, `btop` |
| Edit | `zsh/.zshenv` — TTY/SSH-aware `VISUAL` / `EDITOR` |
| Edit | `zsh/.zshrc` — add `alias lg='lazygit'`, `alias v='nvim'` |
| Edit | `bin/.local/bin/sys-update:198` — recommend `sudo DIFFPROG='nvim -d' pacdiff` |
| Edit | `CHEATSHEET.md`, `README.md` — document new CLI tools and `dev-setup.sh` |

## Verification

- [ ] `nvim --headless +qa` exits `0` with zero errors on both Wayland and a bare TTY (`TERM=linux`).
- [ ] `SSH_CONNECTION=1 zsh -c 'echo "$VISUAL | $EDITOR"'` resolves to `nvim | nvim`.
- [ ] `sysmon-menu top` opens `btop` themed in Gruvbox inside Kitty.
- [ ] `lazygit` renders diffs with `delta` and Gruvbox borders.
- [ ] `scripts/dev-setup.sh` is idempotent and safe to re-run without triggering an unguarded `pacman -Syu`.
