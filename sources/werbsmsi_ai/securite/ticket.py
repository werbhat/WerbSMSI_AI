# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Vérification du ticket du socle WerbSMSI (charte §5.11, socle 1.14.0).

Le portail transmet un ticket `<corps>.<signature>` :
- corps     = base64url(JSON {login, nom, droits, g: groupeId, x: expiration en ms, i: aléa}) ;
- signature = HMAC-SHA256 (hexadécimal) du corps, avec la clé `data.cle` (hexadécimal)
              du fichier `werbsmsi.comptes.json` à la racine de l'espace.

Comme `WerbSocle.comptes.verifierTicket` : signature, groupe et expiration
contrôlés, compte encore actif, et droits RELUS dans le fichier (un retrait de
droit vaut immédiatement). La comparaison de signature est à temps constant.
L'IA n'a aucun compte ni droit propre : tout s'exécute avec les droits de la
personne connectée (§12.4 mesure 3).
"""
from __future__ import annotations

import base64
import hmac
import hashlib
import json
import re
import time
from pathlib import Path

FICHIER_COMPTES = "werbsmsi.comptes.json"
FORMAT_COMPTES = "WERBSMSI-COMPTES"
ROLES = ("lecteur", "editeur", "administrateur")
GROUPE = "GROUPE"
_RE_COLONNE = re.compile(r"^[A-Z0-9_-]{1,40}$")


class ErreurTicket(Exception):
    pass


def nettoyer_droits(d) -> dict[str, str]:
    if not isinstance(d, dict):
        return {}
    return {k: r for k, r in d.items() if isinstance(k, str) and _RE_COLONNE.match(k) and r in ROLES}


def compte_public(c: dict) -> dict:
    return {"login": c.get("login", ""), "nom": c.get("nom", ""), "droits": nettoyer_droits(c.get("droits"))}


def _b64u_decoder(s: str) -> str:
    s = s.replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-8")


def _b64u_encoder(s: str) -> str:
    return base64.b64encode(s.encode("utf-8")).decode().replace("+", "-").replace("/", "_").rstrip("=")


def signer(cle_hex: str, corps: str) -> str:
    return hmac.new(bytes.fromhex(cle_hex), corps.encode("utf-8"), hashlib.sha256).hexdigest()


class Comptes:
    """Lecture (avec cache sur la date de modification) du fichier de comptes de l'espace."""

    def __init__(self, espace: str | Path):
        self.fichier = Path(espace) / FICHIER_COMPTES
        self._cache: tuple[float, dict] | None = None

    def lire(self) -> dict:
        try:
            mtime = self.fichier.stat().st_mtime
        except OSError as e:
            raise ErreurTicket(f"Fichier de comptes illisible : {self.fichier}") from e
        if self._cache and self._cache[0] == mtime:
            return self._cache[1]
        j = json.loads(self.fichier.read_text(encoding="utf-8"))
        if j.get("format") != FORMAT_COMPTES or not isinstance((j.get("data") or {}).get("comptes"), list):
            raise ErreurTicket(f"{FICHIER_COMPTES} : fichier de comptes non reconnu.")
        self._cache = (mtime, j["data"])
        return j["data"]

    def sites(self) -> list[str]:
        """Codes des sites déclarés dans l'espace (werbsmsi.groupe.json) ; [] si illisible."""
        f = self.fichier.with_name("werbsmsi.groupe.json")
        try:
            mtime = f.stat().st_mtime
            if getattr(self, "_cache_sites", (None,))[0] != mtime:
                j = json.loads(f.read_text(encoding="utf-8"))
                codes = [s.get("code", "") for s in (j.get("data") or {}).get("sites", []) if isinstance(s, dict)]
                self._cache_sites = (mtime, [c for c in codes if _RE_COLONNE.match(c or "")])
            return list(self._cache_sites[1])
        except (OSError, ValueError):
            return []

    def verifier(self, ticket: str, maintenant_ms: float | None = None) -> dict:
        """Compte public si le ticket est valable, sinon ErreurTicket (motif journalisé, jamais renvoyé au client)."""
        corps, _, sig = str(ticket or "").partition(".")
        if not corps or not sig or len(ticket) > 8192:
            raise ErreurTicket("ticket mal formé")
        data = self.lire()
        cle = data.get("cle") or ""
        if not re.fullmatch(r"[0-9a-fA-F]{32,256}", cle):
            raise ErreurTicket("clé des tickets absente")
        if not hmac.compare_digest(signer(cle, corps), sig.lower()):
            raise ErreurTicket("signature invalide")
        try:
            p = json.loads(_b64u_decoder(corps))
        except (ValueError, UnicodeDecodeError) as e:
            raise ErreurTicket("corps illisible") from e
        maintenant_ms = time.time() * 1000 if maintenant_ms is None else maintenant_ms
        if not isinstance(p, dict) or not isinstance(p.get("x"), (int, float)) or p["x"] < maintenant_ms:
            raise ErreurTicket("ticket expiré")
        if p.get("g") and data.get("groupeId") and p["g"] != data["groupeId"]:
            raise ErreurTicket("ticket d'un autre groupe")
        c = next((x for x in data["comptes"] if x.get("login") == p.get("login") and x.get("actif") is not False), None)
        if not c:
            raise ErreurTicket("compte inconnu ou désactivé")
        res = compte_public(c)          # droits relus dans le fichier
        res["expire_ms"] = p["x"]
        res["groupe"] = data.get("groupeId", "")
        return res


def fabriquer_ticket(cle_hex: str, compte: dict, groupe_id: str = "", duree_h: float = 12,
                     maintenant_ms: float | None = None) -> str:
    """Fabrique un ticket au format du socle (tests et outils d'essai uniquement)."""
    maintenant_ms = time.time() * 1000 if maintenant_ms is None else maintenant_ms
    corps = _b64u_encoder(json.dumps({**compte_public(compte), "g": groupe_id, "x": maintenant_ms + duree_h * 3600e3,
                                      "i": hashlib.sha256(str(maintenant_ms).encode()).hexdigest()[:16]},
                                     separators=(",", ":"), ensure_ascii=False))
    return f"{corps}.{signer(cle_hex, corps)}"
