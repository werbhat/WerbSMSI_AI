# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Sas d'import des sources externes, SUR LE SYSTÈME IA (roadmap §15.3 à §15.5, annexe F étapes 7 à 9).

  python outils/sas.py importer <dossier du lot sur la clé>      quarantaine (signature, empreintes, station blanche)
  python outils/sas.py controler <lot>                           extraction isolée + contrôles automatiques
  python outils/sas.py lister                                    lots et sources (✔ / ⚠ / ✘)
  python outils/sas.py voir <lot>                                détail des contrôles et fiches pré-remplies
  python outils/sas.py valider <lot> <fichier> --validateur "Nom" --confiance officielle|interne|tiers
                           [--droits tous|groupe|site:CODE|role:rssi] [--id …] [--titre …] [--remplace <id>]
  python outils/sas.py rejeter <lot> <fichier> --motif "…" --par "Nom"
  python outils/sas.py retirer <id> --motif "…" --par "Nom"
  python outils/sas.py integrite                                 empreintes des originaux publiés

Après une validation ou un retrait : python outils/indexer.py
"""
from __future__ import annotations

import argparse
import json
import sys

import _chemins  # noqa: F401
from werbsmsi_ai import config as C
from werbsmsi_ai.sas import circuit as K
from werbsmsi_ai.sas.externe import lire_registre
from werbsmsi_ai.securite.journal import JournalAudit


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("commande", choices=["importer", "controler", "lister", "voir", "valider", "rejeter", "retirer", "integrite"])
    ap.add_argument("args", nargs="*")
    for opt in ("--validateur", "--confiance", "--droits", "--id", "--titre", "--remplace", "--motif", "--par", "--config"):
        ap.add_argument(opt)
    a = ap.parse_args()
    cfg = C.charger(a.config)
    journal = JournalAudit(cfg.chemin(cfg.section("journal").get("audit", "donnees/journaux/audit.jsonl")))
    try:
        if a.commande == "importer":
            print(f"✔ Lot {K.importer(cfg, a.args[0], journal)} en quarantaine. Suite : outils/sas.py controler <lot>")
        elif a.commande == "controler":
            etat = K.controler(cfg, a.args[0], journal)
            for f, e in etat["fichiers"].items():
                print(f"{ {'ok': '✔', 'alerte': '⚠', 'rejet': '✘'}.get(e.get('bilan'), '?') } {f} → {e['statut']}")
        elif a.commande == "lister":
            d = K._dirs(cfg)
            for etat in ("quarantaine", "a_valider", "rejets"):
                for lot in sorted(p.name for p in d[etat].iterdir() if p.is_dir()):
                    print(f"[{etat}] {lot}")
            for s in lire_registre(cfg)["sources"]:
                print(f"  source {s['id']:40} {s['statut']:10} {s.get('confiance', ''):10} {s.get('editeur', '')} – {s.get('titre', '')}")
        elif a.commande == "voir":
            etat = json.loads((K._dirs(cfg)["a_valider"] / a.args[0] / "etat.json").read_text(encoding="utf-8"))
            print(json.dumps(etat, ensure_ascii=False, indent=2))
        elif a.commande == "valider":
            compl = {k: v for k, v in (("id", a.id), ("titre", a.titre), ("remplace", a.remplace)) if v}
            f = K.valider(cfg, a.args[0], a.args[1], journal, validateur=a.validateur or "", confiance=a.confiance or "",
                          droits=a.droits or "tous", complements=compl)
            print(f"✔ Source {f['id']} publiée ({f['confiance']}). Réindexer : python outils/indexer.py")
        elif a.commande == "rejeter":
            K.rejeter(cfg, a.args[0], a.args[1], journal, motif=a.motif or "", par=a.par or "")
            print("✔ Fichier rejeté.")
        elif a.commande == "retirer":
            K.retirer(cfg, a.args[0], journal, motif=a.motif or "", par=a.par or "")
            print("✔ Source retirée. Réindexer : python outils/indexer.py")
        elif a.commande == "integrite":
            ecarts = K.verifier_integrite(cfg, journal)
            print("✔ Empreintes conformes." if not ecarts else f"✘ Sources retirées (empreinte) : {', '.join(ecarts)}")
            return 1 if ecarts else 0
    except K.ErreurSas as e:
        print(f"✘ {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
