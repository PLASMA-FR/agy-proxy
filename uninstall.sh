#!/usr/bin/env bash
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source "$src/scripts/layout.sh"
purge=false
case "${1:-}" in
    --purge) purge=true ;;
    "") ;;
    -h|--help) echo 'Usage: ./uninstall.sh [--purge]'; exit 0 ;;
    *) echo "Unknown uninstall option" >&2; exit 2 ;;
esac
[[ $# -le 1 ]] || exit 2
if [[ -f $unit ]]; then
    if manager; then
        systemctl --user stop agy-proxy.service
        systemctl --user disable agy-proxy.service
    elif [[ -L $conf/systemd/user/default.target.wants/agy-proxy.service ]]; then
        rm -- "$conf/systemd/user/default.target.wants/agy-proxy.service"
    fi
fi
rm -f -- "$bindir/agy-proxy" "$bindir/agy-proxyd" "$bindir/agy-proxy-dashboard" "$desktop" "$icon" "$unit" "$bash_comp" "$zsh_comp" "$fish_comp"
if manager; then systemctl --user daemon-reload; fi
if $purge && [[ -d $state ]]; then
    [[ ! -L $state && -O $state && ! -L $state/daemon.lock ]] || { echo "Unsafe state path; purge stopped" >&2; exit 1; }
    (
        flock -n 9 || { echo "Stop the running daemon before purging." >&2; exit 1; }
        rm -f -- "$state/state.json" "$state/daemon.lock"
    ) 9>>"$state/daemon.lock"
    rmdir -- "$state" 2>/dev/null || true
fi
echo "AGY-Proxy uninstalled. Remove its optional status-line entry inside Antigravity if configured."
