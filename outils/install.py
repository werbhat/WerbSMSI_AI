# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Assistant d'installation et de mise en service de WerbSMSI.AI (docs/installation.md).

  python outils/install.py                       installation guidée (pose les questions nécessaires)
  python outils/install.py --check            diagnostic seul : ne modifie rien
  install.cmd  /  ./install.sh                 mêmes commandes, depuis la racine du kit

Chaque étape est rejouable : ce qui est déjà en place est seulement vérifié.

  1. prérequis       Python ≥ 3.11 64 bits, mémoire, disque, ports, dépôt WerbSMSI à côté du kit
  2. environnement   .venv + dépendances figées (requirements.txt) ; hors ligne : --packages <dossier>
  3. moteur          Ollama portable dans moteur/ ; --engine-archive <zip> (hors ligne) ou --download-engine
  4. modèles         modèles actifs du registre ; --models <dossier> (hors ligne) ou --download-models
  5. identité        clé d'identité de la passerelle, autorité interne, certificat HTTPS (donnees/)
  6. espace          dossier de l'espace WerbSMSI (werbsmsi.comptes.json) : --space <dossier>
  7. index           index de la documentation (≈ 15 min sur processeur la première fois) ; --skip-index
  8. certificat      approbation de l'autorité interne sur ce poste ; --trust-certificate

Aucun téléchargement sans --download-… ; aucune modification du magasin de certificats sans
confirmation (question posée, ou --trust-certificate).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _installation as K  # noqa: E402

PYTHON_MIN = (3, 11)
VERSION_MOTEUR = "0.40.17"            # version qualifiée (config/modeles.json › moteur)
DEPOT_MOTEUR = "https://github.com/ollama/ollama/releases/download"
ARCHIVES_MOTEUR = {"Windows": ["ollama-windows-amd64.zip"],
                   "Linux": ["ollama-linux-amd64.tgz", "ollama-linux-amd64.tar.zst"]}
TAMPON_DEPENDANCES = K.VENV / ".werbsmsi_ai_requirements.sha256"


def options() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", dest="verifier", action="store_true", help="diagnostic seul, aucune modification")
    ap.add_argument("--space", dest="espace", metavar="DIR", help="dossier de l'espace WerbSMSI (contient werbsmsi.comptes.json)")
    ap.add_argument("--packages", dest="paquets", metavar="DIR", help="dossier de paquets Python (installation hors ligne)")
    ap.add_argument("--engine-archive", dest="archive_moteur", metavar="FILE", help="archive officielle d'Ollama déjà téléchargée (hors ligne)")
    ap.add_argument("--download-engine", dest="telecharger_moteur", action="store_true", help=f"télécharge Ollama {VERSION_MOTEUR} (zone connectée)")
    ap.add_argument("--engine-version", dest="version_moteur", metavar="VERSION", default=VERSION_MOTEUR,
                    help=f"version d'Ollama à télécharger (défaut : {VERSION_MOTEUR}, version qualifiée)")
    ap.add_argument("--models", dest="modeles", metavar="DIR", help="dossier de modèles d'un autre moteur (blobs/ et manifests/), hors ligne")
    ap.add_argument("--download-models", dest="telecharger_modeles", action="store_true", help="télécharge les modèles actifs (zone connectée)")
    ap.add_argument("--skip-index", dest="sans_index", action="store_true", help="ne construit pas l'index (à faire plus tard)")
    ap.add_argument("--trust-certificate", dest="approuver_certificat", action="store_true", help="approuve l'autorité interne sans question")
    ap.add_argument("--non-interactive", dest="non_interactif", action="store_true", help="ne pose aucune question")
    ap.add_argument("--no-pause", action="store_true", help="lanceur install.cmd : ne pas attendre une touche à la fin")
    ap.add_argument("--continue", dest="suite", action="store_true", help=argparse.SUPPRESS)   # relance dans .venv
    return ap.parse_args()


def demander(a, question: str) -> bool:
    if a.non_interactif or a.verifier or not sys.stdin.isatty():
        return False
    return input(f"  ? {question} [o/N] ").strip().lower() in ("o", "oui", "y", "yes")


def dans_venv() -> bool:
    return Path(sys.prefix).resolve() == K.VENV.resolve()


