# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Registre des modèles et retour arrière (roadmap §14.4 n° 14).

  python outils/modeles.py lister
  python outils/modeles.py inscrire <nom> <role> [--usage "…"] [--licence "…"]   lit l'empreinte dans le moteur
  python outils/modeles.py activer <role> <nom>    met le modèle en service (registre + configuration)
  python outils/modeles.py retour <role>           revient au modèle précédent
  python outils/modeles.py scores <nom> <fichier>  enregistre les scores d'une évaluation (evaluation/evaluer.py)

Un modèle n'est activé qu'après passage du jeu d'évaluation ; l'index doit être
reconstruit après un changement de modèle d'EMBEDDING.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date

import _chemins  # noqa: F401
from werbsmsi_ai import config as C, moteur as M

CLE_CONFIG = {"chat": "modele_chat", "embedding": "modele_embedding"}


def lire(f):
    return json.loads(f.read_text(encoding="utf-8"))


def ecrire(f, d):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(f)


def activer(cfg, reg, role, nom, motif):
    if not any(m["nom"] == nom and m["role"] == role for m in reg["modeles"]):
        sys.exit(f"{nom} n'est pas inscrit pour le rôle {role}.")
    ancien = reg["actif"].get(role)
    reg["actif"][role] = nom
    reg["historique"].append({"le": date.today().isoformat(), "role": role, "de": ancien, "vers": nom, "motif": motif})
    fc = cfg.chemin("config/werbsmsi_ai.json")
    c = lire(fc)
    c["moteur"][CLE_CONFIG[role]] = nom
    ecrire(fc, c)
    print(f"✔ {role} : {ancien} → {nom}" + (" — réindexer (outils/indexer.py)" if role == "embedding" else ""))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("commande", choices=["lister", "inscrire", "activer", "retour", "scores"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--usage", default="")
    ap.add_argument("--licence", default="à vérifier")
    a = ap.parse_args()
    cfg = C.charger()
    f = cfg.chemin("config/modeles.json")
    reg = lire(f)

    if a.commande == "lister":
        for m in reg["modeles"]:
            actif = "●" if reg["actif"].get(m["role"]) == m["nom"] else " "
            print(f"{actif} {m['role']:9} {m['nom']:28} {m.get('empreinte', '')[:19]}…  {json.dumps(m.get('scores', {}), ensure_ascii=False)}")
        return 0
    if a.commande == "inscrire":
        nom, role = a.args[:2]
        emp = M.creer(cfg.section("moteur")).modeles_installes().get(nom)
        if not emp:
            sys.exit(f"{nom} n'est pas installé dans le moteur.")
        reg["modeles"] = [m for m in reg["modeles"] if m["nom"] != nom] + [
            {"nom": nom, "role": role, "usage": a.usage, "moteur": cfg.section("moteur").get("type"), "empreinte": emp,
             "licence": a.licence, "ajoute_le": date.today().isoformat(), "scores": {}}]
        print(f"✔ {nom} inscrit ({emp[:19]}…)")
    elif a.commande == "activer":
        activer(cfg, reg, a.args[0], a.args[1], "activation manuelle")
    elif a.commande == "retour":
        role = a.args[0]
        prec = next((h["de"] for h in reversed(reg["historique"]) if h["role"] == role and h["de"]), None)
        if not prec:
            sys.exit(f"Aucun modèle précédent pour le rôle {role}.")
        activer(cfg, reg, role, prec, "retour arrière")
    elif a.commande == "scores":
        nom, fichier = a.args[:2]
        scores = lire(C.Path(fichier)).get("synthese", {})
        for m in reg["modeles"]:
            if m["nom"] == nom:
                m["scores"] = {**scores, "le": date.today().isoformat()}
        print(f"✔ scores enregistrés pour {nom}")
    ecrire(f, reg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
