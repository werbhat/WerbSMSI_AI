# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Harness : contrôle des appels d'outils (roadmap §12.1, §12.4).

« Le modèle propose, le harness décide. » Chaque demande d'outil passe, dans
l'ordre, par des contrôles déterministes ; le premier qui échoue refuse
l'appel, et toute décision est journalisée :

  1. outil dans la liste blanche (défini dans le code, actif, autorisé par la skill) ;
  2. paramètres conformes au schéma (types, valeurs, longueur ; paramètre inconnu rejeté) ;
  3. droits de l'utilisateur (rôle minimal ; paramètre `site` restreint à ses sites) ;
  4. limites (≤ N appels par question, délai, taille du résultat) ;
  5. écriture → refusée (aucune écriture tant que la validation humaine n'existe pas).

Le résultat d'un outil est rendu au modèle comme DONNÉE balisée (mesure 6).
Aucun outil n'est actif en phase 2 : le mécanisme est en place et testé.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..contexte.prompt import neutraliser
from . import droits as D

FICHIER_SCHEMAS = Path(__file__).resolve().parents[1] / "outils" / "schemas.json"


@dataclass
class Outil:
    name: str
    description: str
    inputSchema: dict
    annotations: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)
    executeur: Callable[[dict, dict], object] | None = None

    @property
    def lecture_seule(self) -> bool:
        return bool(self.annotations.get("readOnlyHint")) and not self.annotations.get("destructiveHint")

    def schema_mcp(self) -> dict:
        return {"name": self.name, "description": self.description, "inputSchema": self.inputSchema,
                "annotations": self.annotations}


@dataclass
class Decision:
    accepte: bool
    motif: str
    outil: str
    parametres: dict


def charger_outils(fichier: Path = FICHIER_SCHEMAS) -> tuple[dict[str, Outil], str]:
    """Outils déclarés + empreinte du fichier de schémas (protection contre l'empoisonnement des descriptions)."""
    brut = fichier.read_bytes()
    d = json.loads(brut)
    res = {o["name"]: Outil(o["name"], o["description"], o["inputSchema"], o.get("annotations", {}), o.get("x-werbsmsi", {}))
           for o in d["outils"]}
    return res, "sha256:" + hashlib.sha256(brut).hexdigest()


# --------------------------------------------------------------------------- validation de schéma (sous-ensemble strict)

def valider(schema: dict, valeurs) -> list[str]:
    erreurs: list[str] = []
    if schema.get("type") != "object" or not isinstance(valeurs, dict):
        return ["paramètres : un objet est attendu"]
    props, requis = schema.get("properties", {}), schema.get("required", [])
    for k in valeurs:
        if k not in props:
            erreurs.append(f"paramètre inconnu : {k}")
    for k in requis:
        if k not in valeurs:
            erreurs.append(f"paramètre manquant : {k}")
    for k, v in valeurs.items():
        s = props.get(k)
        if not s:
            continue
        t = s.get("type")
        if t == "string":
            if not isinstance(v, str):
                erreurs.append(f"{k} : texte attendu"); continue
            if len(v) > s.get("maxLength", 200) or len(v) < s.get("minLength", 0):
                erreurs.append(f"{k} : longueur hors limites")
            if "pattern" in s and not re.fullmatch(s["pattern"], v):
                erreurs.append(f"{k} : format refusé")
        elif t == "integer":
            if not isinstance(v, int) or isinstance(v, bool):
                erreurs.append(f"{k} : entier attendu"); continue
        elif t == "number":
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                erreurs.append(f"{k} : nombre attendu"); continue
        elif t == "boolean":
            if not isinstance(v, bool):
                erreurs.append(f"{k} : booléen attendu"); continue
        else:
            erreurs.append(f"{k} : type non pris en charge"); continue
        if "enum" in s and v not in s["enum"]:
            erreurs.append(f"{k} : valeur non autorisée")
        if t in ("integer", "number"):
            if "minimum" in s and v < s["minimum"] or "maximum" in s and v > s["maximum"]:
                erreurs.append(f"{k} : valeur hors limites")
    return erreurs


# --------------------------------------------------------------------------- harness

