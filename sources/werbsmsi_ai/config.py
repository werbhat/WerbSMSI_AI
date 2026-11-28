# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Lecture de la configuration figée (config/werbsmsi_ai.json).

Les chemins de la configuration sont relatifs au dossier du module. La variable
d'environnement WERBSMSI_AI_CONFIG permet d'utiliser un autre fichier (tests,
système IA cible).

Réglages propres à l'installation (dossier de l'espace, hôte d'écoute…) : config/local.json,
écrit par outils/installer.py, jamais versionné, fusionné par-dessus la configuration figée
quand celle-ci est le fichier par défaut.
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

RACINE_MODULE = Path(__file__).resolve().parents[2]
FICHIER_DEFAUT = RACINE_MODULE / "config" / "werbsmsi_ai.json"
FICHIER_LOCAL = RACINE_MODULE / "config" / "local.json"


class Config(dict):
    """Configuration : dictionnaire + résolution des chemins relatifs au module."""

    def __init__(self, donnees: dict, racine: Path):
        super().__init__(donnees)
        self.racine = racine

    def chemin(self, relatif: str | os.PathLike) -> Path:
        p = Path(relatif)
        return p if p.is_absolute() else (self.racine / p).resolve()

    def section(self, nom: str) -> dict:
        return self.get(nom, {})


def charger(fichier: str | os.PathLike | None = None, surcharges: dict | None = None) -> Config:
    fichier = Path(fichier or os.environ.get("WERBSMSI_AI_CONFIG") or FICHIER_DEFAUT)
    donnees = json.loads(fichier.read_text(encoding="utf-8"))
    if fichier.resolve() == FICHIER_DEFAUT.resolve() and FICHIER_LOCAL.is_file():
        donnees = fusionner(donnees, json.loads(FICHIER_LOCAL.read_text(encoding="utf-8")))
    if surcharges:
        donnees = fusionner(donnees, surcharges)
    racine = Path(donnees.get("racine_module") or RACINE_MODULE)
    return Config(donnees, racine)


def fusionner(base: dict, ajout: dict) -> dict:
    """Fusion récursive (les valeurs de `ajout` l'emportent)."""
    res = copy.deepcopy(base)
    for k, v in ajout.items():
        if isinstance(v, dict) and isinstance(res.get(k), dict):
            res[k] = fusionner(res[k], v)
        else:
            res[k] = copy.deepcopy(v)
    return res
