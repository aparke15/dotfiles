export PATH="$HOME/.local/bin:$PATH"

# GUI editor (waits for close) in a local graphical session; terminal editor on TTY/SSH.
if [[ -z "$SSH_CONNECTION" && ( -n "$WAYLAND_DISPLAY" || -n "$DISPLAY" ) ]] && command -v code >/dev/null 2>&1; then
  export VISUAL="code --wait"
else
  for _e in nvim vim nano vi; do
    command -v "$_e" >/dev/null 2>&1 && { export VISUAL="$_e"; break; }
  done
  unset _e
fi
export EDITOR="${VISUAL:-vi}"
