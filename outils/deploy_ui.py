# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Lanceur local de l'assistant de déploiement : sert deploiement.html et exécute, à la demande, les actions du kit.

  python outils/deploy_ui.py            (ou deploy.cmd / ./deploy.sh) : démarre, ouvre la page, Ctrl+C pour quitter

EXCEPTION assumée : une page HTML ne peut pas lancer de commande seule. Ce lanceur est donc le seul cas où la page
« agit » sur le poste. Il est borné :
  - écoute 127.0.0.1 uniquement, sur un port aléatoire ; contrôle de l'en-tête Host (contre le DNS rebinding) ;
  - jeton secret aléatoire, exigé pour la page et pour chaque appel ; contrôle de l'origine des appels ;
  - liste FIXE d'actions (vérifier, installer, démarrer, arrêter, état, identité, réindexer), jamais une commande libre ;
    paramètres validés (dossiers existants), arguments passés en liste (aucun shell) ;
  - une seule action à la fois ; arrêt automatique après 30 minutes sans activité.
Il n'installe rien et n'utilise que la bibliothèque standard.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _installation as K  # noqa: E402

PAGE = K.RACINE / "deploiement.html"
OUTILS = K.RACINE / "outils"
INACTIVITE_S = 1800
ACTIONS = ("check", "install", "start", "stop", "status", "restart", "identity", "reindex")
ARCHIVES = {"Windows": "ollama-windows-amd64.zip", "Linux": "ollama-linux-amd64.tgz"}
MAX_LIGNES = 5000


class Refus(Exception):
    """Demande refusée : message affiché dans la page."""


def dossier(valeur, nom: str) -> Path:
    if not isinstance(valeur, str) or not valeur.strip() or "\x00" in valeur:
        raise Refus(f"{nom} : dossier non renseigné")
    p = Path(valeur.strip().strip('"')).expanduser()
    if not p.is_dir():
        raise Refus(f"{nom} : dossier introuvable ({p})")
    return p.resolve()


def commandes(action: str, p: dict) -> list[list[str]]:
    """Liste de commandes (arguments séparés) pour une action de la liste blanche."""
    if action not in ACTIONS:
        raise Refus(f"action inconnue : {action}")
    py = str(K.PY_VENV)
    if action == "check":
        return [[sys.executable, "-u", str(OUTILS / "install.py"), "--check", "--no-pause"]]
    if action == "install":
        c = [sys.executable, "-u", str(OUTILS / "install.py"), "--non-interactive", "--no-pause", "--space", str(dossier(p.get("space"), "Espace WerbSMSI"))]
        if p.get("mode") == "horsligne":
            s = dossier(p.get("support"), "Support d'installation")
            archive = s / ARCHIVES.get(platform.system(), "")
            for f in (s / "paquets", archive, s / "modeles"):
                if not f.exists():
                    raise Refus(f"support incomplet : {f.name} absent de {s}")
            c += ["--packages", str(s / "paquets"), "--engine-archive", str(archive), "--models", str(s / "modeles")]
        else:
            c += ["--download-engine", "--download-models"]
        if p.get("trust") is True:
            c.append("--trust-certificate")
        return [c]
    if not K.PY_VENV.is_file():
        raise Refus("kit non installé : lancer d'abord l'installation (étape « Installer »)")
    if action == "identity":
        return [[py, "-u", str(OUTILS / "identite.py"), "voir"]]
    if action == "reindex":
        return [[py, "-u", str(OUTILS / "indexer.py")], [py, "-u", str(OUTILS / "service.py"), "restart", "--no-pause"]]
    return [[py, "-u", str(OUTILS / "service.py"), action, "--no-pause"]]


class Travail:
    def __init__(self, action: str):
        self.id = secrets.token_hex(6)
        self.action, self.lignes, self.fini, self.code = action, [], False, None


class Lanceur:
    def __init__(self, port: int):
        self.port, self.jeton = port, secrets.token_urlsafe(24)
        self.travaux: dict[str, Travail] = {}
        self.courant: Travail | None = None
        self.verrou = threading.Lock()
        self.activite = time.time()
        self.serveur: ThreadingHTTPServer | None = None

    def lancer(self, action: str, p: dict) -> Travail:
        cmds = commandes(action, p)
        with self.verrou:
            if self.courant and not self.courant.fini:
                raise Refus("une action est déjà en cours : attendre sa fin")
            t = Travail(action)
            self.travaux[t.id], self.courant = t, t
        threading.Thread(target=self._executer, args=(t, cmds), daemon=True).start()
        return t

    def _executer(self, t: Travail, cmds: list[list[str]]) -> None:
        env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if K.WINDOWS else {}
        try:
            for c in cmds:
                t.lignes.append("$ " + " ".join(Path(c[0]).name if i == 0 else a for i, a in enumerate(c)))
                proc = subprocess.Popen(c, cwd=str(K.RACINE), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **options)
                for ligne in proc.stdout:
                    if len(t.lignes) < MAX_LIGNES:
                        t.lignes.append(ligne.rstrip("\r\n"))
                t.code = proc.wait()
                if t.code != 0:
                    break
        except OSError as e:
            t.lignes.append(f"✖ lancement impossible : {e}")
            t.code = 1
        t.fini = True


