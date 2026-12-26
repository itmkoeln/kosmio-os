# ==============================================================================
# Kosmio OS Default Zsh Configuration (/etc/skel/.zshrc)
# Copyright © 2026 Thomas Müller (itm)
# Schnell, 100 % offline, Git-Branch-Prompt, History (Strg+R) & `kosmio` Completion
# ==============================================================================

# History (20.000 Einträge, geteilt & ohne Duplikate)
HISTFILE="${HOME}/.zsh_history"
HISTSIZE=20000
SAVEHIST=20000
setopt APPEND_HISTORY SHARE_HISTORY HIST_IGNORE_ALL_DUPS HIST_REDUCE_BLANKS HIST_IGNORE_SPACE
setopt AUTO_CD INTERACTIVE_COMMENTS

# Tastenbelegung (Emacs-Modus, Strg+R Rückwärtssuche, Pos1/Ende/Entf, Strg+Pfeile)
bindkey -e
bindkey '^R' history-incremental-search-backward
bindkey '^[[H' beginning-of-line
bindkey '^[[F' end-of-line
bindkey '^[[3~' delete-char
bindkey '^[[1;5C' forward-word
bindkey '^[[1;5D' backward-word
autoload -Uz up-line-or-beginning-search down-line-or-beginning-search
zle -N up-line-or-beginning-search
zle -N down-line-or-beginning-search
bindkey '^[[A' up-line-or-beginning-search
bindkey '^[[B' down-line-or-beginning-search

# Autovervollständigung + Live-Completion für den 1-Wort-Router `kosmio`
autoload -Uz compinit
compinit -d "${HOME}/.zcompdump"
zstyle ':completion:*' menu select
zstyle ':completion:*' matcher-list 'm:{a-zA-Z}={A-Za-z}'

_kosmio_complete() {
  local -a subcmds
  subcmds=(kcc heal portal wifi vaapi sleep profile keys bundles mirrors hw list search completion)
  for f in /usr/local/bin/kosmio-*(N); do
    subcmds+=("${${f:t}#kosmio-}")
  done
  if (( CURRENT == 2 )); then
    _describe 'Kosmio OS Befehl' subcmds
  else
    _files
  fi
}
compdef _kosmio_complete kosmio

# Kosmio-Prompt mit nativem Git-Branch (vcs_info)
autoload -Uz vcs_info
precmd() { vcs_info }
zstyle ':vcs_info:git:*' formats ' (%b)'
setopt PROMPT_SUBST
PROMPT='%F{cyan}%n@%m%f %F{blue}%~%f%F{yellow}${vcs_info_msg_0_}%f %(?.%F{green}❯%f.%F{red}❯%f) '

# Praxis-Aliase
alias ls='ls --color=auto'
alias ll='ls -lah --color=auto'
alias la='ls -A --color=auto'
alias grep='grep --color=auto'
alias kcc='kosmio-control'
alias ks='kosmio'
