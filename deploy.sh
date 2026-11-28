#!/usr/bin/env sh
# WerbSMSI.AI – Développé par @WerbHat
set -e
cd "$(dirname "$0")"
exec python3 outils/deploy_ui.py "$@"
