# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Gestion des skills (roadmap §13.8).

  python outils/skills.py lister
  python outils/skills.py verifier [<nom>]                 forme, outils déclarés, empreintes du registre
  python outils/skills.py publier <nom> [--statut S]       calcule l'empreinte et inscrit au registre
                                                           (statut : brouillon, relecture, tests, publiee, retiree)
"""
from __future__ import annotations

import argparse
import sys

import _chemins  # noqa: F401
from werbsmsi_ai import config as C, skills as S
from werbsmsi_ai.securite.harness import charger_outils


def registre(cfg) -> S.Registre:
    s = cfg.section("skills")
    return S.Registre(cfg.chemin(s.get("dossier", "skills")), cfg.chemin(s.get("registre", "skills/registre.json")),
                      outils_connus=charger_outils()[0])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("commande", choices=["lister", "verifier", "publier"])
    ap.add_argument("nom", nargs="?")
    ap.add_argument("--statut", default="publiee", choices=S.STATUTS)
    a = ap.parse_args()
    cfg = C.charger()
    reg = registre(cfg)
    inscrits = {s["nom"]: s for s in reg.lire().get("skills", [])}
    dossiers = sorted(p.parent.name for p in reg.dossier.glob("*/SKILL.md"))

    if a.commande == "lister":
        for nom in sorted(set(dossiers) | set(inscrits)):
            i = inscrits.get(nom, {})
            print(f"{nom:28} {i.get('statut', 'non inscrite'):12} v{i.get('version', '?'):8} {i.get('proprietaire', '')}")
        return 0

    if a.commande == "verifier":
        ok = True
        for nom in [a.nom] if a.nom else dossiers:
            _, _, err = reg.controler_fichier(nom)
            i = inscrits.get(nom)
            if i and i.get("empreinte") != S.empreinte(reg.dossier / nom / "SKILL.md"):
                err.append("SKILL.md modifié depuis son inscription : republier après relecture")
            print(f"{'✔' if not err else '✘'} {nom}" + "".join(f"\n    - {e}" for e in err))
            ok &= not err
        return 0 if ok else 1

    if not a.nom:
        sys.exit("Préciser la skill à publier.")
    try:
        ins = reg.publier(a.nom, a.statut)
    except S.RefusSkill as e:
        print(f"✘ Publication refusée : {e}")
        return 1
    print(f"✔ {a.nom} v{ins['version']} inscrite au statut « {ins['statut']} » ({ins['empreinte'][:19]}…)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
