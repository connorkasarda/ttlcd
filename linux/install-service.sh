#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
PYTHON="$SCRIPT_DIR/.venv/bin/python"
APP="$SCRIPT_DIR/ttlcd.py"
UNIT_FILE="/etc/systemd/system/ttlcd.service"
FLOCK="$(command -v flock || true)"

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    printf 'Usage: %s [config.yaml]\n' "$0"
    exit 0
fi

CONFIG_FILE="${1:-$SCRIPT_DIR/config.yaml}"
if [[ "$CONFIG_FILE" != /* ]]; then
    CONFIG_FILE="$PWD/$CONFIG_FILE"
fi

if [[ ! -f "$CONFIG_FILE" || ! -x "$PYTHON" || ! -f "$APP" || -z "$FLOCK" ]]; then
    printf 'Missing configuration, virtual environment, ttlcd.py, or flock.\n' >&2
    exit 1
fi

if [[ "$EUID" -ne 0 ]]; then
    exec sudo -A -- "$SCRIPT_DIR/linux/install-service.sh" "$CONFIG_FILE"
fi

if [[ -L "$UNIT_FILE" ]]; then
    printf 'Refusing to replace a symlink: %s\n' "$UNIT_FILE" >&2
    exit 1
fi

unit_tmp="$(mktemp /etc/systemd/system/.ttlcd.service.XXXXXX)"
trap 'rm -f -- "$unit_tmp"' EXIT
cat > "$unit_tmp" <<EOF
# Managed by ttlcd linux/install-service.sh
[Unit]
Description=Thermaltake LCD Controller
After=local-fs.target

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
mv -f -- "$unit_tmp" "$UNIT_FILE"
trap - EXIT

systemctl daemon-reload
systemctl enable ttlcd.service
printf 'Installed and enabled ttlcd.service for boot.\n'
