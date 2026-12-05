#!/usr/bin/env bash
# Run only in a disposable test user's systemd session after installing AGY-Proxy.
set -euo pipefail
cli=$HOME/.local/bin/agy-proxy
unit=agy-proxy.service
ready() {
    for _ in {1..100}; do "$cli" status >/dev/null 2>&1 && return 0; sleep .25; done
    systemctl --user status "$unit" --no-pager; return 1
}
systemctl --user daemon-reload
systemctl --user enable --now "$unit"
ready
systemctl --user is-enabled "$unit"
systemctl --user reload "$unit"
systemctl --user restart "$unit"
ready
before=$(systemctl --user show -p MainPID --value "$unit")
kill -KILL "$before"
ready_after_crash=false
for _ in {1..100}; do
    after=$(systemctl --user show -p MainPID --value "$unit")
    if [[ $after != 0 && $after != "$before" ]] && "$cli" status >/dev/null 2>&1; then ready_after_crash=true; break; fi
    sleep .25
done
$ready_after_crash
systemctl --user status "$unit" --no-pager
journalctl --user -u "$unit" --no-pager -n 12
systemctl --user disable --now "$unit"
[[ ! -S $XDG_RUNTIME_DIR/agy-proxy/control.sock ]]
echo "Systemd service lifecycle passed."
