#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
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

if command -v systemctl >/dev/null 2>&1 && systemctl --user is-active --quiet tt-lcd-rc.service 2>/dev/null; then
    printf 'tt-lcd-rc.service is active and also targets this LCD.\n' >&2
    printf 'Stop it first with: systemctl --user stop tt-lcd-rc.service\n' >&2
    exit 1
fi

if [[ "$EUID" -ne 0 ]]; then
    if ! command -v sudo >/dev/null 2>&1; then
        printf 'sudo is required to access the LCD USB device.\n' >&2
        exit 1
    fi
    exec sudo -- "$SCRIPT_DIR/start.sh" "$CONFIG_FILE"
fi

if command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet ttlcd.service; then
    printf 'The ttlcd system service is already active; stop it with ./service-stop.sh first.\n' >&2
    exit 1
fi

if [[ -L "$PID_FILE" || -L "$LOG_FILE" ]]; then
    printf 'Refusing to use a symlink for the PID or log file.\n' >&2
    exit 1
fi

if [[ -e "$PID_FILE" ]]; then
    if [[ ! -f "$PID_FILE" ]]; then
        printf 'PID path is not a regular file: %s\n' "$PID_FILE" >&2
        exit 1
    fi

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

existing_pids="$(pgrep -f -- '(^|[[:space:]/])ttlcd[.]py([[:space:]]|$)' || true)"
if [[ -n "$existing_pids" ]]; then
    printf 'Another ttlcd.py process is already running (PID(s): %s).\n' "${existing_pids//$'\n'/, }" >&2
    exit 1
fi

if ! "$FLOCK" --nonblock "$LOCK_FILE" -c true; then
    printf 'Another ttlcd process holds %s; refusing to start a second instance.\n' "$LOCK_FILE" >&2
    exit 1
fi

if [[ -e "$LOG_FILE" && ! -f "$LOG_FILE" ]]; then
    printf 'Log path is not a regular file: %s\n' "$LOG_FILE" >&2
    exit 1
fi

touch "$LOG_FILE"
chmod 0644 "$LOG_FILE"

cd "$SCRIPT_DIR"
nohup "$FLOCK" --nonblock --no-fork "$LOCK_FILE" "$PYTHON" "$APP" -c "$CONFIG_FILE" >>"$LOG_FILE" 2>&1 </dev/null &
pid=$!
printf '%s\n' "$pid" > "$PID_FILE"

sleep 1
command_line="$(ps -p "$pid" -o args= 2>/dev/null || true)"
if [[ "$command_line" != *"$APP"* ]]; then
    rm -f "$PID_FILE"
    printf 'ttlcd exited during startup; check %s\n' "$LOG_FILE" >&2
    exit 1
fi

printf 'ttlcd started in the background (PID %s).\n' "$pid"
printf 'Log: %s\n' "$LOG_FILE"
