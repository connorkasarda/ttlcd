#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -gt 0 ]]; then
    printf 'Usage: %s\n' "$0" >&2
    exit 2
fi

if ! command -v systemctl >/dev/null 2>&1 || ! systemctl cat ttlcd.service >/dev/null 2>&1; then
    printf 'ttlcd.service is not installed; run ./install-service.sh first.\n' >&2
    exit 1
fi

if [[ "$EUID" -eq 0 ]]; then
    systemctl reset-failed ttlcd.service
    systemctl start ttlcd.service
else
    sudo -A systemctl reset-failed ttlcd.service
    sudo -A systemctl start ttlcd.service
fi
