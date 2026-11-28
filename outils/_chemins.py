# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Rend le paquet sources/werbsmsi_ai importable depuis les outils en ligne de commande."""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE / "sources") not in sys.path:
    sys.path.insert(0, str(RACINE / "sources"))
try:                                      # affichage des accents dans la console Windows
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass
