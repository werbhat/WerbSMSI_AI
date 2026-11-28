#!/usr/bin/env sh
# WerbSMSI.AI – Développé par @WerbHat
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Kit non installé : ./installer.sh"; exit 1; }
exec .venv/bin/python outils/demarrer.py demarrer "$@"
