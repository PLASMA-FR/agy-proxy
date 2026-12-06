#!/bin/sh
set -eu
exec python3 "$(dirname "$0")/packaging/setup_cli.py" uninstall "$@"
