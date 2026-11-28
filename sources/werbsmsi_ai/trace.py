# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Observabilité auto-hébergée (roadmap §14.4 n° 11).

Une trace par question : reformulation, candidats et scores, passages retenus,
skill, outils et décisions du harness, temps par étape, tokens. Écrite en JSON
lignes dans donnees/traces/<date>.jsonl ; aucune donnée ne sort du système.
Le texte de la question n'est conservé que si le journal des questions est
activé ; sinon seule son empreinte est gardée.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path


class Trace:
    def __init__(self, dossier: str | Path | None, question: str, utilisateur: str, garder_texte: bool = False):
        self.dossier = Path(dossier) if dossier else None
        self.id = uuid.uuid4().hex[:16]
        self.debut = time.perf_counter()
        self.donnees = {"id": self.id, "le": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                        "utilisateur": hashlib.sha256(utilisateur.encode()).hexdigest()[:12],
                        "question_empreinte": hashlib.sha256(question.encode()).hexdigest()[:16],
                        "etapes": []}
        if garder_texte:
            self.donnees["question"] = question
        self._t = self.debut

    def etape(self, nom_etape: str, /, **details) -> dict:
        t = time.perf_counter()
        e = {"etape": nom_etape, "duree_s": round(t - self._t, 3), **details}
        self._t = t
        self.donnees["etapes"].append(e)
        return e

    def fixer(self, **champs) -> None:
        self.donnees.update(champs)

    _verrou = threading.Lock()

    def ecrire(self) -> None:
        self.donnees["total_s"] = round(time.perf_counter() - self.debut, 3)
        if not self.dossier:
            return
        self.dossier.mkdir(parents=True, exist_ok=True)
        f = self.dossier / f"{datetime.now().strftime('%Y-%m-%d')}.jsonl"
        with Trace._verrou, f.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(self.donnees, ensure_ascii=False, default=str) + "\n")
