# Spec 02: Developer Git & SSH Workflow

## Goal & Motivation

Turn the minimal `git/.gitconfig` into a reliable, high-ergonomics developer Git setup with working interactive staging, Gruvbox-themed diffs, smarter merge conflict markers, SSH commit signing, and seamless `ssh-agent` management across graphical and terminal sessions.

## Current State

- `git/.gitconfig` has 11 lines: user name/email, `core.pager = delta`, `delta.navigate = true`, broken `interactive.diffFilter = difft ...` (Issue `#2`), and `init.defaultBranch = main`.
- `zsh/.zshenv:2-3` exports `VISUAL="code"` (without `--wait`), which breaks `git commit` and `git rebase -i` (Issue `#2`).
- No tracked SSH config or user `ssh-agent` systemd service; SSH keys must be unlocked manually or re-prompted per session.

## Proposed Design

### 1. Upgraded `git/.gitconfig`

```ini
[user]
	name = Aaron Parker
	email = aaronparker2319@gmail.com
	# signingkey = ~/.ssh/id_ed25519.pub   # set in ~/.gitconfig.local

[core]
	pager = delta
	excludesFile = ~/.config/git/ignore

[interactive]
	diffFilter = delta --color-only

[delta]
	navigate = true
	dark = true
	syntax-theme = gruvbox-dark
	line-numbers = true
	side-by-side = false   # toggle on wide monitors via `DELTA_FEATURES=+side-by-side`
	hyperlinks = true

[init]
	defaultBranch = main

[diff]
	algorithm = histogram
	colorMoved = default
	renames = copies

[merge]
	conflictStyle = zdiff3

[rerere]
	enabled = true
	autoupdate = true

[pull]
	rebase = true

[rebase]
	autoSquash = true
	autoStash = true
	updateRefs = true

[fetch]
	prune = true
	pruneTags = true

[push]
	autoSetupRemote = true
	default = simple

[commit]
	verbose = true

[branch]
	sort = -committerdate

[tag]
	sort = version:refname

[column]
	ui = auto

[alias]
	dft = -c diff.external=difft diff
	dlog = -c diff.external=difft log -p --ext-diff
	dshow = -c diff.external=difft show --ext-diff
	plain-diff = --no-pager diff --no-ext-diff
	lg = log --oneline --graph --decorate -n 25
	undo = reset --soft HEAD~1
	wip = commit -am "wip" --no-verify

# Machine-local / work overrides (gitignored via *.local.*)
[include]
	path = ~/.gitconfig.local
```

### 2. Global Git Ignore (`git/.config/git/ignore`)

Track a global ignore file for OS/editor/local noise so it doesn't clutter project `.gitignore` files:
- `.DS_Store`, `*.swp`, `*.swo`, `*~`
- `.direnv/`, `.envrc.local`
- `.claude/settings.local.json`

### 3. Conditional Work / Personal Identity & SSH Commit Signing

- Keep signing keys and any work email in `~/.gitconfig.local` (or `includeIf "gitdir:~/work/"` pointing to `~/.gitconfig-work.local`), never committing private paths or work metadata to the public repo.
- Enable SSH signing in `~/.gitconfig.local`:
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

### 4. Systemd User `ssh-agent` + `~/.ssh/config`

- Install/enable `openssh`'s user agent service (`systemctl --user enable --now ssh-agent.service`) — Arch's `openssh` package ships `/usr/lib/systemd/user/ssh-agent.service`, which listens on `$XDG_RUNTIME_DIR/ssh-agent.socket`.
- Export `SSH_AUTH_SOCK=${XDG_RUNTIME_DIR}/ssh-agent.socket` in:
  - `environment/.config/environment.d/10-session.conf`
  - `hypr/.config/hypr/hyprland.lua` (`hl.env("SSH_AUTH_SOCK", os.getenv("XDG_RUNTIME_DIR") .. "/ssh-agent.socket")`)
- Add a minimal, non-secret `ssh/.ssh/config` template (or document in `README.md` with `Include config.d/*.local.conf` so hostnames/bastions stay private):
  ```sshconfig
  Include ~/.ssh/config.d/*.local.conf

  Host *
      AddKeysToAgent yes
      IdentitiesOnly yes
      ServerAliveInterval 60
      ServerAliveCountMax 3
      ControlMaster auto
      ControlPath ~/.ssh/cm-%r@%h:%p
      ControlPersist 10m
  ```
  Note: ensure `~/.ssh` is `0700` and `config` is `0600` (OpenSSH rejects world/group-writable configs; if stowed, verify symlink target permissions in the repo or install via a setup helper).

## Dotfiles Changes

| Action | File |
|---|---|
| Edit | `git/.gitconfig` |
| Add | `git/.config/git/ignore` |
| Edit | `environment/.config/environment.d/10-session.conf` — export `SSH_AUTH_SOCK` |
| Edit | `hypr/.config/hypr/hyprland.lua` — export `SSH_AUTH_SOCK` |
| Edit | `scripts/bootstrap.sh` — ensure `openssh` installed and `systemctl --user enable --now ssh-agent.service` |
| Edit | `zsh/.zshrc` — fix `gds` alias to `git plain-diff` |
| Edit | `CHEATSHEET.md` — document `git dft`, `git lg`, `git undo`, `DELTA_FEATURES=+side-by-side` |

## Verification

- [ ] `git add -p` works cleanly with `delta --color-only`.
- [ ] `git dft` renders side-by-side structural diffs via `difftastic`.
- [ ] `git commit` opens a waiting editor in Hyprland and a TTY editor on `Ctrl+Alt+F2`.
- [ ] `ssh-add -l` talks to `$XDG_RUNTIME_DIR/ssh-agent.socket` immediately after login without manual agent startup.
- [ ] `git log --show-signature -1` verifies SSH-signed commits once `~/.gitconfig.local` is configured.
