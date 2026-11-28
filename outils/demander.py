# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Pose une question en ligne de commande (roadmap §17 phase 1 : preuve de concept hors portail).

  python outils/demander.py "Que demande la mesure NIS2 1.1-EI/EE ?"
  python outils/demander.py --sources "…"        affiche aussi les passages retenus et leurs scores
  python outils/demander.py --json "…"           recherche de phase 1 (index.json, cosinus en mémoire)
  python outils/demander.py --sans-rag "…"       le modèle seul, sans documentation (comparaison)
  python outils/demander.py --simule "…"         moteur simulé, sans modèle
"""
from __future__ import annotations

import argparse
import sys

import _chemins  # noqa: F401
from werbsmsi_ai import config as C, fabrique, moteur as M
from werbsmsi_ai.contexte.prompt import Assembleur
from werbsmsi_ai.recherche.hybride import RechercheJSON


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question")
    ap.add_argument("--sources", action="store_true")
    ap.add_argument("--json", action="store_true", help="index.json (phase 1)")
    ap.add_argument("--sans-rag", action="store_true")
    ap.add_argument("--simule", action="store_true")
    ap.add_argument("--config")
    a = ap.parse_args()
    cfg = C.charger(a.config, {"moteur": {"type": "simule"}} if a.simule else None)
    moteur = M.creer(cfg.section("moteur"))

    if a.sans_rag:
        r = moteur.chat([{"role": "user", "content": a.question}])
        print(r["texte"])
        print(f"\n— sans documentation · {r['stats']}")
        return 0

    if a.json:
        rech = RechercheJSON(cfg.chemin(cfg.section("index")["json"]), moteur)
        passages = rech.rechercher(a.question, n=cfg.section("recherche").get("passages", 5))
        messages, budget = Assembleur(cfg.section("contexte")).construire(a.question, passages)
        if a.sources:
            for p in passages:
                print(f"  {p['score']:.3f}  {p['etiquette']}  ({p['source']})")
            print()
        texte, stats = "", {}
        for ev in moteur.chat_flux(messages):
            if ev["type"] == "texte":
                print(ev["texte"], end="", flush=True)
            elif ev["type"] == "fin":
                stats = ev["stats"]
        print(f"\n\n— phase 1 (index.json) · {stats}")
        return 0

    assistant, etat = fabrique.construire(cfg, moteur)
    for alerte in etat.alertes:
        print(f"⚠ {alerte}", file=sys.stderr)
    if assistant is None:
        return 1
    for ev in assistant.repondre_flux(a.question):
        t = ev["type"]
        if t == "sources" and a.sources:
            for s in ev["sources"]:
                print(f"  {s['score']:.4f}  {s['etiquette']}  ({s['source']})")
            print()
        elif t == "texte":
            print(ev["texte"], end="", flush=True)
        elif t == "erreur":
            print(f"\n✘ {ev['message']}", file=sys.stderr)
            return 1
        elif t == "fin":
            print(f"\n\n— trace {ev['trace']} · {ev['stats']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
