#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
PYTHON="$SCRIPT_DIR/.venv/bin/python"
APP="$SCRIPT_DIR/ttlcd.py"
UNIT_DIR="/etc/systemd/system"
UNIT_FILE="$UNIT_DIR/ttlcd.service"
ROOT_MODE=0

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    printf 'Usage: %s [config.yaml]\n' "$0"
    exit 0
fi

if [[ "${1:-}" == "--root" ]]; then
    ROOT_MODE=1
    shift
fi

CONFIG_FILE="${1:-$SCRIPT_DIR/config.yaml}"

if [[ "$#" -gt 1 ]]; then
    printf 'Usage: %s [config.yaml]\n' "$0" >&2
    exit 2
fi

if [[ "$CONFIG_FILE" != /* ]]; then
    CONFIG_FILE="$PWD/$CONFIG_FILE"
fi

if [[ ! -f "$CONFIG_FILE" ]]; then
    printf 'Configuration file not found: %s\n' "$CONFIG_FILE" >&2
    exit 1
fi

if [[ ! -x "$PYTHON" || ! -f "$APP" ]] || ! command -v systemctl >/dev/null 2>&1; then
    printf 'Expected .venv/bin/python, ttlcd.py, and systemctl in %s\n' "$SCRIPT_DIR" >&2
    exit 1
fi

FLOCK="$(command -v flock || true)"
if [[ -z "$FLOCK" ]]; then
    printf 'flock is required to prevent concurrent manual and service instances.\n' >&2
    exit 1
fi

for path in "$SCRIPT_DIR" "$PYTHON" "$APP" "$CONFIG_FILE" "$FLOCK"; do
    if [[ ! "$path" =~ ^/[A-Za-z0-9_./-]+$ ]]; then
        printf 'Systemd service paths must contain only letters, numbers, /, ., _, and -: %s\n' "$path" >&2
        exit 1
    fi
done

if ! "$PYTHON" - "$CONFIG_FILE" <<'PY'
import sys
import yaml

with open(sys.argv[1], encoding="utf-8") as config_file:
    config = yaml.safe_load(config_file)

if not isinstance(config, dict):
    raise SystemExit("Configuration must contain a YAML mapping")
if config.get("daemon", False):
    raise SystemExit("Set daemon: false; systemd manages the service process")
PY
then
    exit 1
fi

if [[ "$EUID" -ne 0 ]]; then
    if systemctl --user is-enabled --quiet tt-lcd-rc.service || systemctl --user is-active --quiet tt-lcd-rc.service; then
        systemctl --user disable --now tt-lcd-rc.service
        printf 'Disabled the competing tt-lcd-rc.service user unit.\n'
    fi

    if ! command -v sudo >/dev/null 2>&1; then
        printf 'sudo is required to install a system service.\n' >&2
        exit 1
    fi
    exec sudo -A -- "$SCRIPT_DIR/install-service.sh" --root "$CONFIG_FILE"
fi

if [[ "$ROOT_MODE" -ne 1 ]]; then
    printf 'Run this installer as your normal user; it will request sudo when needed.\n' >&2
    exit 1
fi

if [[ -e "$UNIT_FILE" && ! -L "$UNIT_FILE" ]] && ! grep -Fq '# Managed by ttlcd install-service.sh' "$UNIT_FILE"; then
    printf 'Refusing to overwrite an unmanaged unit: %s\n' "$UNIT_FILE" >&2
    exit 1
fi

if [[ -L "$UNIT_FILE" ]]; then
    printf 'Refusing to replace a symlink: %s\n' "$UNIT_FILE" >&2
    exit 1
fi

unit_tmp="$(mktemp "$UNIT_DIR/.ttlcd.service.XXXXXX")"
trap 'rm -f -- "$unit_tmp"' EXIT
cat > "$unit_tmp" <<EOF
# Managed by ttlcd install-service.sh
[Unit]
Description=Thermaltake LCD Controller
After=local-fs.target
StartLimitIntervalSec=300
StartLimitBurst=5

[Service]
Type=simple
User=root
WorkingDirectory=$SCRIPT_DIR
Environment=PYTHONUNBUFFERED=1
ExecStart=$FLOCK --nonblock --no-fork /run/lock/ttlcd.lock $PYTHON $APP -c $CONFIG_FILE
Restart=on-failure
RestartSec=10
TimeoutStopSec=45
KillSignal=SIGTERM
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
chmod 0644 "$unit_tmp"
chown root:root "$unit_tmp"
mv -f -- "$unit_tmp" "$UNIT_FILE"
trap - EXIT

systemctl daemon-reload
systemctl enable ttlcd.service
printf 'Installed and enabled ttlcd.service for boot. It was not started now.\n'
printf 'Start it with: %s/service-start.sh\n' "$SCRIPT_DIR"
