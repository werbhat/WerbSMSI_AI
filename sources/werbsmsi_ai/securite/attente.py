# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Outils exécutés dans le portail (option A, roadmap §10.3) : attente du résultat renvoyé par le client.

Le harness a accepté un appel ; la passerelle envoie l'événement « outil » au portail et attend que CE MÊME utilisateur
dépose le résultat (POST /resultat_outil) pour CETTE question et CET appel, dans le délai imparti. Tout dépôt d'un autre
compte, pour un appel inconnu, expiré ou déjà servi, est refusé. Aucune donnée n'est conservée après la question.
"""
from __future__ import annotations

import queue
import threading
import time
import uuid


class AttenteOutils:
    def __init__(self):
        self._attentes: dict[tuple[str, str], tuple[str, queue.Queue, float]] = {}
        self._verrou = threading.Lock()

    def ouvrir(self, trace: str, login: str) -> str:
        appel = uuid.uuid4().hex[:12]
        with self._verrou:
            self._attentes[(trace, appel)] = (login, queue.Queue(maxsize=1), time.monotonic())
        return appel

    def attendre(self, trace: str, appel: str, delai_s: float):
        """Résultat déposé, ou None si le délai est dépassé. L'attente est close dans tous les cas."""
        with self._verrou:
            e = self._attentes.get((trace, appel))
        if not e:
            return None
        try:
            return e[1].get(timeout=delai_s)
        except queue.Empty:
            return None
        finally:
            with self._verrou:
                self._attentes.pop((trace, appel), None)

    def deposer(self, trace: str, appel: str, login: str, resultat) -> bool:
        with self._verrou:
            e = self._attentes.get((trace, appel))
            if not e or e[0] != login:
                return False
            try:
                e[1].put_nowait(resultat)
            except queue.Full:
                return False                       # déjà servi : un seul dépôt par appel
        return True

    def fermer(self, trace: str) -> None:
        with self._verrou:
            for cle in [k for k in self._attentes if k[0] == trace]:
                self._attentes.pop(cle, None)