class Harness:
    """`execution` : « passerelle » (l'outil a un exécuteur local) ou « portail » (option A : l'outil s'exécute chez le client,
    qui annonce les outils qu'il sait exécuter ; la passerelle ne lit jamais les données métier). `actifs` : outils activés
    par la configuration (le fichier des schémas, protégé par empreinte, n'est pas modifié)."""

    def __init__(self, outils: dict[str, Outil], journal, limites: dict | None = None, *, actifs=None,
                 execution: str = "passerelle"):
        self.outils = outils
        self.journal = journal
        self.limites = limites or {}
        self.actifs = set(actifs or ())
        self.execution = execution

    def est_actif(self, o: Outil) -> bool:
        return bool(o.meta.get("actif")) or o.name in self.actifs

    def executable(self, o: Outil, outils_client) -> bool:
        if self.execution == "portail":
            return outils_client is not None and o.name in outils_client
        return o.executeur is not None

    def liste_blanche(self, compte: dict, outils_skill: list[str] | None = None, outils_client=None) -> list[Outil]:
        """Outils proposables au modèle pour cet utilisateur (et cette skill : intersection, jamais plus), exécutables
        par ce client (option A : seulement ceux que le portail annonce)."""
        res = []
        for o in self.outils.values():
            if not self.est_actif(o) or not o.lecture_seule or not self.executable(o, outils_client):
                continue
            if not any(D.rang(r) >= D.rang(o.meta.get("role_min", "lecteur")) for r in compte.get("droits", {}).values()):
                continue
            if outils_skill is not None and o.name not in outils_skill:
                continue
            res.append(o)
        return sorted(res, key=lambda o: o.name)

    def controler(self, appel: dict, compte: dict, *, n_appels: int, outils_skill: list[str] | None = None,
                  id_question: str = "", outils_client=None) -> Decision:
        nom = str(appel.get("nom") or "")[:80]
        params = appel.get("arguments")
        if isinstance(params, str):
            try:
                params = json.loads(params)
            except json.JSONDecodeError:
                params = {"__invalide__": params[:200]}
        params = params if isinstance(params, dict) else {"__invalide__": str(params)[:200]}

        def refus(motif: str) -> Decision:
            d = Decision(False, motif, nom, params)
            self.journal.ecrire("outil", utilisateur=compte.get("login", ""), outil=nom, parametres=params,
                                decision="refusé", motif=motif, question=id_question)
            return d

        o = self.outils.get(nom)
        # 1. liste blanche
        if o is None:
            return refus("outil inexistant")
        if not self.est_actif(o):
            return refus("outil inactif")
        if outils_skill is not None and nom not in outils_skill:
            return refus("outil non déclaré par la skill active")
        # 5. écriture (contrôlée avant tout le reste : jamais d'écriture en phase 2)
        if not o.lecture_seule:
            return refus("écriture interdite sans validation humaine")
        # 2. paramètres
        erreurs = valider(o.inputSchema, params)
        if erreurs:
            return refus("paramètres refusés : " + "; ".join(erreurs[:5]))
        # 3. droits de l'utilisateur
        role_min = o.meta.get("role_min", "lecteur")
        site_param = o.meta.get("parametre_site")
        if site_param:
            if not D.peut_site(compte, params.get(site_param, ""), role_min):
                return refus(f"site {params.get(site_param)} hors des droits de l'utilisateur")
        elif not D.peut(compte, D.GROUPE, role_min):
            return refus("droits insuffisants")
        # 4. limites
        if n_appels >= self.limites.get("appels_outils_par_question", 5):
            return refus("limite d'appels d'outils atteinte pour cette question")
        if not self.executable(o, outils_client):
            return refus("outil non exécutable par ce client" if self.execution == "portail"
                         else "outil sans exécuteur côté passerelle (exécution prévue dans le portail, option A)")
        d = Decision(True, "accepté", nom, params)
        return d

    def marquer(self, decision: Decision, compte: dict, resultat, statut: str, id_question: str = "") -> str:
        """Résultat d'un outil (local ou renvoyé par le portail) : taille limitée, journalisé, balisé comme DONNÉE."""
        taille_max = self.limites.get("taille_resultat_outil", 20000)
        texte = json.dumps(resultat, ensure_ascii=False, default=str)
        tronque = len(texte) > taille_max
        texte = texte[:taille_max]
        self.journal.ecrire("outil", utilisateur=compte.get("login", ""), outil=decision.outil, parametres=decision.parametres,
                            decision="accepté", motif=statut, taille_resultat=len(texte), tronque=tronque,
                            execution=self.execution, question=id_question)
        return (f'<resultat_outil outil="{decision.outil}">\n{neutraliser(texte)}'
                f'{" (résultat tronqué)" if tronque else ""}\n</resultat_outil>')

    def executer(self, decision: Decision, compte: dict, id_question: str = "") -> str:
        """Exécute un appel accepté avec les droits de l'utilisateur ; renvoie le résultat balisé comme donnée."""
        o = self.outils[decision.outil]
        delai = self.limites.get("delai_outil_s", 10)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(o.executeur, decision.parametres, compte)
            try:
                res = fut.result(timeout=delai)
                statut = "ok"
            except concurrent.futures.TimeoutError:
                res, statut = {"erreur": "délai dépassé"}, "délai dépassé"
            except Exception as e:                      # erreur de l'outil : jamais de trace interne au modèle
                res, statut = {"erreur": "outil en erreur"}, f"erreur : {type(e).__name__}"
        return self.marquer(decision, compte, res, statut, id_question)
