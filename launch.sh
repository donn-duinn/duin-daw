#!/usr/bin/env bash
# DUIN DAW — CLI launcher
# Usage: duin [--web|--dev]
# See `duin --help` for more info.
exec "$(cd "$(dirname "$0")/.." && pwd)/bin/duin" "$@"
