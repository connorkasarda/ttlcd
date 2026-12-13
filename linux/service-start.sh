#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -gt 0 ]]; then
    printf 'Usage: %s\n' "$0" >&2
    exit 2
fi

if [[ "$EUID" -eq 0 ]]; then
    systemctl reset-failed ttlcd.service
    systemctl start ttlcd.service
else
    sudo -A systemctl reset-failed ttlcd.service
    sudo -A systemctl start ttlcd.service
fi
