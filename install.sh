#!/bin/sh
set -eu
project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if command -v python3 >/dev/null 2>&1; then
    exec python3 "$project_dir/install.py" "$@"
fi
printf '%s\n' 'Instale Python 3.11+ and venv. Consulte o README.' >&2
exit 1
