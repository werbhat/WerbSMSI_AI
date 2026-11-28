# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Préparation d'un kit pour clé USB, EN ZONE CONNECTÉE (roadmap §15.7, annexe F étapes 1 à 3).

  python outils/preparer_kit.py cles <opérateur>
        crée la clé de signature de l'opérateur (kits/cles/<opérateur>.cle.pem, chiffrée par mot de passe)
        et affiche la clé publique à enrôler dans config/politique_import.json › operateurs
  python outils/preparer_kit.py documents <dossier> --lot <id> --operateur <nom> --cle <pem> [--metadonnees meta.json]
  python outils/preparer_kit.py logiciels <dossier> --lot <id> --operateur <nom> --cle <pem>
        copie les fichiers, calcule les empreintes, écrit manifeste.json et sa signature dans kits/<lot>/

metadonnees.json : { "<chemin relatif>": { "titre", "editeur", "version", "date_publication",
                     "url_origine", "licence", "confiance", "type", "remplace", "themes": [], "referentiels_lies": [] } }
Ne télécharger que depuis l'origine officielle (site de l'éditeur), jamais un miroir.
La station blanche ajoute ensuite rapport_station_blanche.json à la racine du lot.
"""
from __future__ import annotations

import argparse
import getpass
import json
import shutil
import sys
from pathlib import Path

import _chemins  # noqa: F401
from werbsmsi_ai.sas import manifeste as MF

RACINE = _chemins.RACINE


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="commande", required=True)
    c = sp.add_parser("cles")
    c.add_argument("operateur")
    c.add_argument("--sans-mot-de-passe", action="store_true", help="essais uniquement")
    for nom in ("documents", "logiciels"):
        p = sp.add_parser(nom)
        p.add_argument("dossier")
        p.add_argument("--lot", required=True)
        p.add_argument("--operateur", required=True)
        p.add_argument("--cle", required=True)
        p.add_argument("--metadonnees")
        p.add_argument("--sortie", default=str(RACINE / "kits"))
        p.add_argument("--sans-mot-de-passe", action="store_true")
    a = ap.parse_args()

    if a.commande == "cles":
        f = RACINE / "kits" / "cles" / f"{a.operateur}.cle.pem"
        if f.exists():
            sys.exit(f"{f} existe déjà.")
        mdp = None if a.sans_mot_de_passe else getpass.getpass("Mot de passe de la clé : ").encode()
        pub = MF.generer_cles(f, mdp)
        print(f"Clé privée : {f}  (à conserver hors du système IA, jamais sur la clé USB)")
        print("À ajouter dans config/politique_import.json › operateurs :")
        print(json.dumps({"nom": a.operateur, "cle_publique": pub}, ensure_ascii=False))
        return 0

    src = Path(a.dossier)
    lot = Path(a.sortie) / a.lot
    if lot.exists():
        sys.exit(f"{lot} existe déjà.")
    shutil.copytree(src, lot / "fichiers")
    meta = json.loads(Path(a.metadonnees).read_text(encoding="utf-8")) if a.metadonnees else {}
    m = MF.construire(lot / "fichiers", lot=a.lot, type_lot=a.commande, operateur=a.operateur, metadonnees=meta)
    mdp = None if a.sans_mot_de_passe else getpass.getpass("Mot de passe de la clé : ").encode()
    MF.signer(m, MF.charger_cle_privee(Path(a.cle), mdp), lot)
    (lot / "README.txt").write_text(
        f"Lot {a.lot} ({a.commande}) préparé par {a.operateur} le {m['cree_le']}.\n"
        f"{len(m['fichiers'])} fichier(s) listés dans manifeste.json, signé dans manifeste.sig.\n"
        "Étape suivante : station blanche (antivirus multi-moteurs, type réel, formats), qui ajoute\n"
        "rapport_station_blanche.json ; puis import sur le système IA : python outils/sas.py importer <dossier>.\n",
        encoding="utf-8")
    print(f"✔ Lot prêt : {lot} ({len(m['fichiers'])} fichiers)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
