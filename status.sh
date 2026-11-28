#!/usr/bin/env sh
# WerbSMSI.AI – Développé par @WerbHat
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Kit non installé : ./install.sh"; exit 1; }
exec .venv/bin/python outils/service.py status "$@"
