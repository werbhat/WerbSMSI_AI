# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Contrôle et lecture du journal d'audit et des traces.

  python outils/journal.py verifier          intégrité de la chaîne d'empreintes du journal d'audit
  python outils/journal.py refus [N]         derniers refus du harness (outils, skills, authentification)
  python outils/journal.py traces [N]        dernières traces : temps par étape, passages retenus
"""
from __future__ import annotations

import json
import sys

import _chemins  # noqa: F401
from werbsmsi_ai import config as C
from werbsmsi_ai.securite.journal import JournalAudit


def main(argv) -> int:
    cfg = C.charger()
    j = cfg.section("journal")
    commande = argv[0] if argv else "verifier"
    n = int(argv[1]) if len(argv) > 1 else 20
    audit = JournalAudit(cfg.chemin(j.get("audit", "donnees/journaux/audit.jsonl")))
    if commande == "verifier":
        ok, lignes, msg = audit.verifier()
        print(f"{'✔' if ok else '✘'} {msg} ({lignes} lignes)")
        return 0 if ok else 1
    if commande == "refus":
        lignes = [json.loads(l) for l in audit.chemin.read_text(encoding="utf-8").splitlines() if l.strip()] \
            if audit.chemin.is_file() else []
        for e in [e for e in lignes if e.get("decision") == "refusé"][-n:]:
            print(f"{e['le']}  {e['action']:15} {e.get('utilisateur', e.get('ip', '')):15} {e.get('outil', e.get('skill', ''))}  → {e.get('motif')}")
        return 0
    if commande == "traces":
        dossier = cfg.chemin(j.get("traces", "donnees/traces"))
        fichiers = sorted(dossier.glob("*.jsonl"))
        lignes = [json.loads(l) for f in fichiers[-3:] for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
        for t in lignes[-n:]:
            etapes = " | ".join(f"{e['etape']} {e['duree_s']}s" for e in t["etapes"])
            print(f"{t['le']}  {t['id']}  total {t.get('total_s')}s  [{etapes}]")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
