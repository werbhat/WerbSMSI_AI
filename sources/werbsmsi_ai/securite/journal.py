# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Journal d'audit (roadmap §12.4 mesure 9) et journal des questions (§11).

Journal d'audit : obligatoire. Une ligne JSON par événement (utilisateur, date,
action, outil, paramètres, décision et motif, taille du résultat), chaînée par
empreinte : chaque ligne porte le SHA-256 de la précédente, ce qui rend visible
toute suppression ou modification (`verifier()`).

Journal des questions : désactivé par défaut ; anonymisé si activé (identifiant
remplacé par une empreinte). À déclarer au registre RGPD s'il est activé.
"""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

ORIGINE = "0" * 64


def horodatage() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class JournalAudit:
    def __init__(self, chemin: str | Path):
        self.chemin = Path(chemin)
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        self._verrou = threading.Lock()
        self._dernier = self._derniere_empreinte()

    def _derniere_empreinte(self) -> str:
        if not self.chemin.is_file() or self.chemin.stat().st_size == 0:
            return ORIGINE
        with self.chemin.open("rb") as f:
            f.seek(max(0, self.chemin.stat().st_size - 65536))
            lignes = [l for l in f.read().splitlines() if l.strip()]
        return hashlib.sha256(lignes[-1]).hexdigest() if lignes else ORIGINE

    def ecrire(self, action: str, **champs) -> dict:
        with self._verrou:
            entree = {"le": horodatage(), "action": action, **champs, "prec": self._dernier}
            ligne = json.dumps(entree, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
            with self.chemin.open("ab") as f:
                f.write(ligne + b"\n")
            self._dernier = hashlib.sha256(ligne).hexdigest()
            return entree

    def verifier(self) -> tuple[bool, int, str]:
        """(intègre, nombre de lignes, message)."""
        if not self.chemin.is_file():
            return True, 0, "journal vide"
        prec, n = ORIGINE, 0
        for n, ligne in enumerate(self.chemin.read_bytes().splitlines(), start=1):
            if not ligne.strip():
                continue
            try:
                e = json.loads(ligne)
            except json.JSONDecodeError:
                return False, n, f"ligne {n} illisible"
            if e.get("prec") != prec:
                return False, n, f"chaîne rompue à la ligne {n}"
            prec = hashlib.sha256(ligne).hexdigest()
        return True, n, "journal intègre"


class JournalQuestions:
    def __init__(self, chemin: str | Path, actif: bool = False, anonymiser: bool = True):
        self.chemin, self.actif, self.anonymiser = Path(chemin), actif, anonymiser
        self._verrou = threading.Lock()

    def ecrire(self, login: str, question: str, reponse: str, sources: list[str], **champs) -> None:
        if not self.actif:
            return
        qui = hashlib.sha256(login.encode()).hexdigest()[:12] if self.anonymiser else login
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        with self._verrou, self.chemin.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"le": horodatage(), "qui": qui, "question": question, "reponse": reponse,
                                "sources": sources, **champs}, ensure_ascii=False) + "\n")


class JournalRetours:
    """Retours 👍/👎 des utilisateurs (identifiant remplacé par une empreinte)."""

    def __init__(self, chemin: str | Path):
        self.chemin = Path(chemin)
        self._verrou = threading.Lock()

    def ecrire(self, login: str, retour: dict) -> None:
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        with self._verrou, self.chemin.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"le": horodatage(), "qui": hashlib.sha256(login.encode()).hexdigest()[:12], **retour},
                               ensure_ascii=False) + chr(10))

    def lire(self) -> list[dict]:
        if not self.chemin.is_file():
            return []
        return [json.loads(l) for l in self.chemin.read_text(encoding="utf-8").splitlines() if l.strip()]
