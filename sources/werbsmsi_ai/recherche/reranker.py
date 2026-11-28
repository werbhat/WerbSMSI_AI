# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Reranker (roadmap §14.2 n° 2) : réordonne les 20–30 candidats et garde les 3 à 5 meilleurs.

- RerankerAucun        : garde l'ordre de la fusion RRF (défaut sans modèle de reranking).
- RerankerLlamaServer  : llama.cpp `llama-server --reranking` avec un modèle
                         multilingue (ex. bge-reranker-v2-m3), en local uniquement.
Ollama n'expose pas de point d'entrée de reranking : le reranker tourne donc
dans un llama-server séparé, sur 127.0.0.1.
"""
from __future__ import annotations

import httpx

from ..moteur import ErreurMoteur, _boucle_locale


class RerankerAucun:
    nom = "aucun"

    def reordonner(self, question: str, candidats: list[dict], n: int) -> list[dict]:
        return candidats[:n]


class RerankerLlamaServer:
    nom = "llama-server"

    def __init__(self, url: str, modele: str = "", delai_s: float = 60, hotes_autorises=()):
        _boucle_locale(url, hotes_autorises)
        self.url, self.modele = url.rstrip("/"), modele
        self.client = httpx.Client(timeout=delai_s, trust_env=False)

    def reordonner(self, question: str, candidats: list[dict], n: int) -> list[dict]:
        if not candidats:
            return []
        docs = [f"{c['entete']}\n\n{c['texte']}"[:4000] for c in candidats]
        try:
            r = self.client.post(self.url + "/v1/rerank", json={"model": self.modele, "query": question,
                                                                 "documents": docs, "top_n": n})
            r.raise_for_status()
        except httpx.HTTPError as e:
            raise ErreurMoteur(f"Reranker injoignable : {e}") from e
        res = []
        for x in sorted(r.json()["results"], key=lambda x: -x["relevance_score"])[:n]:
            c = dict(candidats[x["index"]])
            c["score_reranker"] = round(x["relevance_score"], 4)
            res.append(c)
        return res


def creer(cfg: dict):
    t = (cfg or {}).get("type", "aucun")
    if t == "aucun":
        return RerankerAucun()
    if t == "llama-server":
        return RerankerLlamaServer(cfg["url"], cfg.get("modele", ""), hotes_autorises=cfg.get("hotes_autorises", ()))
    raise ValueError(f"Reranker inconnu : {t}")
