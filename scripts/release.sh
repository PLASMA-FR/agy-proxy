#!/usr/bin/env bash
# Assemble an installable archive for the architecture of the current runner.
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$src"
make all
version=$(target/release/agy-proxy version)
name="agy-proxy-${version#agy-proxy }-linux-$(uname -m)"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage/$name/binaries" "$stage/$name/scripts" build
cp -a assets packaging systemd docs install.sh uninstall.sh LICENSE README.md SECURITY.md COMPLIANCE.md CONTRIBUTING.md CHANGELOG.md "$stage/$name/"
cp scripts/layout.sh scripts/desktop-entry.py "$stage/$name/scripts/"
install -m755 target/release/agy-proxy target/release/agy-proxyd build/agy-proxy-dashboard "$stage/$name/binaries/"
tar --sort=name --owner=0 --group=0 --numeric-owner --mode="u=rwX,go=rX" -C "$stage" -czf "build/$name.tar.gz" "$name"
(cd build && sha256sum "$name.tar.gz" >"$name.tar.gz.sha256")
