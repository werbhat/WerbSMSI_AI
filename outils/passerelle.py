# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Démarre la passerelle WerbSMSI.AI (HTTPS si certificat configuré).

  python outils/passerelle.py [--config fichier.json]
"""
from __future__ import annotations

import argparse
import sys

import _chemins  # noqa: F401
import uvicorn
from werbsmsi_ai import config as C
from werbsmsi_ai.passerelle.app import creer_app


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config")
    a = ap.parse_args()
    cfg = C.charger(a.config)
    p = cfg.section("passerelle")
    app = creer_app(cfg)
    for alerte in app.state.etat.alertes:
        print(f"⚠ {alerte}", file=sys.stderr)
    for avert in app.state.etat.infos.get("avertissements", []):
        print(f"⚠ {avert}", file=sys.stderr)
    tls = {}
    if p.get("tls_certificat") and p.get("tls_cle"):
        cert, cle = cfg.chemin(p["tls_certificat"]), cfg.chemin(p["tls_cle"])
        if not cert.is_file() or not cle.is_file():
            print(f"Certificat TLS absent ({cert}) : python outils/identite.py initialiser", file=sys.stderr)
            return 1
        tls = {"ssl_certfile": str(cert), "ssl_keyfile": str(cle)}
    elif p.get("hote", "127.0.0.1") not in ("127.0.0.1", "localhost", "::1"):
        print("Écoute réseau sans certificat TLS refusée (roadmap §11 : HTTPS avec certificat interne).", file=sys.stderr)
        return 1
    uvicorn.run(app, host=p.get("hote", "127.0.0.1"), port=int(p.get("port", 8443)), log_level="warning",
                server_header=False, proxy_headers=False, **tls)
    return 0


if __name__ == "__main__":
    sys.exit(main())
