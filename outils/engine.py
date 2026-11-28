# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Pilote le moteur Ollama confiné dans le dossier moteur/ du module (poste ou serveur sans conteneur).

Isolation de l'hôte :
- binaire portable (moteur/ollama-<version>/), aucune installation ni service Windows ;
- modèles dans moteur/modeles (OLLAMA_MODELS) ;
- profil (clés, historique) dans moteur/home (USERPROFILE / HOME redirigés) ;
- écoute sur 127.0.0.1:11435 uniquement (port distinct du port par défaut) ;
- pas de fonctions « cloud », pas d'historique.

  python outils/engine.py start | stop | status | pull <modèle> | list

Le binaire est installé par outils/install.py (archive officielle) ; il n'est jamais versionné.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
MOTEUR = RACINE / "moteur"
PID = MOTEUR / "ollama.pid"
HOTE = os.environ.get("WERBSMSI_AI_HOTE_MOTEUR", "127.0.0.1:11435")
try:                                      # accents dans la console Windows
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass


def binaire(obligatoire: bool = True) -> Path | None:
    nom = "ollama.exe" if os.name == "nt" else "ollama"
    candidats = sorted(list(MOTEUR.glob(f"ollama-*/{nom}")) + list(MOTEUR.glob(f"ollama-*/bin/{nom}")),
                       key=lambda p: [int(x) if x.isdigit() else 0 for x in p.relative_to(MOTEUR).parts[0][7:].split(".")])
    if not candidats:
        if not obligatoire:
            return None
        sys.exit(f"Aucun binaire Ollama dans {MOTEUR} (attendu : moteur/ollama-<version>/{nom}) : python outils/install.py")
    return candidats[-1]


def environnement() -> dict:
    env = dict(os.environ)
    home = MOTEUR / "home"
    home.mkdir(parents=True, exist_ok=True)
    (MOTEUR / "modeles").mkdir(parents=True, exist_ok=True)
    env.update({"OLLAMA_HOST": HOTE, "OLLAMA_MODELS": str(MOTEUR / "modeles"), "HOME": str(home),
                "USERPROFILE": str(home), "OLLAMA_NO_CLOUD": "1", "OLLAMA_NOHISTORY": "1",
                "OLLAMA_KEEP_ALIVE": "30m", "OLLAMA_ORIGINS": "http://127.0.0.1"})
    for proxy in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        env.pop(proxy, None)
    return env


def version() -> str | None:
    try:
        with urllib.request.urlopen(f"http://{HOTE}/api/version", timeout=2) as r:
            return json.loads(r.read()).get("version")
    except OSError:
        return None


def demarrer() -> int:
    if version():
        print(f"Moteur déjà démarré sur {HOTE} (version {version()}).")
        return 0
    journal = (MOTEUR / "serve.log").open("ab")
    options = {}
    if os.name == "nt":
        options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        options["start_new_session"] = True
    p = subprocess.Popen([str(binaire()), "serve"], env=environnement(), stdout=journal, stderr=journal,
                         stdin=subprocess.DEVNULL, cwd=str(MOTEUR), **options)
    PID.write_text(str(p.pid))
    for _ in range(30):
        if version():
            print(f"Moteur démarré sur {HOTE} (version {version()}, PID {p.pid}).")
            return 0
        time.sleep(1)
    print("Le moteur ne répond pas : voir moteur/serve.log.")
    return 1


def arreter() -> int:
    if not PID.is_file():
        print("Aucun moteur lancé par ce module (pas de moteur/ollama.pid).")
        return 0
    pid = int(PID.read_text())
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.kill(pid, 15)
        except ProcessLookupError:
            pass
    PID.unlink(missing_ok=True)
    print(f"Moteur arrêté (PID {pid}).")
    return 0


def etat() -> int:
    v = version()
    print(f"Moteur {HOTE} : {'démarré, version ' + v if v else 'arrêté'}")
    print(f"Binaire : {binaire(False) or 'absent'}")
    return 0 if v else 1


def ollama(*args: str) -> int:
    return subprocess.call([str(binaire()), *args], env=environnement())


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="commande", required=True, metavar="{start,stop,status,pull,list}")
    sp.add_parser("start", help="démarre le moteur (arrière-plan)")
    sp.add_parser("stop", help="arrête le moteur lancé par ce module")
    sp.add_parser("status", help="état du moteur")
    p = sp.add_parser("pull", help="télécharge un modèle (zone connectée uniquement)")
    p.add_argument("modele")
    sp.add_parser("list", help="modèles présents dans le moteur")
    a = ap.parse_args(argv)
    if a.commande == "start":
        return demarrer()
    if a.commande == "stop":
        return arreter()
    if a.commande == "status":
        return etat()
    if a.commande == "list":
        return ollama("list")
    return ollama("pull", a.modele)


if __name__ == "__main__":
    sys.exit(main())