def fabriquer(etat: Lanceur):
    class Gestionnaire(BaseHTTPRequestHandler):
        server_version = "WerbSMSI-AI-deploy"
        sys_version = ""

        def log_message(self, *_):
            pass

        def _repondre(self, code: int, corps: bytes, type_: str = "application/json; charset=utf-8", extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", type_)
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corps)

        def _json(self, code: int, obj) -> None:
            self._repondre(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _hote_ok(self) -> bool:
            return self.headers.get("Host", "") in (f"127.0.0.1:{etat.port}", f"localhost:{etat.port}")

        def _api_ok(self) -> bool:
            if not self._hote_ok():
                self._json(403, {"erreur": "hôte refusé"}); return False
            origine = self.headers.get("Origin")
            if origine is not None and origine not in (f"http://127.0.0.1:{etat.port}", f"http://localhost:{etat.port}"):
                self._json(403, {"erreur": "origine refusée"}); return False
            if not secrets.compare_digest(self.headers.get("X-Token", ""), etat.jeton):
                self._json(401, {"erreur": "jeton invalide"}); return False
            etat.activite = time.time()
            return True

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                if not self._hote_ok() or not secrets.compare_digest(parse_qs(u.query).get("t", [""])[0], etat.jeton):
                    return self._repondre(403, "Accès refusé : ouvrir la page avec deploy.cmd.".encode("utf-8"), "text/plain; charset=utf-8")
                etat.activite = time.time()
                page = PAGE.read_text(encoding="utf-8").replace('<meta name="deploy-token" content="">', f'<meta name="deploy-token" content="{etat.jeton}">')
                return self._repondre(200, page.encode("utf-8"), "text/html; charset=utf-8")
            if u.path.startswith("/api/job/"):
                if not self._api_ok():
                    return
                t = etat.travaux.get(u.path.rsplit("/", 1)[1])
                if not t:
                    return self._json(404, {"erreur": "action inconnue"})
                try:
                    depuis = max(0, int(parse_qs(u.query).get("from", ["0"])[0]))
                except ValueError:
                    depuis = 0
                lignes = t.lignes[depuis:]
                return self._json(200, {"lignes": lignes, "suite": depuis + len(lignes), "fini": t.fini and depuis + len(lignes) >= len(t.lignes), "code": t.code})
            self._json(404, {"erreur": "introuvable"})

        def do_POST(self):
            if not self._api_ok():
                return
            try:
                taille = int(self.headers.get("Content-Length", "0"))
                if taille > 10_000:
                    return self._json(413, {"erreur": "demande trop grande"})
                corps = json.loads(self.rfile.read(taille) or b"{}")
                if not isinstance(corps, dict):
                    raise ValueError
            except ValueError:
                return self._json(400, {"erreur": "demande illisible"})
            if self.path == "/api/quit":
                self._json(200, {"ok": True})
                threading.Thread(target=etat.serveur.shutdown, daemon=True).start()
                return
            if self.path == "/api/run":
                try:
                    t = etat.lancer(str(corps.get("action", "")), corps.get("params") if isinstance(corps.get("params"), dict) else {})
                except Refus as e:
                    return self._json(422, {"erreur": str(e)})
                return self._json(200, {"id": t.id})
            self._json(404, {"erreur": "introuvable"})

    return Gestionnaire


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-browser", action="store_true", help="n'ouvre pas le navigateur (affiche seulement l'adresse)")
    ap.add_argument("--no-pause", action="store_true", help="lanceur .cmd : ne pas attendre une touche à la fin")
    a = ap.parse_args()
    if not PAGE.is_file():
        print(f"Page introuvable : {PAGE}")
        return 1
    etat = Lanceur(0)
    serveur = ThreadingHTTPServer(("127.0.0.1", 0), fabriquer(etat))
    etat.port = serveur.server_address[1]
    etat.serveur = serveur
    url = f"http://127.0.0.1:{etat.port}/?t={etat.jeton}"

    def veille():
        while True:
            time.sleep(30)
            if time.time() - etat.activite > INACTIVITE_S and not (etat.courant and not etat.courant.fini):
                print("Inactif depuis 30 minutes : arrêt du lanceur.")
                serveur.shutdown()
                return
    threading.Thread(target=veille, daemon=True).start()
    print("WerbSMSI.AI — assistant de déploiement")
    print(f"  Page locale (ce poste seulement) : {url}")
    print("  Garder cette fenêtre ouverte ; Ctrl+C ou le bouton « Quitter le lanceur » pour arrêter.")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    serveur.server_close()
    print("Lanceur arrêté.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
