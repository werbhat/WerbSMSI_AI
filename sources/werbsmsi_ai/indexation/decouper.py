# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Découpage des sections en passages (roadmap §9.3).

- Passages de 300 à 800 mots, chevauchement de 10–15 % quand une section est coupée.
- Découpage sur la structure : sections voisines d'un même chapitre fusionnées
  jusqu'à la taille minimale ; une mesure = un passage (jamais fusionnée).
- En-tête de contexte placé avant le texte pour l'embedding et les mots-clés
  (« WerbNIS2 › Objectif 1 › Rubrique 1 › Mesure 1.1-EI/EE ») (§14.2 n° 4).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, asdict, field

from .extraire import Section


@dataclass
class Passage:
    uid: str
    source: str
    module: str
    origine: str
    referentiel: str
    mesure: str
    titre: str                  # titre le plus précis
    chemin: list[str]
    entete: str
    texte: str
    version: str
    ancre: str
    niveau: str
    confiance: str
    priorite: str
    etiquette: str
    mots: int
    empreinte: str = ""
    extra: dict = field(default_factory=dict)

    def texte_embedding(self) -> str:
        return f"{self.entete}\n\n{self.texte}"

    def dict(self) -> dict:
        return asdict(self)


def compter_mots(t: str) -> int:
    return len(re.findall(r"\S+", t))


def _entete(sec: Section, chemin: list[str]) -> str:
    morceaux = [sec.module]
    if sec.titre_doc and sec.titre_doc not in chemin:
        morceaux.append(sec.titre_doc)
    morceaux += chemin
    return " › ".join(m for m in morceaux if m)


def _prefixe_commun(chemins: list[list[str]]) -> list[str]:
    res = []
    for niveau in zip(*chemins):
        if all(x == niveau[0] for x in niveau):
            res.append(niveau[0])
        else:
            break
    return res


def _fenetres(texte: str, mots_max: int, chevauchement: float) -> list[str]:
    """Coupe un texte trop long par paragraphes, en fenêtres de ≤ mots_max avec chevauchement."""
    paragraphes = [p for p in re.split(r"\n\s*\n", texte) if p.strip()]
    unites: list[str] = []
    for p in paragraphes:                      # un paragraphe géant est coupé par phrases, puis par mots
        if compter_mots(p) <= mots_max:
            unites.append(p)
            continue
        for ph in re.split(r"(?<=[.!?;])\s+", p):
            mots = ph.split()
            for i in range(0, len(mots), mots_max):
                unites.append(" ".join(mots[i:i + mots_max]))
    recouvrement = max(1, int(mots_max * chevauchement))
    res, courant, n = [], [], 0
    for u in unites:
        m = compter_mots(u)
        if courant and n + m > mots_max:
            res.append("\n\n".join(courant))
            garde, k = [], 0                   # reprise des dernières unités (≈ chevauchement)
            for x in reversed(courant):
                k += compter_mots(x)
                if k > recouvrement:
                    break
                garde.insert(0, x)
            courant, n = garde, sum(compter_mots(x) for x in garde)
        courant.append(u)
        n += m
    if courant:
        res.append("\n\n".join(courant))
    return res


def _passage(sec: Section, chemin: list[str], texte: str, n_partie: int = 0, total: int = 1) -> Passage:
    titre = chemin[-1] if chemin else sec.titre_doc
    if total > 1:
        titre = f"{titre} (partie {n_partie + 1}/{total})"
    entete = _entete(sec, chemin)
    base = f"{sec.source}|{'›'.join(chemin)}|{n_partie}|{texte}"
    return Passage(
        uid=hashlib.sha256(base.encode("utf-8")).hexdigest()[:16], source=sec.source, module=sec.module,
        origine=sec.origine, referentiel=sec.referentiel, mesure=sec.mesure, titre=titre, chemin=list(chemin),
        entete=entete, texte=texte, version=sec.version, ancre=sec.ancre, niveau=sec.niveau,
        confiance=sec.confiance, priorite=sec.priorite, etiquette=sec.etiquette, mots=compter_mots(texte),
        empreinte=hashlib.sha256(f"{entete}\n\n{texte}".encode("utf-8")).hexdigest(), extra=dict(sec.extra))


def decouper(sections: list[Section], mots_min: int = 300, mots_max: int = 800,
             chevauchement: float = 0.12) -> list[Passage]:
    passages: list[Passage] = []
    groupe: list[Section] = []

    def vider():
        if not groupe:
            return
        tete = groupe[0]
        if len(groupe) == 1:
            chemin = tete.chemin
            texte = tete.texte
        else:                                  # sections fusionnées : préfixe commun + sous-titres dans le texte
            chemin = _prefixe_commun([s.chemin for s in groupe])
            if not chemin and groupe[0].chemin and groupe[-1].chemin:
                chemin = [f"{groupe[0].chemin[0]} … {groupe[-1].chemin[0]}"[:120]] \
                    if groupe[0].chemin[0] != groupe[-1].chemin[0] else groupe[0].chemin[:1]
            morceaux = []
            for s in groupe:
                sous = " › ".join(s.chemin[len(_prefixe_commun([s.chemin, chemin])):]) if chemin else " › ".join(s.chemin)
                morceaux.append(f"{sous}\n{s.texte}" if sous else s.texte)
            texte = "\n\n".join(morceaux)
        fen = _fenetres(texte, mots_max, chevauchement) if compter_mots(texte) > mots_max else [texte]
        for i, f in enumerate(fen):
            passages.append(_passage(tete, chemin, f, i, len(fen)))
        groupe.clear()

    for sec in sections:
        if sec.unite:
            vider()
            groupe.append(sec)
            vider()
            continue
        meme_doc = groupe and groupe[0].source == sec.source
        n = sum(compter_mots(s.texte) for s in groupe)
        if groupe and (not meme_doc or n >= mots_min or n + compter_mots(sec.texte) > mots_max):
            vider()
        groupe.append(sec)
    vider()
    # Doublons exacts (même en-tête et même texte) : un seul passage (§14.4 n° 15)
    vus, uniques = set(), []
    for p in passages:
        if p.empreinte not in vus:
            vus.add(p.empreinte)
            uniques.append(p)
    return uniques