# ── 1. prérequis ─────────────────────────────────────────────────────────────
def memoire_go() -> float | None:
    try:
        if K.WINDOWS:
            import ctypes

            class Etat(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            e = Etat()
            e.dwLength = ctypes.sizeof(Etat)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
            return e.ullTotalPhys / 2**30
        for ligne in Path("/proc/meminfo").read_text().splitlines():
            if ligne.startswith("MemTotal:"):
                return int(ligne.split()[1]) / 2**20
    except (OSError, AttributeError, ValueError):
        return None
    return None


def prerequis(a) -> bool:
    K.titre("1. Prérequis")
    bon = True
    v = sys.version_info
    if v < PYTHON_MIN:
        K.echec(f"Python {v.major}.{v.minor} : {PYTHON_MIN[0]}.{PYTHON_MIN[1]} ou plus récent requis (python.org)")
        bon = False
    elif sys.maxsize <= 2**32:
        K.echec("Python 32 bits : installer la version 64 bits")
        bon = False
    else:
        K.ok(f"Python {v.major}.{v.minor}.{v.micro} 64 bits ({platform.system()} {platform.release()})")
    m = memoire_go()
    if m is None:
        K.avert("mémoire non mesurée")
    elif m < 8:
        K.avert(f"mémoire {m:.0f} Go : 8 Go au minimum, 16 Go conseillés (modèle de développement qwen2.5:3b)")
    else:
        K.ok(f"mémoire {m:.0f} Go")
    libre = shutil.disk_usage(K.RACINE).free / 2**30
    (K.ok if libre >= 8 else K.avert)(f"disque libre {libre:.0f} Go (≈ 6 Go pour le moteur et les modèles de développement)")
    for port, role in ((int(K.passerelle().get("port", 8443)), "passerelle"), (11435, "moteur")):
        if K.port_occupe(port):
            K.avert(f"port {port} ({role}) déjà utilisé : normal si WerbSMSI.AI tourne déjà, sinon libérer le port")
        else:
            K.ok(f"port {port} ({role}) libre")
    racine_env = K.chemin(K.config().get("corpus", {}).get("racine_env", ".."))
    if (racine_env / "WerbSMSI" / "portail" / "guides").is_dir() or (racine_env / "WerbSMSI" / "modules").is_dir():
        K.ok(f"dépôt WerbSMSI trouvé à côté du kit ({racine_env / 'WerbSMSI'}) : source de l'index")
    else:
        K.avert(f"dépôt WerbSMSI absent de {racine_env} : cloner WerbSMSI À CÔTÉ de WerbSMSI_AI, sinon l'index sera vide")
    if "SynologyDrive" in str(K.RACINE) or "OneDrive" in str(K.RACINE):
        K.avert("kit dans un dossier synchronisé : exclure moteur/ et donnees/ de la synchronisation (≈ 3 Go)")
    return bon


# ── 2. environnement Python ──────────────────────────────────────────────────
def empreinte_dependances() -> str:
    return hashlib.sha256((K.RACINE / "requirements.txt").read_bytes()).hexdigest()


def environnement(a) -> bool:
    K.titre("2. Environnement Python (.venv)")
    a_jour = K.PY_VENV.is_file() and TAMPON_DEPENDANCES.is_file() \
        and TAMPON_DEPENDANCES.read_text().strip() == empreinte_dependances()
    if not a_jour and K.PY_VENV.is_file() and not TAMPON_DEPENDANCES.is_file():   # .venv créé à la main
        a_jour = subprocess.call([str(K.PY_VENV), "-c", "import fastapi, uvicorn, cryptography, sqlite_vec, httpx"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
        if a_jour and not a.verifier:
            TAMPON_DEPENDANCES.write_text(empreinte_dependances())
    if a_jour:
        K.ok(f"environnement à jour ({K.VENV})")
        return True
    if a.verifier:
        K.echec("environnement absent ou dépendances à installer")
        return False
    if not K.PY_VENV.is_file():
        print("  … création de .venv")
        if subprocess.call([sys.executable, "-m", "venv", str(K.VENV)]) != 0:
            K.echec("création de l'environnement impossible")
            return False
    cmd = [str(K.PY_VENV), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(K.RACINE / "requirements.txt")]
    if a.paquets:
        cmd[4:4] = ["--no-index", "--find-links", str(Path(a.paquets).resolve())]
    print("  … installation des dépendances figées" + (" (hors ligne)" if a.paquets else ""))
    if subprocess.call(cmd) != 0:
        K.echec("installation des dépendances en échec (hors ligne : --packages <dossier>, voir docs/installation.md §5)")
        return False
    TAMPON_DEPENDANCES.write_text(empreinte_dependances())
    K.ok("dépendances installées")
    return True


# ── 3. moteur ────────────────────────────────────────────────────────────────
def extraire(archive: Path, cible: Path) -> None:
    """Extraction sans sortie du dossier cible (protection « zip slip »)."""
    cible.mkdir(parents=True, exist_ok=True)
    base = cible.resolve()
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            for n in z.namelist():
                if not (base / n).resolve().is_relative_to(base):
                    raise ValueError(f"chemin suspect dans l'archive : {n}")
            z.extractall(cible)
    elif archive.name.endswith((".tgz", ".tar.gz")):
        with tarfile.open(archive) as t:
            t.extractall(cible, filter="data")
    elif archive.name.endswith(".tar.zst"):
        if subprocess.call(["tar", "--zstd", "-xf", str(archive), "-C", str(cible)]) != 0:
            raise ValueError("extraction .tar.zst impossible (installer zstd)")
    else:
        raise ValueError(f"format d'archive inconnu : {archive.name}")


def telecharger_moteur(version: str) -> Path:
    """Télécharge l'archive OFFICIELLE (dépôt GitHub d'Ollama) et vérifie son SHA-256 publié."""
    base = f"{DEPOT_MOTEUR}/v{version}"
    with urllib.request.urlopen(f"{base}/sha256sum.txt", timeout=60) as r:
        sommes = {ligne.split()[-1].lstrip("*./"): ligne.split()[0] for ligne in r.read().decode().splitlines() if ligne.strip()}
    nom = next((n for n in ARCHIVES_MOTEUR.get(platform.system(), []) if n in sommes), None)
    if not nom:
        raise ValueError(f"aucune archive {platform.system()} dans la publication v{version}")
    dest = K.RACINE / "moteur" / "telechargements" / nom
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  … téléchargement de {base}/{nom}")
    urllib.request.urlretrieve(f"{base}/{nom}", dest)
    if hashlib.sha256(dest.read_bytes()).hexdigest() != sommes[nom]:
        dest.unlink()
        raise ValueError("empreinte SHA-256 différente de celle publiée : archive supprimée")
    K.ok(f"archive vérifiée (SHA-256 {sommes[nom][:16]}…)")
    return dest


def moteur(a) -> bool:
    K.titre("3. Moteur (Ollama portable, confiné dans moteur/)")
    import engine as MOT
    b = MOT.binaire(False)
    if b:
        K.ok(f"binaire présent : {b.relative_to(K.RACINE)}")
        return True
    if a.verifier:
        K.echec("moteur absent")
        return False
    try:
        archive = Path(a.archive_moteur).resolve() if a.archive_moteur else None
        if archive is None and a.telecharger_moteur:
            archive = telecharger_moteur(a.version_moteur)
        if archive is None:
            K.echec("moteur absent : relancer avec --download-engine (zone connectée) ou --engine-archive <fichier>")
            print(f"    archive officielle : {DEPOT_MOTEUR}/v{a.version_moteur}/{ARCHIVES_MOTEUR.get(platform.system(), ['?'])[0]}")
            return False
        extraire(archive, K.RACINE / "moteur" / f"ollama-{a.version_moteur}")
    except (OSError, ValueError) as e:
        K.echec(f"installation du moteur : {e}")
        return False
    b = MOT.binaire(False)
    if not b:
        K.echec("archive extraite mais binaire introuvable")
        return False
    K.ok(f"moteur installé : {b.relative_to(K.RACINE)} (aucun service, aucune installation système)")
    return True


# ── 4. modèles ───────────────────────────────────────────────────────────────
def modeles(a) -> bool:
    K.titre("4. Modèles")
    import engine as MOT
    if not MOT.binaire(False):
        K.echec("moteur absent (étape 3)")
        return False
    if not MOT.version():
        if a.verifier:
            K.avert("moteur arrêté : modèles non vérifiés (python outils/engine.py start)")
            return True
        if MOT.demarrer() != 0:
            K.echec("le moteur ne démarre pas : voir moteur/serve.log")
            return False
    from werbsmsi_ai import config as C, moteur as M
    cfg = C.charger()
    reg = json.loads(cfg.chemin("config/modeles.json").read_text(encoding="utf-8"))
    attendus = {m["nom"]: m.get("empreinte", "") for m in reg.get("modeles", [])}
    mot = M.creer(cfg.section("moteur"))
    bon = True
    for role in ("chat", "embedding"):
        nom = cfg.section("moteur").get(f"modele_{role}")
        installes = mot.modeles_installes()
        if nom not in installes and not a.verifier:
            if a.modeles:
                print(f"  … copie des modèles depuis {a.modeles}")
                shutil.copytree(Path(a.modeles), K.RACINE / "moteur" / "modeles", dirs_exist_ok=True)
            elif a.telecharger_modeles:
                print(f"  … téléchargement de {nom} (registre officiel d'Ollama)")
                MOT.ollama("pull", nom)
            installes = mot.modeles_installes()
        if nom not in installes:
            K.echec(f"modèle {role} {nom} absent : --download-models (zone connectée) ou --models <dossier>")
            bon = False
        elif attendus.get(nom) and installes[nom] != attendus[nom]:
            K.echec(f"modèle {nom} : empreinte {installes[nom][:19]}… ≠ registre {attendus[nom][:19]}… — la passerelle le refusera."
                    f" Après évaluation : python outils/modeles.py inscrire {nom} {role}")
            bon = False
        else:
            K.ok(f"modèle {role} {nom} présent, empreinte conforme au registre")
    return bon


# ── 5. identité ──────────────────────────────────────────────────────────────
def identite(a) -> bool:
    K.titre("5. Identité de la passerelle et certificats")
    from werbsmsi_ai.securite import identite as I
    f = K.fichiers_tls()
    if not f["identite"].is_file():
        if a.verifier:
            K.echec("identité absente")
            return False
        I.Identite.creer(f["identite"])
        K.ok("clé d'identité créée")
    else:
        K.ok("clé d'identité présente")
    if not f["cert"].is_file():
        if a.verifier:
            K.echec("certificats absents")
            return False
        I.creer_certificats(f["cert"].parent, I.HOTES_TLS)
        K.ok("autorité interne et certificat HTTPS créés (127.0.0.1, localhost, werbsmsi-ai.interne)")
    else:
        K.ok("certificats présents")
    if (f["cert"].parent / "ac_werbsmsi_ai.cle.pem").is_file():
        K.avert("clé de l'autorité interne encore sur ce système : la ranger hors ligne une fois l'installation terminée")
    return True


# ── 6. espace ────────────────────────────────────────────────────────────────
def espace(a) -> bool:
    K.titre("6. Espace WerbSMSI (comptes et droits)")
    actuel = K.passerelle().get("espace", "")
    choix = Path(a.espace).resolve() if a.espace else None
    if choix is None and actuel:
        choix = K.chemin(actuel)
    if choix is None and not a.verifier and not a.non_interactif and sys.stdin.isatty():
        detectes = K.espaces_detectes()
        print("  Dossier de l'espace WerbSMSI : celui qui contient werbsmsi.comptes.json (racine du groupe).")
        for i, d in enumerate(detectes, 1):
            print(f"    {i}. {d}  (démonstration)")
        rep = input("  ? Numéro ou chemin du dossier (vide : plus tard) : ").strip().strip('"')
        if rep.isdigit() and 1 <= int(rep) <= len(detectes):
            choix = detectes[int(rep) - 1]
        elif rep:
            choix = Path(rep).expanduser().resolve()
    if choix is None:
        K.echec("espace non configuré : la passerelle refusera de répondre (relancer avec --space <dossier>)")
        return False
    if not (choix / K.FICHIER_COMPTES).is_file():
        sous = sorted(p.parent for p in choix.glob(f"*/{K.FICHIER_COMPTES}")) if choix.is_dir() else []
        if len(sous) == 1:
            K.avert(f"{choix} ne contient pas {K.FICHIER_COMPTES} ; trouvé dans le sous-dossier {sous[0].name} : utilisé")
            choix = sous[0]
        else:
            K.echec(f"{choix} ne contient pas {K.FICHIER_COMPTES}"
                    + (f" (sous-dossiers possibles : {', '.join(p.name for p in sous)})" if sous else ""))
            print('    relancer : install.cmd --space "<dossier qui contient werbsmsi.comptes.json>"')
            return False
    if not a.verifier and str(choix) != actuel:
        K.ecrire_local({"passerelle": {"espace": str(choix)}})
        K.ok(f"espace enregistré dans config/local.json : {choix}")
    else:
        K.ok(f"espace : {choix}")
    if "demo" in choix.parts:
        K.avert("espace de démonstration : pour la production, indiquer l'espace réel du groupe")
    return True


# ── 7. index ─────────────────────────────────────────────────────────────────
def index(a) -> bool:
    K.titre("7. Index de la documentation")
    f = K.chemin(K.config().get("index", {}).get("sqlite", "donnees/index.sqlite"))
    if f.is_file():
        K.ok(f"index présent ({f.stat().st_size / 2**20:.0f} Mo) — à reconstruire après une mise à jour de WerbSMSI : python outils/indexer.py")
        return True
    if a.verifier or a.sans_index:
        K.avert("index absent : python outils/indexer.py (≈ 15 min sur processeur)")
        return not a.verifier
    print("  … construction de l'index (≈ 15 min sur processeur la première fois)")
    if subprocess.call([str(K.PY_VENV), str(K.RACINE / "outils" / "indexer.py")]) != 0:
        K.echec("indexation en échec")
        return False
    K.ok("index construit")
    return True


# ── 8. certificat sur ce poste ───────────────────────────────────────────────
def certificat(a) -> bool:
    K.titre("8. Certificat de l'autorité interne sur ce poste")
    ac = K.fichiers_tls()["ac"]
    etat = K.certificat_approuve(ac)
    if etat:
        K.ok("autorité interne approuvée : Edge accepte la connexion HTTPS")
        return True
    if etat is None:
        K.avert(f"vérification impossible hors Windows : approuver {ac} dans le navigateur des postes")
        return True
    print("  Sans cette approbation, Edge refuse la connexion et le portail affiche « Indisponible ».")
    print(f"  Commande (magasin de l'utilisateur, sans droits d'administrateur) :\n    certutil -user -addstore Root \"{ac}\"")
    if a.approuver_certificat or demander(a, "Approuver maintenant ? Windows demandera une confirmation"):
        if K.approuver_certificat(ac):
            K.ok("autorité interne approuvée (fermer et rouvrir Edge)")
            return True
        K.echec("approbation non faite (refusée dans la fenêtre Windows ?)")
        return False
    K.avert("autorité interne non approuvée sur ce poste")
    return False


# ── synthèse ─────────────────────────────────────────────────────────────────
def declaration() -> None:
    K.titre("À déclarer dans le portail (⚙️ Administration › Assistant IA)")
    subprocess.call([str(K.PY_VENV), str(K.RACINE / "outils" / "identite.py"), "voir"])


def main() -> int:
    a = options()
    if not a.suite:
        print("WerbSMSI.AI — installation et mise en service" + (" (diagnostic seul)" if a.verifier else ""))
        print(f"Kit : {K.RACINE}")
        if not prerequis(a):
            return 1
        if not environnement(a):
            return 1
        if not dans_venv():                      # la suite a besoin des dépendances du kit
            return subprocess.call([str(K.PY_VENV), str(Path(__file__).resolve()), *sys.argv[1:], "--continue"])
    sys.path.insert(0, str(K.RACINE / "sources"))
    resultats = {"moteur": moteur(a)}
    resultats["modeles"] = modeles(a) if resultats["moteur"] else False
    resultats["identite"] = identite(a)
    resultats["espace"] = espace(a)
    resultats["index"] = index(a) if resultats["modeles"] or a.sans_index else False
    resultats["certificat"] = certificat(a) if resultats["identite"] else False
    K.titre("Bilan")
    for k, v in resultats.items():
        (K.ok if v else K.echec)(k)
    if resultats["identite"]:
        declaration()
    if all(resultats.values()):
        print("\nInstallation terminée. Démarrer l'assistant : start.cmd (Windows) ou ./start.sh,"
              " puis dans le portail : Tester la passerelle → Enregistrer la déclaration.")
        return 0
    print("\nInstallation incomplète : corriger les points ✖ ci-dessus puis relancer l'installateur (les étapes faites sont conservées).")
    return 1


if __name__ == "__main__":
    sys.exit(main())
