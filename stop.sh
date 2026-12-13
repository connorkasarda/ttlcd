#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
APP="$SCRIPT_DIR/ttlcd.py"
PID_FILE="/run/ttlcd.pid"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    printf 'Usage: %s\n' "$0"
    exit 0
fi

if [[ "$#" -gt 0 ]]; then
    printf 'Usage: %s\n' "$0" >&2
    exit 2
fi

if [[ "$EUID" -ne 0 ]]; then
    if ! command -v sudo >/dev/null 2>&1; then
        printf 'sudo is required to stop ttlcd.\n' >&2
        exit 1
    fi
    exec sudo -- "$SCRIPT_DIR/stop.sh"
fi

if command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet ttlcd.service; then
    printf 'ttlcd is running as a system service; stop it with ./service-stop.sh.\n' >&2
    exit 1
fi

if [[ ! -e "$PID_FILE" ]]; then
    printf 'No ttlcd PID file found; nothing to stop.\n'
    exit 0
fi

if [[ -L "$PID_FILE" || ! -f "$PID_FILE" ]]; then
    printf 'Refusing to use an invalid PID file: %s\n' "$PID_FILE" >&2
    exit 1
fi

pid=""
read -r pid < "$PID_FILE" || true
if [[ ! "$pid" =~ ^[0-9]+$ ]]; then
    printf 'Invalid PID file; refusing to signal any process.\n' >&2
    exit 1
fi

if ! kill -0 "$pid" 2>/dev/null; then
    rm -f "$PID_FILE"
    printf 'Removed stale PID file; ttlcd was not running.\n'
    exit 0
fi

command_line="$(ps -p "$pid" -o args= 2>/dev/null || true)"
if [[ "$command_line" != *"$APP"* ]]; then
    printf "PID %s is not this project's ttlcd.py; refusing to signal it.\n" "$pid" >&2
    exit 1
fi

kill -TERM "$pid" 2>/dev/null || true
for _ in {1..30}; do
    command_line="$(ps -p "$pid" -o args= 2>/dev/null || true)"
    if [[ "$command_line" != *"$APP"* ]]; then
        rm -f "$PID_FILE"
        printf 'ttlcd stopped.\n'
        exit 0
    fi
    sleep 1
done

printf 'ttlcd (PID %s) did not stop within 30 seconds; PID file was kept.\n' "$pid" >&2
exit 1
