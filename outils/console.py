# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Console de gestion de WerbSMSI.AI : état, démarrage / arrêt, installation, déclaration, journaux, dans le navigateur.

  python outils/console.py            (ou console.cmd / ./console.sh) : démarre la console et ouvre la page

La page console.html est servie par ce petit serveur local. EXCEPTION assumée : une page HTML ne peut pas agir sur le poste
seule ; ce lanceur est donc le seul endroit où une page « agit ». Il est borné :
  - écoute 127.0.0.1 uniquement, port fixe (8444 par défaut), contrôle de l'en-tête Host (contre le DNS rebinding) ;
  - jeton secret enregistré dans donnees/console.token (jamais dans le dépôt), échangé une fois contre un cookie
    HttpOnly / SameSite=Strict ; en-tête personnalisé et origine contrôlés à chaque appel (contre les requêtes entre sites) ;
  - liste FIXE d'actions, jamais une commande libre ; paramètres validés, arguments en liste (aucun shell), une action à la fois ;
  - actions sensibles (réindexation) : confirmation exigée côté serveur ; le changement de modèle reste en ligne de commande ;
  - lecture seule des journaux (liste blanche de fichiers, lignes tronquées) ; arrêt automatique après 4 h sans page ouverte.
Arrêter la console n'arrête PAS la passerelle (elle tourne en arrière-plan). N'utilise que la bibliothèque standard.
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
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _installation as K  # noqa: E402
import engine as MOT  # noqa: E402

PAGE = K.RACINE / "console.html"
OUTILS = K.RACINE / "outils"
JETON_FICHIER = K.DONNEES / "console.token"
PORT = 8444
INACTIVITE_S = 4 * 3600
COOKIE = "werbsmsi_console"
ACTIONS = ("check", "install", "start", "stop", "status", "restart", "identity", "reindex", "audit", "refus", "manques", "skills")
SENSIBLES = ("reindex",)                      # confirmation exigée côté serveur
ARCHIVES = {"Windows": "ollama-windows-amd64.zip", "Linux": "ollama-linux-amd64.tgz"}
JOURNAUX = {"passerelle": K.JOURNAL_PASSERELLE, "moteur": K.RACINE / "moteur" / "serve.log"}
MAX_LIGNES, MAX_JOURNAL, MAX_LIGNE = 5000, 300, 600
CAUSES = {"arretee": "Le portail affiche « Indisponible — passerelle injoignable ».",
          "tls": "Le certificat de la passerelle est refusé : l'autorité interne n'est pas approuvée sur ce poste.",
          "degrade": "La passerelle est démarrée mais refuse de répondre : le portail affiche « état dégradé »."}


class Refus(Exception):
    """Demande refusée : message affiché dans la page."""


# ── jeton ────────────────────────────────────────────────────────────────────
def jeton_enregistre() -> str:
    """Jeton persistant (l'adresse reste utilisable en favori) ; créé au premier lancement, lisible par l'utilisateur seul."""
    if JETON_FICHIER.is_file():
        j = JETON_FICHIER.read_text(encoding="ascii").strip()
        if len(j) >= 32:
            return j
    JETON_FICHIER.parent.mkdir(parents=True, exist_ok=True)
    j = secrets.token_urlsafe(32)
    JETON_FICHIER.write_text(j, encoding="ascii")
    if not K.WINDOWS:
        JETON_FICHIER.chmod(0o600)
    return j


# ── actions ──────────────────────────────────────────────────────────────────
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
    if action in SENSIBLES and p.get("confirm") is not True:
        raise Refus("action sensible : confirmation requise")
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
        raise Refus("kit non installé : lancer d'abord l'installation (onglet « Installation »)")
    if action == "identity":
        return [[py, "-u", str(OUTILS / "identite.py"), "voir"]]
    if action == "reindex":
        return [[py, "-u", str(OUTILS / "indexer.py")], [py, "-u", str(OUTILS / "service.py"), "restart", "--no-pause"]]
    if action == "audit":
        return [[py, "-u", str(OUTILS / "journal.py"), "verifier"]]
    if action == "refus":
        return [[py, "-u", str(OUTILS / "journal.py"), "refus"]]
    if action == "manques":
        return [[py, "-u", str(OUTILS / "manques.py")]]
    if action == "skills":
        return [[py, "-u", str(OUTILS / "skills.py"), "lister"]]
    return [[py, "-u", str(OUTILS / "service.py"), action, "--no-pause"]]


class Travail:
    def __init__(self, action: str):
        self.id = secrets.token_hex(6)
        self.action, self.lignes, self.fini, self.code = action, [], False, None


