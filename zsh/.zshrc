# ~/.zshrc

# --- core opts ---
setopt autocd extendedglob interactivecomments
setopt share_history hist_ignore_all_dups hist_reduce_blanks
setopt hist_ignore_space   # start a command with a space to keep it out of history (tokens, passwords)
setopt auto_menu complete_in_word always_to_end

HISTFILE=~/.zsh_history
HISTSIZE=200000
SAVEHIST=200000

typeset -U path

# --- keybindings ---
bindkey -e        # emacs style
# bindkey -v      # or vi mode

# backspace, delete, home, end, word-jump, shift-tab
bindkey '^H' backward-delete-char
bindkey '^?' backward-delete-char
bindkey '^[[3~' delete-char
bindkey '^[[H' beginning-of-line
bindkey '^[[1~' beginning-of-line
bindkey '^[[F' end-of-line
bindkey '^[[4~' end-of-line
bindkey '^[[1;5C' forward-word
bindkey '^[[1;5D' backward-word
bindkey '^[[Z' reverse-menu-complete

# prefix history search on Up/Down
autoload -Uz up-line-or-beginning-search down-line-or-beginning-search
zle -N up-line-or-beginning-search
zle -N down-line-or-beginning-search
bindkey '^[[A' up-line-or-beginning-search
bindkey '^[[B' down-line-or-beginning-search
[[ -n "${terminfo[kcuu1]}" ]] && bindkey "${terminfo[kcuu1]}" up-line-or-beginning-search
[[ -n "${terminfo[kcud1]}" ]] && bindkey "${terminfo[kcud1]}" down-line-or-beginning-search

# --- completion (daily-cached compinit, no oh-my-zsh) ---
autoload -Uz compinit
() {
  local dump="${XDG_CACHE_HOME:-$HOME/.cache}/zsh/zcompdump"
  local -a stale
  [[ -d "${dump:h}" ]] || mkdir -p "${dump:h}"
  stale=("$dump"(Nmh+24))
  if [[ -f "$dump" && ${#stale} -eq 0 ]]; then
    compinit -C -d "$dump"
  else
    compinit -d "$dump"
    zcompile -U "$dump" 2>/dev/null || true
  fi
}

zmodload -i zsh/complist
zstyle ':completion:*' menu select
zstyle ':completion:*' matcher-list 'm:{[:lower:][:upper:]}={[:upper:][:lower:]}' 'r:|=*' 'l:|=* r:|=*'
zstyle ':completion:*' special-dirs true
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"
zstyle ':completion:*' use-cache on
zstyle ':completion:*' cache-path "${XDG_CACHE_HOME:-$HOME/.cache}/zsh/zcompcache"

# --- fzf: keybindings/completion ---
[[ -f /usr/share/fzf/key-bindings.zsh ]] && source /usr/share/fzf/key-bindings.zsh
[[ -f /usr/share/fzf/completion.zsh ]] && source /usr/share/fzf/completion.zsh
export FZF_DEFAULT_COMMAND='fd --hidden --follow --exclude .git'
export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
# nicer preview with bat if present
export FZF_DEFAULT_OPTS='--height=40% --layout=reverse --border'
export FZF_CTRL_T_OPTS='--preview "bat --style=numbers --color=always --line-range=:300 {} 2>/dev/null"'

# --- is a person typing here? ---
# agents (Claude Code, Codex) source this file from a `zsh -c` without a terminal and copy the
# aliases into every command they run; VS Code runs `zsh -ilc` to read the environment.
# those, and scripts, must get plain commands: aliases and `mise activate` are for a prompt only.
_at_prompt=0
if [[ -o interactive && -t 0 && ${+ZSH_EXECUTION_STRING} -eq 0 &&
      -z "${CLAUDECODE:-}${CODEX_CI:-}${CODEX_SANDBOX:-}${AI_AGENT:-}${AGENT:-}" ]]; then
  _at_prompt=1
fi

# --- atuin: searchable history on Ctrl+R (replaces fzf's, so it has to come after it) ---
if (( _at_prompt && $+commands[atuin] )); then
  export ATUIN_CONFIG_DIR="$HOME/.config/atuin"   # newer versions prefer ~/.atuin/config.toml
  ZSH_AUTOSUGGEST_STRATEGY=(history)              # atuin adds itself in front. keep zsh's as a fallback
  eval "$(atuin init zsh)"
fi

# zoxide: `z` and `zi` everywhere; `cd` only jumps at a prompt (below)
if (( $+commands[zoxide] )); then
  eval "$(zoxide init zsh)"
fi

# --- aliases ---
if (( _at_prompt )); then
  # git (lightweight replacement for oh-my-zsh git plugin)
  alias g='git'
  alias ga='git add'
  alias gaa='git add --all'
  alias gap='git add --patch'
  alias gb='git branch'
  alias gba='git branch --all'
  alias gc='git commit --verbose'
  alias gca='git commit --verbose --all'
  alias gcmsg='git commit --message'
  alias gco='git checkout'
  alias gcb='git checkout -b'
  alias gsw='git switch'
  alias gswc='git switch -c'
  alias gd='git diff'
  alias gdca='git diff --cached'
  alias gds='git plain-diff'  # plain unified diff without delta/difftastic
  alias gf='git fetch'
  alias gl='git pull'
  alias glog='git log --oneline --decorate --graph'
  alias gp='git push'
  alias gpf='git push --force-with-lease'
  alias grb='git rebase'
  alias gs='git status -sb'
  alias gst='git status'
  alias gsta='git stash push'
  alias gstp='git stash pop'

  # zoxide: smarter cd
  if (( $+commands[zoxide] )); then
    alias cd='z'   # optional: make "cd" jump-smart
    alias zz='z -' # jump back
  fi

  # eza: better ls
  alias ls='eza --icons --group-directories-first --git'
  alias ll='eza -lah --icons --group-directories-first --git'
  alias lt='eza -T --icons --level=2'  # small tree

  # ripgrep + fd helpers
  alias rg='rg --hidden --glob "!.git"'
  alias fda='fd --hidden --follow --no-ignore'

  # bat: colorful cat
  alias cat='bat -pp'  # -pp = plain pager: preserves colors, no wrapping

  # editor & git TUI
  alias v='nvim'
  alias lg='lazygit'
fi

# --- runtimes via mise (node, pnpm, python, .nvmrc/.python-version) ---
# .zshenv puts the mise shims and PNPM_HOME on PATH. at a prompt, activation swaps the shims for the
# real tool paths and updates them on cd; elsewhere that hook never runs, so the shims stay.
if (( _at_prompt && $+commands[mise] )); then
  eval "$(mise activate zsh)"
fi

# --- project env via direnv (.envrc) ---
if (( $+commands[direnv] )); then
  eval "$(direnv hook zsh)"
fi

# --- prompt via starship ---
if (( $+commands[starship] )); then
  eval "$(starship init zsh)"
fi

# --- system plugins ---
# autosuggestions (load before syntax highlighting)
if [[ -f /usr/share/zsh/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh ]]; then
  source /usr/share/zsh/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh
  ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=8'
fi

# syntax highlighting (must be last)
if [[ -f /usr/share/zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh ]]; then
  source /usr/share/zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
fi

unset _at_prompt

# --- speed tips ---
# if you ever add slow stuff, profile load with: zmodload zsh/zprof; zprof
