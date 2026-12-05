# Sourced by the user installation scripts.
[[ $(id -u) != 0 ]] || { echo "Run this as the desktop user." >&2; exit 1; }
bindir=$HOME/.local/bin
data=${XDG_DATA_HOME:-$HOME/.local/share}
conf=${XDG_CONFIG_HOME:-$HOME/.config}
state=${XDG_STATE_HOME:-$HOME/.local/state}/agy-proxy
for dir in "$HOME" "$data" "$conf" "$state"; do
    [[ $dir == /* && $dir != *$'\n'* && $dir != *$'\r'* ]] || { echo "Use absolute XDG paths." >&2; exit 1; }
done
desktop=$data/applications/io.github.PLASMA_FR.AgyProxy.desktop
icon=$data/icons/hicolor/scalable/apps/agy-proxy.svg
unit=$conf/systemd/user/agy-proxy.service
bash_comp=$data/bash-completion/completions/agy-proxy
zsh_comp=$data/zsh/site-functions/_agy-proxy
fish_comp=$conf/fish/completions/agy-proxy.fish
manager() { systemctl --user show-environment >/dev/null 2>&1; }
