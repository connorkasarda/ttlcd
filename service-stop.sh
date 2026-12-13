#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -gt 0 ]]; then
    printf 'Usage: %s\n' "$0" >&2
    exit 2
fi

if ! command -v systemctl >/dev/null 2>&1 || ! systemctl cat ttlcd.service >/dev/null 2>&1; then
    printf 'ttlcd.service is not installed.\n' >&2
    exit 1
fi

if [[ "$EUID" -eq 0 ]]; then
    systemctl stop ttlcd.service
else
    sudo -A systemctl stop ttlcd.service
fi
