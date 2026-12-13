#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
APP="$SCRIPT_DIR/ttlcd.py"
PYTHON="$SCRIPT_DIR/.venv/bin/python"
PID_FILE="/run/ttlcd.pid"
LOG_FILE="/var/log/ttlcd.log"
LOCK_FILE="/run/lock/ttlcd.lock"
FLOCK="$(command -v flock || true)"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    printf 'Usage: %s [config.yaml]\n' "$0"
    exit 0
fi

if [[ "$#" -gt 1 ]]; then
    printf 'Usage: %s [config.yaml]\n' "$0" >&2
    exit 2
fi

CONFIG_FILE="${1:-$SCRIPT_DIR/config.yaml}"
if [[ "$CONFIG_FILE" != /* ]]; then
    CONFIG_FILE="$PWD/$CONFIG_FILE"
fi

if [[ ! -f "$CONFIG_FILE" ]]; then
    printf 'Configuration file not found: %s\n' "$CONFIG_FILE" >&2
    exit 1
fi

if [[ ! -x "$PYTHON" || ! -f "$APP" || -z "$FLOCK" ]]; then
    printf 'Expected .venv/bin/python, ttlcd.py, and flock in %s\n' "$SCRIPT_DIR" >&2
    exit 1
fi

if [[ "$EUID" -ne 0 ]]; then
    exec sudo -- "$SCRIPT_DIR/linux/start.sh" "$CONFIG_FILE"
fi

if [[ -L "$PID_FILE" || -L "$LOG_FILE" ]]; then
    printf 'Refusing to use a symlink for the PID or log file.\n' >&2
    exit 1
fi

if [[ -e "$PID_FILE" ]]; then
    old_pid=""
    read -r old_pid < "$PID_FILE" || true
    if [[ "$old_pid" =~ ^[0-9]+$ ]] && kill -0 "$old_pid" 2>/dev/null; then
        old_command="$(ps -p "$old_pid" -o args= 2>/dev/null || true)"
        if [[ "$old_command" == *"$APP"* ]]; then
            printf 'ttlcd is already running (PID %s).\n' "$old_pid"
            exit 0
        fi
        printf 'PID file points to another process; refusing to start.\n' >&2
        exit 1
    fi
    rm -f "$PID_FILE"
fi

cd "$SCRIPT_DIR"
nohup "$FLOCK" --nonblock --no-fork "$LOCK_FILE" "$PYTHON" "$APP" -c "$CONFIG_FILE" >>"$LOG_FILE" 2>&1 </dev/null &
pid=$!
printf '%s\n' "$pid" > "$PID_FILE"
printf 'ttlcd started in the background (PID %s).\n' "$pid"
