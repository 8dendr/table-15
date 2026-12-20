#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ ! -x .venv/bin/python || ! -f model/tokens.txt ]]; then
    echo 'Run ./setup.sh in the xreal directory first.' >&2
    exit 1
fi
exec .venv/bin/python -u live.py "$@"
