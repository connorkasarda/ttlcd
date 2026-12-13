#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
APP="$SCRIPT_DIR/ttlcd.py"
PID_FILE="/run/ttlcd.pid"

if [[ "$#" -gt 0 ]]; then
    printf 'Usage: %s\n' "$0" >&2
    exit 2
fi

if [[ "$EUID" -ne 0 ]]; then
    exec sudo -- "$SCRIPT_DIR/linux/stop.sh"
fi

if [[ ! -e "$PID_FILE" ]]; then
    printf 'No ttlcd PID file found; nothing to stop.\n'
    exit 0
fi

pid=""
read -r pid < "$PID_FILE" || true
if [[ ! "$pid" =~ ^[0-9]+$ ]] || ! kill -0 "$pid" 2>/dev/null; then
    rm -f "$PID_FILE"
    printf 'ttlcd was not running.\n'
    exit 0
fi

command_line="$(ps -p "$pid" -o args= 2>/dev/null || true)"
if [[ "$command_line" != *"$APP"* ]]; then
    printf 'PID %s is not ttlcd; refusing to signal it.\n' "$pid" >&2
    exit 1
fi

kill -TERM "$pid"
for _ in {1..30}; do
    if ! kill -0 "$pid" 2>/dev/null; then
        rm -f "$PID_FILE"
        printf 'ttlcd stopped.\n'
        exit 0
    fi
    sleep 1
done

printf 'ttlcd did not stop within 30 seconds.\n' >&2
exit 1
