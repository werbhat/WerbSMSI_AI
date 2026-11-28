# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Indexe le corpus : python outils/indexer.py [--simule] [--format sqlite|json|tous]"""
import sys

import _chemins  # noqa: F401
from werbsmsi_ai.indexation.indexer import main

if __name__ == "__main__":
    sys.exit(main())
