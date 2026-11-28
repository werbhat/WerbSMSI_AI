# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Droits de l'utilisateur, d'après la matrice du socle (charte §5.11).

Un rôle par colonne : GROUPE et chaque code de site (lecteur < editeur <
administrateur). Un site se consulte avec un rôle sur ce site ou sur le groupe.
Ces fonctions sont la seule source de décision sur les droits : le modèle n'en
prend aucune (§12.1).
"""
from __future__ import annotations

from .ticket import GROUPE, ROLES


def rang(role: str) -> int:
    return ROLES.index(role) if role in ROLES else -1


def role(compte: dict, colonne: str) -> str:
    r = (compte or {}).get("droits", {}).get(colonne, "")
    return r if r in ROLES else ""


def peut(compte: dict, colonne: str, minimum: str = "lecteur") -> bool:
    return rang(role(compte, colonne)) >= rang(minimum)


def peut_site(compte: dict, site: str, minimum: str = "lecteur") -> bool:
    """Consulter un site : rôle sur ce site ou sur le groupe."""
    return peut(compte, site, minimum) or peut(compte, GROUPE, minimum)


def sites_autorises(compte: dict, sites_connus: list[str] | None = None, minimum: str = "lecteur") -> list[str]:
    if peut(compte, GROUPE, minimum):
        return sorted(set(sites_connus or []) | {k for k in compte.get("droits", {}) if k != GROUPE})
    return sorted(k for k, r in compte.get("droits", {}).items() if k != GROUPE and rang(r) >= rang(minimum))


def roles_metier(compte: dict) -> set[str]:
    """Rôles de la matrice, traduits pour les skills (rssi = administrateur du groupe, referent_site = éditeur d'un site)."""
    res = set()
    for col, r in (compte or {}).get("droits", {}).items():
        res.add(r)
        if col == GROUPE and r == "administrateur":
            res.add("rssi")
        if col != GROUPE and rang(r) >= rang("editeur"):
            res.add("referent_site")
    return res


def passage_autorise(compte: dict | None, passage: dict) -> bool:
    """Niveau d'accès d'un passage : tous | groupe | site:<CODE> | role:<role>."""
    n = passage.get("niveau") or "tous"
    if n == "tous":
        return True
    if compte is None:
        return False
    if n == "groupe":
        return peut(compte, GROUPE)
    if n.startswith("site:"):
        return peut_site(compte, n[5:])
    if n.startswith("role:"):
        return n[5:] in roles_metier(compte)
    return False                       # niveau inconnu : refus par défaut
