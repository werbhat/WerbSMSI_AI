# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Construction de l'assistant depuis la configuration figée, avec ses contrôles.

Contrôles au démarrage (roadmap §11 Intégrité, §17 phase 2 « configuration figée ») :
- modèles installés dans le moteur = modèles actifs du registre, empreintes identiques ;
- index construit avec le modèle d'embedding de la configuration ;
- empreinte du fichier des schémas d'outils (contre l'empoisonnement des descriptions) ;
- intégrité du journal d'audit (chaîne d'empreintes).
Un écart rend l'assistant « dégradé » : la passerelle refuse alors les questions.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from . import PRODUIT, VERSION, moteur as M, skills as S
from .assistant import Assistant
from .contexte.prompt import Assembleur
from .recherche import reranker as R
from .recherche.hybride import Recherche
from .securite.harness import Harness, charger_outils
from .securite.journal import JournalAudit, JournalQuestions


@dataclass
class Etat:
    pret: bool = True
    alertes: list[str] = field(default_factory=list)
    infos: dict = field(default_factory=dict)

    def alerter(self, msg: str) -> None:
        self.pret = False
        self.alertes.append(msg)


def lire_registre_modeles(cfg) -> dict:
    f = cfg.chemin("config/modeles.json")
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {"modeles": []}


def verifier_modeles(cfg, moteur: M.Moteur, etat: Etat) -> None:
    mcfg = cfg.section("moteur")
    if moteur.nom == "simule":
        etat.infos["modeles"] = "moteur simulé (aucun modèle)"
        return
    reg = lire_registre_modeles(cfg)
    attendus = {m["nom"]: m.get("empreinte", "") for m in reg.get("modeles", [])}
    try:
        installes = moteur.modeles_installes()
    except M.ErreurMoteur as e:
        etat.alerter(f"moteur injoignable : {e}")
        return
    controle = {}
    for role, nom in (("chat", mcfg.get("modele_chat")), ("embedding", mcfg.get("modele_embedding"))):
        if reg.get("actif", {}).get(role) and reg["actif"][role] != nom:
            etat.alerter(f"modèle {role} de la configuration ({nom}) différent du modèle actif du registre ({reg['actif'][role]})")
        if nom not in attendus:
            etat.alerter(f"modèle {nom} absent du registre des modèles")
            continue
        if moteur.nom == "ollama":
            if nom not in installes:
                etat.alerter(f"modèle {nom} non installé dans le moteur")
                continue
            if mcfg.get("verifier_empreintes", True) and attendus[nom] and installes[nom] != attendus[nom]:
                etat.alerter(f"empreinte du modèle {nom} différente de celle du registre")
        controle[nom] = attendus[nom]
    etat.infos["modeles"] = controle


def construire(cfg, moteur: M.Moteur | None = None) -> tuple[Assistant | None, Etat]:
    etat = Etat()
    moteur = moteur or M.creer(cfg.section("moteur"))
    etat.infos.update({"produit": PRODUIT, "version": VERSION, "moteur": moteur.nom, "version_moteur": moteur.version()})
    verifier_modeles(cfg, moteur, etat)

    jcfg = cfg.section("journal")
    audit = JournalAudit(cfg.chemin(jcfg.get("audit", "donnees/journaux/audit.jsonl")))
    integre, n, msg = audit.verifier()
    etat.infos["journal_audit"] = {"lignes": n, "etat": msg}
    if not integre:
        etat.alerter(f"journal d'audit : {msg}")
    questions = JournalQuestions(cfg.chemin(jcfg.get("questions", "donnees/journaux/questions.jsonl")),
                                 jcfg.get("questions_actif", False), jcfg.get("anonymiser", True))

    outils, empreinte_outils = charger_outils()
    etat.infos["schemas_outils"] = empreinte_outils
    etat.infos["outils_actifs"] = sorted(o.name for o in outils.values() if o.meta.get("actif"))
    attendue = cfg.section("empreintes").get("schemas_outils")
    if attendue and attendue != empreinte_outils:
        etat.alerter("empreinte des schémas d'outils différente de celle de la configuration")
    ocfg = cfg.section("outils")
    harness = Harness(outils, audit, cfg.section("limites"), actifs=ocfg.get("actifs", []), execution=ocfg.get("execution", "portail"))
    etat.infos["outils_actifs"] = sorted(o.name for o in outils.values() if harness.est_actif(o))
    etat.infos["execution_outils"] = harness.execution

    scfg = cfg.section("skills")
    registre = S.Registre(cfg.chemin(scfg.get("dossier", "skills")), cfg.chemin(scfg.get("registre", "skills/registre.json")),
                          audit, outils)
    etat.infos["skills_publiees"] = [s["nom"] for s in registre.lire().get("skills", []) if s.get("statut") == "publiee"]

    recherche = None
    try:
        modele_emb = "simule" if moteur.nom == "simule" else cfg.section("moteur").get("modele_embedding")
        recherche = Recherche(cfg.chemin(cfg.section("index").get("sqlite", "donnees/index.sqlite")), moteur,
                              cfg.section("recherche"), modele_emb)
        etat.infos["index"] = {k: recherche.meta.get(k) for k in ("version_corpus", "passages", "cree_le",
                                                                   "modele_embedding", "repartition")}
    except (FileNotFoundError, ValueError) as e:
        etat.alerter(f"index : {e}")
    etat.infos["version_prefixe"] = Assembleur(cfg.section("contexte")).version_prefixe
    etat.infos["reranker"] = cfg.section("reranker").get("type", "aucun")
    if recherche is None:
        return None, etat
    assistant = Assistant(cfg, moteur, recherche, R.creer(cfg.section("reranker")), harness, registre, audit, questions)
    return assistant, etat
