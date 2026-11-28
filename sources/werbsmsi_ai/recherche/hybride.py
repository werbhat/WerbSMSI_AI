# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Recherche hybride (roadmap §8.3, §14.1 étape 4).

Trois signaux fusionnés par rang réciproque (RRF) :
1. identifiant de mesure reconnu dans la question (« 1.1-EI/EE », « SR 3.1 »,
   « A.5.23 », « EX-CARTO ») : correspondance exacte, prioritaire ;
2. mots-clés (FTS5, BM25, sans accents) : bon pour les termes précis ;
3. vecteurs (sqlite-vec, cosinus) : bon pour le sens.

Le filtrage par droits (niveau d'accès du passage) est appliqué ici, par du
code, jamais par le modèle (§11 Cloisonnement, §12.1).
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Callable

from ..indexation.indexer import ouvrir_sqlite, vecteur_binaire
from ..moteur import Moteur

MOTS_VIDES = set("""
a à au aux avec ce ces cet cette comment dans de des du elle en est et être il ils je la le les leur lui ma
mais me même mes moi mon ne nos notre nous on ou où par pas pour qu que quel quelle quelles quels qui sa sans
se ses son sont sur ta te tes toi ton tu un une vos votre vous y faut faire fait peut doit dois quoi quand
est-ce cela ça celle celui ceux plus moins très bien aussi comme alors donc avoir ont été sera seront suis
""".split())

RE_IDENTIFIANTS = [                                                                     # du plus précis au plus général
    re.compile(r"\b((?:SR|CR|RE)\s?\d{1,2}\.\d{1,2}(?:\s?RE\s?\(?\d{1,2}\)?)?)\b", re.I),  # IEC 62443
    re.compile(r"\b(A\.\d{1,2}\.\d{1,2})\b"),                                            # ISO 27001 annexe A
    re.compile(r"\b(EX-[A-Z]{2,})\b"),                                                   # WerbCartoSI
    re.compile(r"\b(ZCR\s?\d)\b", re.I),                                                 # IEC 62443-3-2
    re.compile(r"\b(\d{1,2}\.[A-Z]?\.?\d{1,2}(?:-E[IE](?:/EE)?)?)\b"),                    # NIS2 1.1-EI/EE, 5.A.1-EE
]


RE_OBJECTIF = re.compile(r"\bobjectif\s+(?:de\s+s[ée]curit[ée]\s+)?(?:NIS\s?2\s+)?(?:n[°o]\s*)?(\d{1,2})\b", re.I)


def identifiants(question: str) -> list[str]:
    """Identifiants de mesure cités, dans l'ordre de la question (un fragment n'est pris qu'une fois)."""
    pris: list[tuple[int, int, str]] = [(m.start(), m.end(), f"OBJECTIF {m.group(1)}") for m in RE_OBJECTIF.finditer(question)]
    for r in RE_IDENTIFIANTS:
        for m in r.finditer(question):
            if any(m.start(1) < f and m.end(1) > d for d, f, _ in pris):
                continue
            pris.append((m.start(1), m.end(1), re.sub(r"\s+", " ", m.group(1).strip()).upper()))
    res = []
    for _, _, v in sorted(pris):
        if v not in res:
            res.append(v)
    return res


def requete_fts(question: str) -> str:
    mots = [m for m in re.findall(r"\w+", question.lower()) if len(m) >= 3 and m not in MOTS_VIDES]
    vus = []
    for m in mots:
        if m not in vus:
            vus.append(m)
    return " OR ".join(f'"{m}"' for m in vus[:24])


def rrf(classements: list[tuple[list[int], float]], k: int = 60) -> dict[int, float]:
    scores: dict[int, float] = {}
    for ids, poids in classements:
        for rang, i in enumerate(ids):
            scores[i] = scores.get(i, 0.0) + poids / (k + rang + 1)
    return scores


class Recherche:
    """Recherche dans l'index SQLite (phase 2)."""

    COLONNES = ("id", "uid", "source", "module", "origine", "referentiel", "mesure", "titre", "chemin", "entete",
                "texte", "version", "ancre", "niveau", "confiance", "priorite", "etiquette", "mots", "empreinte",
                "statut", "extra")

    def __init__(self, chemin: str | Path, moteur: Moteur, cfg_recherche: dict | None = None,
                 modele_attendu: str | None = None):
        self.chemin = Path(chemin)
        if not self.chemin.is_file():
            raise FileNotFoundError(f"Index absent : {self.chemin} (lancer outils/indexer.py).")
        self.db = ouvrir_sqlite(self.chemin, lecture_seule=True)
        self.moteur = moteur
        self.cfg = cfg_recherche or {}
        self.meta = {k: json.loads(v) for k, v in self.db.execute("SELECT cle, valeur FROM meta")}
        if modele_attendu and self.meta.get("modele_embedding") not in (modele_attendu, "simule" if moteur.nom == "simule" else None):
            raise ValueError(f"Index construit avec {self.meta.get('modele_embedding')}, configuration : {modele_attendu}. "
                             "Réindexer avant de changer de modèle d'embedding.")

    def fermer(self) -> None:
        self.db.close()

    def _lignes(self, ids: list[int]) -> dict[int, dict]:
        if not ids:
            return {}
        q = f"SELECT {', '.join(self.COLONNES)} FROM passages WHERE id IN ({','.join('?' * len(ids))})"
        res = {}
        for ligne in self.db.execute(q, ids):
            d = dict(zip(self.COLONNES, ligne))
            d["chemin"] = json.loads(d["chemin"] or "[]")
            d["extra"] = json.loads(d["extra"] or "{}")
            res[d["id"]] = d
        return res

    def par_identifiant(self, ids_mesure: list[str], n: int) -> list[int]:
        res = []
        for ident in ids_mesure:
            for (i,) in self.db.execute(
                    "SELECT id FROM passages WHERE upper(mesure) = ? OR upper(mesure) LIKE ? ORDER BY length(mesure) LIMIT ?",
                    (ident, ident + "-%", n)):
                if i not in res:
                    res.append(i)
        return res

    def par_mots_cles(self, question: str, n: int) -> list[int]:
        q = requete_fts(question)
        if not q:
            return []
        try:
            return [i for (i,) in self.db.execute(
                "SELECT rowid FROM passages_fts WHERE passages_fts MATCH ? ORDER BY bm25(passages_fts, 3.0, 1.0, 5.0) LIMIT ?",
                (q, n))]
        except Exception:
            return []

    def par_vecteur(self, vecteur: list[float], n: int) -> list[int]:
        return [i for (i, _) in self.db.execute(
            "SELECT rowid, distance FROM passages_vec WHERE embedding MATCH ? AND k = ? ORDER BY distance",
            (vecteur_binaire(vecteur), n))]

    def rechercher(self, question: str, *, n: int | None = None, autorise: Callable[[dict], bool] | None = None,
                   inclure_obsoletes: bool | None = None, trace: dict | None = None) -> list[dict]:
        n = n or self.cfg.get("candidats", 25)
        inclure_obsoletes = self.cfg.get("inclure_obsoletes", False) if inclure_obsoletes is None else inclure_obsoletes
        large = n * 3                                  # marge : le filtrage par droits vient après
        ids_mesure = identifiants(question)
        exacts = self.par_identifiant(ids_mesure, 5)
        mots = self.par_mots_cles(question, large)
        vec = self.par_vecteur(self.moteur.embed([question])[0], large)
        scores = rrf([(exacts, 3.0), (mots, 1.0), (vec, 1.0)], self.cfg.get("rrf_k", 60))
        ordre = sorted(scores, key=lambda i: -scores[i])
        lignes = self._lignes(ordre)
        res = []
        for i in ordre:
            d = lignes.get(i)
            if not d:
                continue
            if d["statut"] != "publiee" and not (inclure_obsoletes and d["statut"] == "obsolete"):
                continue
            if autorise and not autorise(d):
                continue
            d["score"] = round(scores[i], 5)
            d["signaux"] = {"identifiant": i in exacts, "mots_cles": mots.index(i) + 1 if i in mots else None,
                            "vecteur": vec.index(i) + 1 if i in vec else None}
            res.append(d)
            if len(res) >= n:
                break
        if trace is not None:
            trace.update({"identifiants": ids_mesure, "requete_fts": requete_fts(question),
                          "candidats": [{"uid": d["uid"], "etiquette": d["etiquette"], "score": d["score"],
                                         **d["signaux"]} for d in res]})
        return res


class RechercheJSON:
    """Recherche de phase 1 : index.json chargé en mémoire, cosinus + identifiants."""

    def __init__(self, chemin: str | Path, moteur: Moteur):
        d = json.loads(Path(chemin).read_text(encoding="utf-8"))
        self.meta, self.passages, self.moteur = d["meta"], d["passages"], moteur
        for p in self.passages:
            n = math.sqrt(sum(x * x for x in p["vecteur"])) or 1.0
            p["_norme"] = n

    def rechercher(self, question: str, *, n: int = 5, **_) -> list[dict]:
        q = self.moteur.embed([question])[0]
        nq = math.sqrt(sum(x * x for x in q)) or 1.0
        ids = set(identifiants(question))
        res = []
        for p in self.passages:
            cos = sum(a * b for a, b in zip(q, p["vecteur"])) / (nq * p["_norme"])
            bonus = 1.0 if p.get("mesure", "").upper() in ids or any(p.get("mesure", "").upper().startswith(i + "-") for i in ids) else 0.0
            res.append((cos + bonus, p))
        res.sort(key=lambda x: -x[0])
        return [{**{k: v for k, v in p.items() if k not in ("vecteur", "_norme")}, "score": round(s, 4)} for s, p in res[:n]]
