# PATH for every zsh, scripts and agents included. keep in step with environment.d/10-session.conf
# (systemd user services) and hyprland.lua (apps Hyprland starts).
# the mise shims pick node/pnpm by folder; in a terminal, .zshrc's `mise activate` replaces them.
# -U drops duplicates in nested shells. pnpm >= 11 puts `pnpm add -g` binaries in $PNPM_HOME/bin.
export PNPM_HOME="$HOME/.local/share/pnpm"
typeset -U path PATH
path=("$HOME/.local/bin" "$HOME/.local/share/mise/shims" $path "$PNPM_HOME/bin" "$PNPM_HOME")
export PATH

if [[ -z "${DOCKER_HOST:-}" && -n "${XDG_RUNTIME_DIR:-}" && -S "$XDG_RUNTIME_DIR/podman/podman.sock" ]]; then
  export DOCKER_HOST="unix://$XDG_RUNTIME_DIR/podman/podman.sock"
fi

# no terminal at all (agents, scripts): tty-editor, so `git commit` can't block on a VS Code window.
# otherwise the GUI editor (waits for close) in a local graphical session; terminal editor on TTY/SSH.
if [[ ! -t 0 && ! -t 1 && ! -t 2 && -x "$HOME/.local/bin/tty-editor" ]]; then
  export VISUAL="$HOME/.local/bin/tty-editor"
elif [[ -z "$SSH_CONNECTION" && ( -n "$WAYLAND_DISPLAY" || -n "$DISPLAY" ) ]] && command -v code >/dev/null 2>&1; then
  export VISUAL="code --wait"
else
  for _e in nvim vim nano vi; do
    command -v "$_e" >/dev/null 2>&1 && { export VISUAL="$_e"; break; }
  done
  unset _e
fi
export EDITOR="${VISUAL:-vi}"
