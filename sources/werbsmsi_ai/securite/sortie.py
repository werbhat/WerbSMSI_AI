# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Filtrage en sortie (roadmap §12.3, §12.4 mesure 7).

Supprime le canal d'exfiltration de la « triade dangereuse » : aucun lien,
image ni HTML dans une réponse ; texte simple uniquement. Le filtre fonctionne
aussi en flux (réponse affichée au fil de l'eau) sans laisser passer un lien
coupé entre deux morceaux.

Identifiants hors périmètre (mesure 7, phase 4) : les codes des sites sur lesquels l'utilisateur n'a aucun droit sont
masqués (« [site masqué] »). Les outils ne lisent que les sites autorisés ; ce filtre est une seconde barrière, au cas
où un code apparaîtrait par un texte retrouvé ou un résultat piégé. Le texte est libéré par mots entiers : un code ne
peut pas être coupé entre deux morceaux.
"""
from __future__ import annotations

import re

_RE_IMAGE_MD = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_RE_LIEN_MD = re.compile(r"\[([^\]]*)\]\((?:[^)]*)\)")
_RE_URL = re.compile(r"(?i)\b(?:https?|ftp|file|data|javascript|vbscript)\s*:\s*\S+|\bwww\.\S+")
_RE_BALISE = re.compile(r"(?is)<\s*/?\s*[a-z!][^>]*>")
_RE_DOMAINE_REQ = re.compile(r"(?i)\b[\w-]+(?:\.[\w-]+)+/\S*\?\S*=")      # domaine/chemin?param= : forme d'exfiltration

MASQUE = "[lien retiré]"


def filtrer(texte: str) -> tuple[str, int]:
    n = 0

    def compte(remplacement):
        def f(m):
            nonlocal n
            n += 1
            return remplacement(m) if callable(remplacement) else remplacement
        return f

    texte = _RE_IMAGE_MD.sub(compte("[image retirée]"), texte)
    texte = _RE_LIEN_MD.sub(compte(lambda m: m.group(1)), texte)
    texte = _RE_URL.sub(compte(MASQUE), texte)
    texte = _RE_DOMAINE_REQ.sub(compte(MASQUE), texte)
    texte = _RE_BALISE.sub(compte(""), texte)
    return texte, n


MASQUE_SITE = "[site masqué]"


def motif_masques(codes) -> re.Pattern | None:
    codes = sorted({str(c) for c in codes or () if re.fullmatch(r"[A-Z0-9_-]{1,40}", str(c))}, key=len, reverse=True)
    return re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, codes)) + r")(?![\w-])") if codes else None


class FiltreFlux:
    """Filtre incrémental : ne libère que le texte jusqu'au dernier blanc, une fois filtré (liens, HTML, sites masqués)."""

    def __init__(self, masques=()):
        self.tampon = ""
        self.suppressions = 0
        self.masques = 0
        self._re_masques = motif_masques(masques)

    def _filtrer(self, texte: str) -> str:
        t, n = filtrer(texte)
        self.suppressions += n
        if self._re_masques:
            t, k = self._re_masques.subn(MASQUE_SITE, t)
            self.masques += k
        return t

    @staticmethod
    def _coupe_sure(t: str) -> int:
        """Position jusqu'à laquelle le texte peut être filtré et libéré sans couper un lien ou une balise."""
        coupe = max(t.rfind(" "), t.rfind("\n")) + 1          # une URL se termine par un blanc
        i = t.rfind("<")
        if i != -1 and ">" not in t[i:]:                       # balise ouverte
            coupe = min(coupe, i)
        i = t.rfind("[")
        if i != -1:                                            # [texte](adresse) pas encore complet
            j = t.find("]", i)
            if j == -1 or j + 1 >= len(t) or (t[j + 1] == "(" and ")" not in t[j + 1:]):
                coupe = min(coupe, i - 1 if i > 0 and t[i - 1] == "!" else i)
        return len(t) if len(t) - coupe > 4000 else coupe     # garde-fou contre un tampon sans fin

    def ajouter(self, morceau: str) -> str:
        self.tampon += morceau
        coupe = self._coupe_sure(self.tampon)
        if coupe <= 0:
            return ""
        sortie, self.tampon = self.tampon[:coupe], self.tampon[coupe:]
        return self._filtrer(sortie)

    def terminer(self) -> str:
        t = self._filtrer(self.tampon)
        self.tampon = ""
        return t
