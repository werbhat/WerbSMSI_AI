# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Tableau des manques du corpus (roadmap §14.4 n° 12) : quoi écrire ensuite (fiche, skill, source).

  python outils/manques.py [--jours 30] [--seuil 0.03]

Lit les traces (donnees/traces/) et les retours 👍/👎 (donnees/journaux/retours.jsonl) :
- questions refusées (« je ne trouve pas ») et questions sans source ;
- questions dont le meilleur passage a un score faible (recherche incertaine) ;
- retours 👎 avec commentaire (et la question, si l'utilisateur l'a transmise) ;
regroupés par module des passages candidats. Aucune question n'est lue dans les traces :
seul le journal des questions (s'il est activé) ou un retour en contient le texte.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from datetime import datetime, timedelta, timezone

import _chemins  # noqa: F401
from werbsmsi_ai import config as C
from werbsmsi_ai.securite.journal import JournalRetours


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jours", type=int, default=30)
    ap.add_argument("--seuil", type=float, default=0.03, help="score RRF en dessous duquel la recherche est jugée faible")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    cfg = C.charger()
    j = cfg.section("journal")
    depuis = datetime.now(timezone.utc) - timedelta(days=a.jours)
    traces = []
    for f in sorted(cfg.chemin(j.get("traces", "donnees/traces")).glob("*.jsonl")):
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip():
                t = json.loads(l)
                if datetime.fromisoformat(t["le"]) >= depuis:
                    traces.append(t)
    retours = [r for r in JournalRetours(cfg.chemin(j.get("retours", "donnees/journaux/retours.jsonl"))).lire()
               if datetime.fromisoformat(r["le"]) >= depuis]

    par_module = collections.defaultdict(lambda: collections.Counter())
    for t in traces:
        mods = t.get("modules_candidats") or ["(aucun)"]
        for m in mods[:1]:
            par_module[m]["questions"] += 1
            par_module[m]["refus"] += bool(t.get("refus"))
            par_module[m]["sans_source"] += bool(t.get("sans_source"))
            par_module[m]["recherche_faible"] += (t.get("meilleur_score", 1) or 0) < a.seuil
    notes = collections.Counter(r["note"] for r in retours)
    negatifs = [r for r in retours if r["note"] == "-"]
    res = {"periode_jours": a.jours, "questions": len(traces),
           "refus": sum(1 for t in traces if t.get("refus")), "interrompues": sum(1 for t in traces if any(e["etape"] == "interrompu" for e in t["etapes"])),
           "retours": dict(notes), "par_module": {m: dict(c) for m, c in sorted(par_module.items(), key=lambda x: -x[1]["refus"] - x[1]["recherche_faible"])},
           "commentaires_negatifs": [{"le": r["le"][:10], "question": r.get("question", ""), "commentaire": r.get("commentaire", "")} for r in negatifs[-30:]]}
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    print(f"Période : {a.jours} jours — {res['questions']} questions, {res['refus']} refus, {res['interrompues']} interrompues, "
          f"retours 👍 {notes.get('+', 0)} / 👎 {notes.get('-', 0)}\n")
    print(f"{'Module (1er candidat)':28} {'questions':>9} {'refus':>6} {'sans source':>11} {'recherche faible':>16}")
    for m, c in res["par_module"].items():
        print(f"{m:28} {c.get('questions', 0):9} {c.get('refus', 0):6} {c.get('sans_source', 0):11} {c.get('recherche_faible', 0):16}")
    if negatifs:
        print("\nDerniers 👎 :")
        for r in res["commentaires_negatifs"][-10:]:
            print(f"  {r['le']}  {r['question'][:70]!r}  → {r['commentaire'][:80]}")
    print("\nÀ écrire en priorité : fiches ou skills pour les modules en tête de liste (refus et recherche faible).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