class Console:
    def __init__(self, port: int, jeton: str):
        self.port, self.jeton = port, jeton
        self.travaux: dict[str, Travail] = {}
        self.courant: Travail | None = None
        self.verrou = threading.Lock()
        self.activite = time.time()
        self.serveur: ThreadingHTTPServer | None = None
        self._cert: tuple[float, bool | None] = (0.0, None)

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

    # ── état en direct ────────────────────────────────────────────────────────
    def certificat(self) -> bool | None:
        if time.time() - self._cert[0] > 60:                      # la vérification passe par PowerShell : mise en cache
            self._cert = (time.time(), K.certificat_approuve(K.fichiers_tls()["ac"]))
        return self._cert[1]

    def etat(self) -> dict:
        voyants: list[dict] = []

        def v(i, libelle, niveau, detail=""):
            voyants.append({"id": i, "libelle": libelle, "niveau": niveau, "detail": detail})
        installe = K.PY_VENV.is_file() and MOT.binaire(False) is not None
        v("kit", "Kit installé", "ok" if installe else "ko", "environnement Python et moteur présents" if installe else "à installer : onglet « Installation »")
        mv = MOT.version()
        v("moteur", "Moteur (Ollama)", "ok" if mv else "ko", f"version {mv}, {MOT.HOTE}" if mv else f"arrêté ({MOT.HOTE})")
        sante, _ = K.sante(delai=2)
        info = K.version_passerelle(2) if sante in ("ok", "degrade") else {}
        v("passerelle", "Passerelle", {"ok": "ok", "degrade": "av"}.get(sante, "ko"),
          {"ok": f"prête sur {K.adresse_locale()}", "degrade": "démarrée, état dégradé", "arretee": "arrêtée", "tls": "certificat refusé"}.get(sante, sante))
        pid = int(K.PID_PASSERELLE.read_text().strip() or 0) if K.PID_PASSERELLE.is_file() else 0
        esp = K.passerelle().get("espace", "")
        esp_ok = bool(esp) and (K.chemin(esp) / K.FICHIER_COMPTES).is_file()
        v("espace", "Espace WerbSMSI", "ok" if esp_ok else "ko",
          f"{esp} — doit être l'espace ouvert dans le portail (sinon « Session expirée »)" if esp_ok else "non configuré : onglet « Installation »")
        cert = self.certificat()
        v("certificat", "Autorité interne approuvée (ce poste)", "ok" if cert else ("av" if cert is None else "ko"),
          "Edge accepte la connexion HTTPS" if cert else ("non vérifiable sur ce système" if cert is None else "non approuvée : Edge refusera la connexion"))
        idx = K.chemin(K.config().get("index", {}).get("sqlite", "donnees/index.sqlite"))
        v("index", "Index de la documentation", "ok" if idx.is_file() else "ko",
          f"{idx.stat().st_size / 2**20:.0f} Mo, construit le {time.strftime('%d/%m/%Y %H:%M', time.localtime(idx.stat().st_mtime))}" if idx.is_file() else "absent : réindexer")
        for a in (info.get("alertes", []) if isinstance(info, dict) else []):
            v("alerte", "Alerte de la passerelle", "av", str(a)[:300])
        if sante == "ok" and cert is not False:
            resume = {"niveau": "ok", "texte": "L'assistant est opérationnel : le bouton 🤖 apparaît dans le portail (après déclaration)."}
        else:
            texte = CAUSES.get(sante, "")
            if sante == "ok" and cert is False:
                texte = "La passerelle répond, mais l'autorité interne n'est pas approuvée sur ce poste : Edge refusera la connexion."
            resume = {"niveau": "ko" if sante in ("arretee", "tls") or cert is False else "av", "texte": texte}
        mods = info.get("modeles") if isinstance(info, dict) else None
        return {"voyants": voyants, "resume": resume, "modeles": [{"nom": n, "empreinte": e} for n, e in mods.items()] if isinstance(mods, dict) else [],
                "pid": pid if pid and K.processus_vivant(pid) else 0, "adresse": K.adresse_locale(),
                "occupe": bool(self.courant and not self.courant.fini)}

    def identite(self) -> dict:
        if not K.PY_VENV.is_file():
            raise Refus("kit non installé")
        r = subprocess.run([str(K.PY_VENV), str(OUTILS / "identite.py"), "voir"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(K.RACINE), timeout=60, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        sortie = r.stdout
        if r.returncode != 0 or "{" not in sortie:
            raise Refus("identité absente : lancer l'installation")
        try:
            d = json.loads(sortie[sortie.index("{"):sortie.rindex("}") + 1])
        except ValueError:
            raise Refus("sortie de l'identité illisible")
        ac = [l.split(" : ", 1)[1].strip() for l in sortie.splitlines() if l.startswith("Empreinte du certificat") and " : " in l]
        return {"bloc": json.dumps(d, ensure_ascii=False, indent=2), "empreinte": d.get("empreinte", ""),
                "empreinte_ac": ac[0] if ac else "", "adresse": K.adresse_locale()}

    @staticmethod
    def journal(nom: str) -> dict:
        f = JOURNAUX.get(nom)
        if not f:
            raise Refus("journal inconnu")
        if not f.is_file():
            return {"lignes": [], "note": "aucun journal"}
        lignes = f.read_text(encoding="utf-8", errors="replace").splitlines()[-MAX_JOURNAL:]
        return {"lignes": [l[:MAX_LIGNE] for l in lignes], "note": f.name}


def fabriquer(etat: Console):
    class Gestionnaire(BaseHTTPRequestHandler):
        server_version = "WerbSMSI-AI-console"
        sys_version = ""

        def log_message(self, *_):
            pass

        def _repondre(self, code: int, corps: bytes, type_: str = "application/json; charset=utf-8", extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", type_)
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corps)

        def _json(self, code: int, obj) -> None:
            self._repondre(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

        def _hote_ok(self) -> bool:
            return self.headers.get("Host", "") in (f"127.0.0.1:{etat.port}", f"localhost:{etat.port}")

        def _jeton_cookie(self) -> str:
            for part in self.headers.get("Cookie", "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE:
                    return v
            return ""

        def _authentifie(self) -> bool:
            return secrets.compare_digest(self._jeton_cookie(), etat.jeton)

        def _api_ok(self) -> bool:
            if not self._hote_ok():
                self._json(403, {"erreur": "hôte refusé"}); return False
            origine = self.headers.get("Origin")
            if origine is not None and origine not in (f"http://127.0.0.1:{etat.port}", f"http://localhost:{etat.port}"):
                self._json(403, {"erreur": "origine refusée"}); return False
            if self.headers.get("X-Console") != "1":
                self._json(403, {"erreur": "en-tête manquant"}); return False
            if not self._authentifie():
                self._json(401, {"erreur": "session invalide : relancer console.cmd"}); return False
            etat.activite = time.time()
            return True

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/api/ping":                                   # sans jeton : seulement « une console tourne ici »
                return self._json(200, {"console": True}) if self._hote_ok() else self._json(403, {"erreur": "hôte refusé"})
            if u.path == "/":
                if not self._hote_ok():
                    return self._repondre(403, b"Acces refuse", "text/plain; charset=utf-8")
                t = parse_qs(u.query).get("t", [""])[0]
                if t:                                                   # échange du jeton contre un cookie, puis adresse propre
                    if not secrets.compare_digest(t, etat.jeton):
                        return self._repondre(403, "Accès refusé : ouvrir la console avec console.cmd.".encode("utf-8"), "text/plain; charset=utf-8")
                    self.send_response(302)
                    self.send_header("Set-Cookie", f"{COOKIE}={etat.jeton}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000")
                    self.send_header("Location", "/")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if not self._authentifie():
                    return self._repondre(403, "Accès refusé : ouvrir la console avec console.cmd (première ouverture depuis ce navigateur).".encode("utf-8"),
                                          "text/plain; charset=utf-8")
                etat.activite = time.time()
                return self._repondre(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if u.path == "/api/state":
                if self._api_ok():
                    self._json(200, etat.etat())
                return
            if u.path in ("/api/identity", "/api/log"):
                if not self._api_ok():
                    return
                try:
                    return self._json(200, etat.identite() if u.path == "/api/identity" else etat.journal(parse_qs(u.query).get("nom", [""])[0]))
                except Refus as e:
                    return self._json(422, {"erreur": str(e)})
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


def deja_lancee(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=2) as r:
            return bool(json.loads(r.read()).get("console"))
    except (OSError, ValueError):
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=PORT, help=f"port local de la console (défaut : {PORT})")
    ap.add_argument("--no-browser", action="store_true", help="n'ouvre pas le navigateur (affiche seulement l'adresse)")
    ap.add_argument("--no-pause", action="store_true", help="lanceur .cmd : ne pas attendre une touche à la fin")
    a = ap.parse_args()
    if not PAGE.is_file():
        print(f"Page introuvable : {PAGE}")
        return 1
    jeton = jeton_enregistre()
    ouverture = f"http://127.0.0.1:{a.port}/?t={jeton}"
    console = Console(a.port, jeton)
    try:
        serveur = ThreadingHTTPServer(("127.0.0.1", a.port), fabriquer(console))
    except OSError:
        if deja_lancee(a.port):
            print(f"La console tourne déjà : http://127.0.0.1:{a.port}/")
            if not a.no_browser:
                webbrowser.open(ouverture)
            return 0
        print(f"Port {a.port} occupé par un autre programme : relancer avec --port <autre numéro>.")
        return 1
    console.serveur = serveur

    def veille():
        while True:
            time.sleep(60)
            if time.time() - console.activite > INACTIVITE_S and not (console.courant and not console.courant.fini):
                print("Aucune page ouverte depuis 4 heures : arrêt de la console.")
                serveur.shutdown()
                return
    threading.Thread(target=veille, daemon=True).start()
    print("WerbSMSI.AI — console de gestion")
    print(f"  Adresse (ce poste seulement) : http://127.0.0.1:{a.port}/   (favori possible)")
    print("  Garder cette fenêtre ouverte ; Ctrl+C ou « Quitter la console » pour arrêter la console.")
    print("  L'arrêt de la console n'arrête pas la passerelle.")
    if not a.no_browser:
        webbrowser.open(ouverture)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    serveur.server_close()
    print("Console arrêtée.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
