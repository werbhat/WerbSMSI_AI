# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Démarrage, arrêt et état de WerbSMSI.AI (moteur + passerelle), après outils/install.py.

  python outils/service.py start                  contrôles, moteur, passerelle en arrière-plan, attente de /sante
  python outils/service.py foreground             idem, passerelle au premier plan (journal à l'écran, Ctrl+C)
  python outils/service.py stop [--keep-engine]   arrête la passerelle (et le moteur, sauf --keep-engine)
  python outils/service.py status                 ce que verra le portail, et pourquoi
  python outils/service.py restart                après un changement de configuration
  start.cmd / stop.cmd / status.cmd               mêmes commandes depuis la racine du kit (Windows)

Journal de la passerelle : donnees/journaux/passerelle.log.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _installation as K  # noqa: E402
import engine as MOT  # noqa: E402

PASSERELLE = K.RACINE / "outils" / "passerelle.py"
CAUSES = {
    "arretee": "passerelle arrêtée → le portail affiche « Indisponible — passerelle injoignable »",
    "tls": "certificat de la passerelle refusé : autorité interne non reconnue",
    "degrade": "passerelle démarrée en mode dégradé (/sante 503) → le portail affiche « état dégradé »",
}


def pid_passerelle() -> int | None:
    if not K.PID_PASSERELLE.is_file():
        return None
    pid = int(K.PID_PASSERELLE.read_text().strip() or 0)
    return pid if pid and K.processus_vivant(pid) else None


def controles() -> bool:
    """Bloquants avant démarrage : ce que l'installateur aurait dû mettre en place."""
    manque = []
    if not K.PY_VENV.is_file():
        manque.append("environnement Python (.venv)")
    if not MOT.binaire(False):
        manque.append("moteur (moteur/ollama-<version>/)")
    f = K.fichiers_tls()
    if not (f["cert"].is_file() and f["cle"].is_file() and f["identite"].is_file()):
        manque.append("identité et certificats (donnees/)")
    esp = K.passerelle().get("espace", "")
    if K.passerelle().get("authentification", "ticket") == "ticket" and not (esp and (K.chemin(esp) / K.FICHIER_COMPTES).is_file()):
        manque.append("espace WerbSMSI (passerelle.espace) : install.cmd --space \"<dossier qui contient werbsmsi.comptes.json>\"")
    if not K.chemin(K.config().get("index", {}).get("sqlite", "donnees/index.sqlite")).is_file():
        manque.append("index de la documentation")
    for m in manque:
        K.echec(f"manquant : {m}")
    if manque:
        print("  → lancer l'installateur : install.cmd  (ou python outils/install.py)")
    return not manque


def attendre_sante(secondes: int = 60) -> tuple[str, dict]:
    etat, detail = "arretee", {}
    for _ in range(secondes):
        etat, detail = K.sante(delai=2)
        if etat in ("ok", "degrade", "tls"):
            return etat, detail
        if K.PID_PASSERELLE.is_file() and not pid_passerelle():
            break                                   # processus terminé : erreur de démarrage
        time.sleep(1)
    return etat, detail


def demarrer(premier_plan: bool = False) -> int:
    print("WerbSMSI.AI — démarrage")
    if not controles():
        return 1
    K.titre("Moteur")
    if MOT.demarrer() != 0:
        return 1
    K.titre("Passerelle")
    deja = pid_passerelle()
    if deja or K.port_occupe(int(K.passerelle().get("port", 8443))):
        K.ok(f"déjà démarrée{f' (PID {deja})' if deja else ''} sur {K.adresse_locale()}")
    elif premier_plan:
        print(f"  passerelle sur {K.adresse_locale()} — Ctrl+C pour arrêter")
        return subprocess.call([str(K.PY_VENV), str(PASSERELLE)])
    else:
        pid = K.lancer_detache([str(K.PY_VENV), str(PASSERELLE)], K.JOURNAL_PASSERELLE, K.PID_PASSERELLE)
        print(f"  … démarrée (PID {pid}), chargement des modèles et de l'index")
    etat_, detail = attendre_sante()
    return bilan(etat_, detail)


def bilan(etat_: str, detail: dict) -> int:
    if etat_ == "ok":
        K.ok(f"passerelle prête sur {K.adresse_locale()}")
    else:
        K.echec(CAUSES.get(etat_, etat_))
        if etat_ == "degrade":
            v = K.version_passerelle()
            for alerte in v.get("alertes", []):
                print(f"      · {alerte}")
            if not v:
                print(f"      voir {K.JOURNAL_PASSERELLE}")
        elif etat_ == "arretee" and K.JOURNAL_PASSERELLE.is_file():
            fin = K.JOURNAL_PASSERELLE.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-5:]
            for ligne in fin:
                print(f"      {ligne}")
    approuve = K.certificat_approuve(K.fichiers_tls()["ac"])
    if approuve is False:
        K.echec("autorité interne non approuvée sur ce poste : Edge refusera la connexion (« Indisponible »)")
        print(f"      certutil -user -addstore Root \"{K.fichiers_tls()['ac']}\"   (ou : install.cmd)")
    elif approuve:
        K.ok("autorité interne approuvée sur ce poste")
    if etat_ == "ok" and approuve is not False:
        print("\nDans le portail : ⚙️ Administration › Assistant IA › Tester la passerelle, puis rouvrir l'espace.")
        return 0
    return 1


def arreter(garder_moteur: bool) -> int:
    print("WerbSMSI.AI — arrêt")
    pid = K.arreter_pid(K.PID_PASSERELLE)
    (K.ok if pid else K.avert)(f"passerelle arrêtée (PID {pid})" if pid else "aucune passerelle lancée par ce script")
    if not garder_moteur:
        MOT.arreter()
    print("Le portail affichera « Indisponible » ; il fonctionne normalement sans l'assistant.")
    return 0


def etat() -> int:
    print("WerbSMSI.AI — état")
    v = MOT.version()
    (K.ok if v else K.echec)(f"moteur {MOT.HOTE} : {'version ' + v if v else 'arrêté'}")
    pid = pid_passerelle()
    if pid:
        K.ok(f"processus de la passerelle : PID {pid}")
    e, d = K.sante(delai=3)
    esp = K.passerelle().get("espace") or "(non configuré)"
    print(f"  espace : {esp}")
    return bilan(e, d)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commun = argparse.ArgumentParser(add_help=False)
    commun.add_argument("--no-pause", action="store_true", help="lanceurs .cmd : ne pas attendre une touche à la fin")
    sp = ap.add_subparsers(dest="commande", required=True, metavar="{start,foreground,stop,status,restart}")
    sp.add_parser("start", parents=[commun], help="moteur et passerelle en arrière-plan, attente de /sante")
    sp.add_parser("foreground", parents=[commun], help="passerelle au premier plan, journal à l'écran (Ctrl+C)")
    p = sp.add_parser("stop", parents=[commun], help="arrête la passerelle et le moteur")
    p.add_argument("--keep-engine", dest="garder_moteur", action="store_true", help="laisse le moteur tourner")
    sp.add_parser("status", parents=[commun], help="ce que verra le portail, et pourquoi")
    sp.add_parser("restart", parents=[commun], help="redémarre la passerelle (après un changement de configuration)")
    a = ap.parse_args()
    if a.commande == "stop":
        return arreter(a.garder_moteur)
    if a.commande == "status":
        return etat()
    if a.commande == "restart":
        arreter(garder_moteur=True)
        time.sleep(1)
    return demarrer(premier_plan=a.commande == "foreground")


if __name__ == "__main__":
    sys.exit(main())
