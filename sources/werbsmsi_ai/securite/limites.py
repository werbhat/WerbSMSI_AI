# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Limites (roadmap §12.4 mesure 5) : nombre de questions par minute et par utilisateur."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class LimiteurDebit:
    def __init__(self, par_minute: int):
        self.par_minute = par_minute
        self._appels: dict[str, deque] = defaultdict(deque)
        self._verrou = threading.Lock()

    def autoriser(self, cle: str, maintenant: float | None = None) -> tuple[bool, float]:
        """(autorisé, secondes avant la prochaine demande possible)."""
        t = time.monotonic() if maintenant is None else maintenant
        with self._verrou:
            q = self._appels[cle]
            while q and t - q[0] >= 60:
                q.popleft()
            if len(q) >= self.par_minute:
                return False, round(60 - (t - q[0]), 1)
            q.append(t)
            return True, 0.0
