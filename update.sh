#!/usr/bin/env bash
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
[[ -d $src/.git ]] || { echo "For release archives, install a newer archive. Use update.sh in a Git checkout." >&2; exit 1; }
git -C "$src" diff --quiet && git -C "$src" diff --cached --quiet || { echo "Commit or stash local edits before updating." >&2; exit 1; }
git -C "$src" pull --ff-only
exec "$src/install.sh" "$@"
