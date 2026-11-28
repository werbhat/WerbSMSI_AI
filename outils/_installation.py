# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Fonctions communes à outils/installer.py et outils/demarrer.py (bibliothèque standard seulement).

Ce module ne dépend d'aucun paquet installé : l'installateur l'utilise avant même que
l'environnement Python du kit (.venv) existe.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import socket
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
CONFIG = RACINE / "config" / "werbsmsi_ai.json"
LOCAL = RACINE / "config" / "local.json"
VENV = RACINE / ".venv"
PY_VENV = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
DONNEES = RACINE / "donnees"
PID_PASSERELLE = DONNEES / "passerelle.pid"
JOURNAL_PASSERELLE = DONNEES / "journaux" / "passerelle.log"
WINDOWS = os.name == "nt"

try:                                      # accents dans la console Windows
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8")
except AttributeError:
    pass


# ── affichage ────────────────────────────────────────────────────────────────
def ok(msg: str) -> None:
    print(f"  ✔ {msg}")


def avert(msg: str) -> None:
    print(f"  ⚠ {msg}")


def echec(msg: str) -> None:
    print(f"  ✖ {msg}")


def titre(msg: str) -> None:
    print(f"\n── {msg}")


# ── configuration (lecture brute, sans le paquet werbsmsi_ai) ─────────────────
def fusionner(base: dict, ajout: dict) -> dict:
    res = dict(base)
    for k, v in ajout.items():
        res[k] = fusionner(res[k], v) if isinstance(v, dict) and isinstance(res.get(k), dict) else v
    return res


def config() -> dict:
    c = json.loads(CONFIG.read_text(encoding="utf-8"))
    return fusionner(c, lire_local())


def lire_local() -> dict:
    return json.loads(LOCAL.read_text(encoding="utf-8")) if LOCAL.is_file() else {}


def ecrire_local(ajout: dict) -> None:
    d = fusionner(lire_local(), ajout)
    d.setdefault("note", "Réglages propres à cette installation (outils/installer.py). Jamais versionné.")
    LOCAL.write_bytes((json.dumps(d, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def chemin(relatif: str) -> Path:
    p = Path(relatif)
    return p if p.is_absolute() else (RACINE / p).resolve()


def passerelle() -> dict:
    return config().get("passerelle", {})


def fichiers_tls() -> dict[str, Path]:
    p = passerelle()
    d = chemin(p.get("tls_certificat", "donnees/certificats/passerelle.crt")).parent
    return {"ac": d / "ac_werbsmsi_ai.crt", "cert": chemin(p.get("tls_certificat", "donnees/certificats/passerelle.crt")),
            "cle": chemin(p.get("tls_cle", "donnees/certificats/passerelle.cle.pem")),
            "identite": chemin(p.get("identite", "donnees/identite/passerelle.cle.pem"))}


def adresse_locale() -> str:
    p = passerelle()
    hote = p.get("hote", "127.0.0.1")
    hote = "127.0.0.1" if hote in ("0.0.0.0", "::") else hote
    return f"https://{hote}:{int(p.get('port', 8443))}"


# ── certificat de l'autorité interne ─────────────────────────────────────────
def empreinte_sha1_pem(fichier: Path) -> str:
    """Empreinte SHA-1 (en majuscules) du certificat PEM : c'est le nom de l'entrée dans le magasin Windows."""
    pem = fichier.read_text(encoding="ascii")
    der = ssl.PEM_cert_to_DER_cert(pem)
    return hashlib.sha1(der).hexdigest().upper()


def certificat_approuve(fichier: Path) -> bool | None:
    """True / False sous Windows (magasin Root de l'utilisateur ou de la machine) ; None si non vérifiable."""
    if not fichier.is_file():
        return False
    if not WINDOWS:
        return None
    emp = empreinte_sha1_pem(fichier)
    cmd = (f"if ((Test-Path 'Cert:\\CurrentUser\\Root\\{emp}') -or (Test-Path 'Cert:\\LocalMachine\\Root\\{emp}'))"
           " { exit 0 } else { exit 1 }")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True)
    return r.returncode == 0


def approuver_certificat(fichier: Path) -> bool:
    """Ajoute l'autorité interne au magasin Root DE L'UTILISATEUR (sans droits d'administrateur).
    Windows affiche une fenêtre de confirmation : c'est l'utilisateur qui accepte."""
    r = subprocess.run(["certutil", "-user", "-addstore", "Root", str(fichier)], capture_output=True)
    return r.returncode == 0 and bool(certificat_approuve(fichier))


# ── réseau ───────────────────────────────────────────────────────────────────
def port_occupe(port: int, hote: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((hote, port)) == 0


def sante(delai: float = 5) -> tuple[str, dict]:
    """Interroge GET /sante de la passerelle en vérifiant son certificat avec l'autorité interne.
    Renvoie (état, détail) : 'ok', 'degrade', 'arretee' ou 'tls' (certificat refusé)."""
    ac = fichiers_tls()["ac"]
    ctx = ssl.create_default_context(cafile=str(ac)) if ac.is_file() else ssl.create_default_context()
    url = adresse_locale() + "/sante"
    try:
        with urllib.request.urlopen(url, timeout=delai, context=ctx) as r:
            return "ok", json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return "degrade", json.loads(e.read() or b"{}")
        except ValueError:
            return "degrade", {"http": e.code}
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLError):
            return "tls", {"erreur": str(e.reason)}
        return "arretee", {"erreur": str(e.reason)}
    except (OSError, ValueError) as e:
        return "arretee", {"erreur": str(e)}


def version_passerelle(delai: float = 5) -> dict:
    ac = fichiers_tls()["ac"]
    ctx = ssl.create_default_context(cafile=str(ac)) if ac.is_file() else ssl.create_default_context()
    try:
        with urllib.request.urlopen(adresse_locale() + "/version", timeout=delai, context=ctx) as r:
            return json.loads(r.read())
    except (OSError, ValueError):
        return {}


# ── processus ────────────────────────────────────────────────────────────────
def processus_vivant(pid: int) -> bool:
    if WINDOWS:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259                         # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def lancer_detache(args: list[str], journal: Path, pid: Path) -> int:
    journal.parent.mkdir(parents=True, exist_ok=True)
    options: dict = {}
    if WINDOWS:
        options["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    else:
        options["start_new_session"] = True
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    with journal.open("ab") as j:
        p = subprocess.Popen(args, stdout=j, stderr=j, stdin=subprocess.DEVNULL, cwd=str(RACINE), env=env, **options)
    pid.write_text(str(p.pid))
    return p.pid


def arreter_pid(pid_fichier: Path) -> int | None:
    if not pid_fichier.is_file():
        return None
    pid = int(pid_fichier.read_text().strip() or 0)
    if pid and processus_vivant(pid):
        if WINDOWS:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            os.kill(pid, 15)
    pid_fichier.unlink(missing_ok=True)
    return pid


# ── espaces WerbSMSI ─────────────────────────────────────────────────────────
FICHIER_COMPTES = "werbsmsi.comptes.json"


def espaces_detectes() -> list[Path]:
    """Espaces repérés à côté du kit (démo de WerbSMSI cloné à côté)."""
    env = RACINE.parent
    trouves = sorted(p.parent for p in (env / "WerbSMSI" / "demo").glob(f"*/{FICHIER_COMPTES}"))
    return trouves
