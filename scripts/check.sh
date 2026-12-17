#!/usr/bin/env bash
# NetPulse যাচাই:  sudo bash scripts/check.sh
cd "$(dirname "$(readlink -f "$0")")/.." && exec python3 scripts/check.py "$@"
