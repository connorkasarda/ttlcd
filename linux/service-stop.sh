#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -gt 0 ]]; then
    printf 'Usage: %s\n' "$0" >&2
    exit 2
fi

if [[ "$EUID" -eq 0 ]]; then
    systemctl stop ttlcd.service
else
    sudo -A systemctl stop ttlcd.service
fi
