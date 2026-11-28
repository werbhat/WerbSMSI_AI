# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Identité de la passerelle et certificat TLS interne (IA optionnelle, verrou 3).

  python outils/identite.py initialiser [--hote NOM …]   crée la clé d'identité et les certificats (une fois par installation)
  python outils/identite.py voir                         ce que l'administrateur du groupe déclare dans le portail
  python outils/identite.py verifier                     signe un défi et vérifie la signature (contrôle local)

Fichiers créés (hors dépôt, dans donnees/) :
  identite/passerelle.cle.pem          clé privée d'identité (ECDSA P-256) — ne quitte jamais le système IA
  certificats/ac_werbsmsi_ai.crt       certificat de l'autorité interne — à APPROUVER sur chaque poste utilisateur
  certificats/ac_werbsmsi_ai.cle.pem   clé de l'autorité — à ranger hors ligne après l'installation
  certificats/passerelle.crt / .cle.pem certificat HTTPS de la passerelle (127.0.0.1, localhost, werbsmsi-ai.interne)
"""
from __future__ import annotations

import argparse
import json
import secrets
import sys

import _chemins  # noqa: F401
from werbsmsi_ai import config as C
from werbsmsi_ai.securite import identite as I


def chemins(cfg):
    p = cfg.section("passerelle")
    return (cfg.chemin(p.get("identite", "donnees/identite/passerelle.cle.pem")),
            cfg.chemin(p.get("tls_certificat", "donnees/certificats/passerelle.crt")).parent)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("commande", choices=["initialiser", "voir", "verifier"])
    ap.add_argument("--hote", action="append", help="nom ou adresse supplémentaire du certificat")
    a = ap.parse_args()
    cfg = C.charger()
    f_id, d_cert = chemins(cfg)

    if a.commande == "initialiser":
        if f_id.exists():
            print(f"Identité déjà présente : {f_id}")
        else:
            I.Identite.creer(f_id)
            print(f"✔ Identité créée : {f_id}")
        if (d_cert / "passerelle.crt").exists():
            print(f"Certificats déjà présents : {d_cert}")
        else:
            f = I.creer_certificats(d_cert, I.HOTES_TLS + (a.hote or []))
            print(f"✔ Certificats créés dans {d_cert}")
            print(f"  À approuver sur chaque poste (sans droits d'administrateur, magasin de l'utilisateur) :")
            print(f"    certutil -user -addstore Root \"{f['ac_cert']}\"")
            print(f"  Puis ranger hors ligne la clé de l'autorité : {f['ac_cle']}")
        a.commande = "voir"

    if a.commande == "voir":
        if not f_id.exists():
            print("Aucune identité : python outils/identite.py initialiser")
            return 1
        idt = I.Identite.charger(f_id)
        print("À déclarer par l'administrateur du groupe (portail › Administration › Assistant IA) :")
        print(json.dumps({"cle_publique": idt.jwk, "empreinte": idt.empreinte}, ensure_ascii=False, indent=2))
        ac = d_cert / "ac_werbsmsi_ai.crt"
        if ac.exists():
            print(f"Empreinte du certificat de l'autorité interne : {I.empreinte_certificat(ac)}")
        return 0

    idt = I.Identite.charger(f_id)
    defi = I.b64u(secrets.token_bytes(32))
    r = idt.signer_defi(defi)
    ok = I.verifier_signature(r["cle_publique"], defi, r["signature"])
    print(f"{'✔' if ok else '✘'} signature du défi {'vérifiée' if ok else 'INVALIDE'} ({r['empreinte']})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
