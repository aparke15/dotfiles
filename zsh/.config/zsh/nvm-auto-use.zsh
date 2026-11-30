# auto-use .nvmrc on cd (installing the version if needed); sourced from .zshrc after nvm.sh
# only calls nvm when the version actually differs, so plain cd stays fast.
autoload -U add-zsh-hook

_nvmrc_auto_use() {
  (( $+functions[nvm_find_nvmrc] )) || return 0   # nvm not loaded

  local nvmrc_path
  nvmrc_path="$(nvm_find_nvmrc)"
  [[ -n "$nvmrc_path" ]] || return 0

  local wanted
  wanted="$(nvm version "$(<"$nvmrc_path")")"

  if [[ "$wanted" == "N/A" ]]; then
    nvm install --silent >/dev/null 2>&1 || return 0
  elif [[ "$wanted" != "$(nvm version)" ]]; then
    nvm use --silent >/dev/null 2>&1 || return 0
  else
    return 0
  fi

  # enable corepack (pnpm/yarn shims) for the node we just switched to
  command -v corepack >/dev/null 2>&1 && corepack enable >/dev/null 2>&1
  return 0
}

add-zsh-hook chpwd _nvmrc_auto_use
_nvmrc_auto_use
