#!/usr/bin/env bash
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$src/scripts/layout.sh"
start=true
enable=false
for arg in "$@"; do
    case $arg in
        --no-start) start=false ;;
        --enable) enable=true ;;
        -h|--help) echo 'Usage: ./install.sh [--no-start] [--enable]'; exit 0 ;;
        *) echo "Unknown install option" >&2; exit 2 ;;
    esac
done
[[ $(uname -s) == Linux ]] || { echo "Linux required." >&2; exit 1; }
arch=$(uname -m)
case $arch in x86_64|aarch64|arm64) ;; *) echo "Untested CPU: $arch. Building for this host." ;; esac
os=Linux
if [[ -r /etc/os-release ]]; then os=$( . /etc/os-release; echo "${PRETTY_NAME:-Linux}"); fi
echo "Installing for $os ($arch)"
if [[ -x $HOME/.local/bin/agy ]] || command -v agy >/dev/null; then echo "Antigravity CLI detected."
else echo "Install the official agy CLI to connect Antigravity. Offline features are available."; fi
for dep in install mktemp python3 systemctl; do command -v "$dep" >/dev/null || { echo "Missing $dep" >&2; exit 1; }; done
if $start || $enable; then manager || { echo "A systemd user manager is required to start or enable. Use --no-start in a build environment." >&2; exit 1; }; fi
if [[ -d $src/binaries ]]; then
    cli=$src/binaries/agy-proxy
    daemon=$src/binaries/agy-proxyd
    gui=$src/binaries/agy-proxy-dashboard
else
    for dep in cargo make pkg-config "${CXX:-c++}"; do command -v "$dep" >/dev/null || { echo "Missing $dep. See README build dependencies." >&2; exit 1; }; done
    pkg-config --exists Qt6Widgets || { echo "Install the Qt 6 base development package." >&2; exit 1; }
    make -C "$src" all
    cli=${CARGO_TARGET_DIR:-$src/target}/release/agy-proxy
    daemon=${CARGO_TARGET_DIR:-$src/target}/release/agy-proxyd
    gui=$src/build/agy-proxy-dashboard
fi
"$cli" version
"$gui" --version
[[ -x $daemon ]] || { echo "Daemon build missing" >&2; exit 1; }
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
for shell in bash zsh fish; do "$cli" completions "$shell" >"$stage/$shell"; done
python3 "$src/scripts/desktop-entry.py" "$src/packaging/io.github.PLASMA_FR.AgyProxy.desktop" "$bindir/agy-proxy-dashboard" > "$stage/desktop"
place() {
    local from=$1 to=$2 mode=$3 tmp
    mkdir -p -- "$(dirname -- "$to")"
    tmp=$(mktemp -- "$to.XXXXXX")
    if install -m "$mode" -- "$from" "$tmp" && mv -fT -- "$tmp" "$to"; then return; fi
    rm -f -- "$tmp"; return 1
}
place "$cli" "$bindir/agy-proxy" 755
place "$daemon" "$bindir/agy-proxyd" 755
place "$gui" "$bindir/agy-proxy-dashboard" 755
place "$src/systemd/agy-proxy.service" "$unit" 644
place "$stage/desktop" "$desktop" 644
place "$src/assets/agy-proxy.svg" "$icon" 644
place "$stage/bash" "$bash_comp" 644
place "$stage/zsh" "$zsh_comp" 644
place "$stage/fish" "$fish_comp" 644
if manager; then systemctl --user daemon-reload; fi
if $enable; then systemctl --user enable agy-proxy.service; fi
if $start; then
    systemctl --user restart agy-proxy.service
    for _ in {1..40}; do "$bindir/agy-proxy" status >/dev/null 2>&1 && break; sleep .1; done
    "$bindir/agy-proxy" status
fi
echo "Installed. Open AGY-Proxy from the app menu or run $bindir/agy-proxy dashboard."
echo "Check integration with $bindir/agy-proxy doctor."
