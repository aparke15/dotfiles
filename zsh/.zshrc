# ~/.zshrc

# --- core opts ---
setopt autocd extendedglob interactivecomments
setopt share_history hist_ignore_all_dups hist_reduce_blanks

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

# --- fzf: keybindings/completion ---
[ -f /usr/share/fzf/key-bindings.zsh ] && source /usr/share/fzf/key-bindings.zsh
[ -f /usr/share/fzf/completion.zsh ] && source /usr/share/fzf/completion.zsh
export FZF_DEFAULT_COMMAND='fd --hidden --follow --exclude .git'
export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
# nicer preview with bat if present
export FZF_DEFAULT_OPTS='--height=40% --layout=reverse --border'
export FZF_CTRL_T_OPTS='--preview "bat --style=numbers --color=always --line-range=:300 {} 2>/dev/null"'

# --- aliases ---
alias gs='git status -sb'

# zoxide: smarter cd
eval "$(zoxide init zsh)"
alias cd='z'   # optional: make "cd" jump-smart
alias zz='z -' # jump back

# eza: better ls
alias ls='eza --icons --group-directories-first --git'
alias ll='eza -lah --icons --group-directories-first --git'
alias lt='eza -T --icons --level=2'  # small tree

# ripgrep + fd helpers
alias rg='rg --hidden --glob "!.git"'
alias fda='fd --hidden --follow --no-ignore'

# bat: colorful cat
alias cat='bat -pp'  # -pp = plain pager: preserves colors, no wrapping

# git diffs: delta (pager) + difftastic (interactive filter) are set in ~/.gitconfig
alias gds='git -c diff.external= difftool --no-prompt'  # use diffs without delta if needed

# --- prompt via starship ---
eval "$(starship init zsh)"

# --- node: nvm, then auto-switch on .nvmrc (needs nvm loaded first) ---
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"
[ -s "$NVM_DIR/bash_completion" ] && \. "$NVM_DIR/bash_completion"
[ -f ~/.config/zsh/nvm-auto-use.zsh ] && source ~/.config/zsh/nvm-auto-use.zsh

# pnpm
export PNPM_HOME="$HOME/.local/share/pnpm"
case ":$PATH:" in
  *":$PNPM_HOME:"*) ;;
  *) export PATH="$PNPM_HOME:$PATH" ;;
esac
# pnpm end

# --- speed tips ---
# if you ever add slow stuff, profile load with: zmodload zsh/zprof; zprof

# syntax highlighting (must be last: after fzf, zoxide, starship, nvm)
if [ -f /usr/share/zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh ]; then
  source /usr/share/zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh
fi
