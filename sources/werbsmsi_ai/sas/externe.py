# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Corpus externe (roadmap §15.4) : sources validées, séparées du corpus interne.

Chaque source publiée a sa fiche dans config/sources.json et son texte extrait
dans corpus/externe/<id>/texte.md. Les sources obsolètes restent indexées
(historique, comparaison de versions) mais sont exclues des réponses par défaut ;
les sources retirées, rejetées ou en attente ne sont jamais indexées.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..indexation.extraire import Section, extraire_markdown

STATUTS_INDEXES = {"publiee", "obsolete"}


def lire_registre(cfg) -> dict:
    f = cfg.chemin(cfg.section("sas").get("registre_sources", "config/sources.json"))
    return json.loads(f.read_text(encoding="utf-8"))


def ecrire_registre(cfg, reg: dict) -> None:
    f = cfg.chemin(cfg.section("sas").get("registre_sources", "config/sources.json"))
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(f)


def etiquette(fiche: dict, page: str = "") -> str:
    v = f" v{fiche['version']}" if fiche.get("version") else ""
    tiers = " – document tiers" if fiche.get("confiance") == "tiers" else ""
    return f"[{fiche.get('editeur', '?')} – {fiche.get('titre', fiche['id'])[:60]}{v}{tiers}{page}]"


def sections_externes(cfg) -> list[Section]:
    dossier = cfg.chemin(cfg.section("corpus").get("externe", "corpus/externe"))
    reg = lire_registre(cfg)
    res: list[Section] = []
    for fiche in reg.get("sources", []):
        if fiche.get("statut") not in STATUTS_INDEXES:
            continue
        base = dossier / fiche["id"]
        if not (base / "texte.md").is_file():
            continue
        niveau = fiche.get("droits") or "tous"
        for s in extraire_markdown(base, "texte.md", origine="externe", module=fiche.get("editeur", "Externe"),
                                   priorite="P1", confiance=fiche.get("confiance", "tiers")):
            s.source = f"externe/{fiche['id']}"
            s.titre_doc = fiche.get("titre", s.titre_doc)
            s.version = fiche.get("version", "")
            s.referentiel = ", ".join(fiche.get("referentiels_lies", []))
            s.niveau = niveau
            s.ancre = f"externe:{fiche['id']}"
            s.etiquette = etiquette(fiche)
            s.extra = {"statut": fiche["statut"], "source_id": fiche["id"], "editeur": fiche.get("editeur", "")}
            res.append(s)
    return res
