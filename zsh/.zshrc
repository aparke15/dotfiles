# ~/.zshrc

# --- core opts ---
setopt autocd extendedglob interactivecomments
setopt inc_append_history share_history hist_ignore_all_dups hist_reduce_blanks

HISTFILE=~/.zsh_history
HISTSIZE=200000
SAVEHIST=200000

# keybindings: choose one
bindkey -e        # emacs style
# bindkey -v      # or vi mode

# fix backspace in weird terms
bindkey '^H' backward-delete-char
bindkey '^?' backward-delete-char

# --- oh-my-zsh minimal ---
export ZSH="$HOME/.oh-my-zsh"
ZSH_THEME=""                      # starship will handle prompt
plugins=(
  git
  # leave others out; we’ll load autosuggest/highlight from system
)
source "$ZSH/oh-my-zsh.sh"

# --- system plugins (faster than omz git clones) ---
# autosuggestions (load before syntax highlighting)
if [ -f /usr/share/zsh/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh ]; then
  source /usr/share/zsh/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh
  ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=8'
fi

# syntax highlighting (must be last)
if [ -f /usr/share/zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh ]; then
  source /usr/share/zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
fi

# --- fzf ---
[ -f /usr/share/fzf/key-bindings.zsh ] && source /usr/share/fzf/key-bindings.zsh
[ -f /usr/share/fzf/completion.zsh ] && source /usr/share/fzf/completion.zsh
export FZF_DEFAULT_COMMAND='fd --hidden --follow --exclude .git'
export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"

# --- aliases ---
alias ll='ls -lah --color=auto'
alias gs='git status -sb'
alias v='nvim'
# alias code='code-wayland'

# zoxide: smarter cd
eval "$(zoxide init zsh)"
alias cd='z'   # optional: make "cd" jump-smart
alias zz='z -' # jump back

# eza: better ls
alias ls='eza --icons --group-directories-first --git'
alias ll='eza -lah --icons --group-directories-first --git'
alias lt='eza -T --icons --level=2'  # small tree

# fzf: keybindings/completion
[ -f /usr/share/fzf/key-bindings.zsh ] && source /usr/share/fzf/key-bindings.zsh
[ -f /usr/share/fzf/completion.zsh ] && source /usr/share/fzf/completion.zsh
export FZF_DEFAULT_COMMAND='fd --hidden --follow --exclude .git'
export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
# nicer preview with bat if present
export FZF_DEFAULT_OPTS='--height=40% --layout=reverse --border --preview "bat --style=numbers --color=always --line-range=:300 {} 2>/dev/null"'

# ripgrep + fd helpers
alias rg='rg --hidden --glob "!.git"'
alias fda='fd --hidden --follow --no-ignore'

# bat: colorful cat
alias cat='bat -pp'  # -pp = plain pager: preserves colors, no wrapping

# git diffs: delta + difftastic
git config --global core.pager "delta"
git config --global delta.navigate true
git config --global interactive.diffFilter "difft --color=always --display side-by-side"
# optional: bind a clean diff command
alias gds='git -c diff.external= difftool --no-prompt'  # use diffs without delta if needed

# --- prompt via starship ---
eval "$(starship init zsh)"

source ~/.local/bin/auto-load-nvm

# --- speed tips ---
# if you ever add slow stuff, profile load with: zmodload zsh/zprof; zprof

export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"  # This loads nvm
[ -s "$NVM_DIR/bash_completion" ] && \. "$NVM_DIR/bash_completion"  # This loads nvm bash_completion

# pnpm
export PNPM_HOME="/home/aaron/.local/share/pnpm"
case ":$PATH:" in
  *":$PNPM_HOME:"*) ;;
  *) export PATH="$PNPM_HOME:$PATH" ;;
esac
# pnpm end
