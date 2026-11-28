# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Registre et chargement des skills (roadmap §13.4, §13.5, §13.8, §13.9).

Une skill est un dossier `skills/<nom>/` avec `SKILL.md` (en-tête YAML + corps)
et `tests.json`. Le registre `skills/registre.json` porte, pour chaque skill :
version, statut, propriétaire, date de revue, modules et EMPREINTE SHA-256 du
fichier SKILL.md, calculée à la publication (`outils/skills.py publier`).
L'empreinte n'est pas écrite dans SKILL.md (elle dépendrait d'elle-même).

Contrôles à chaque chargement : existe au registre, empreinte identique, statut
« publiee », rôle et niveau de l'utilisateur autorisés. La skill RESTREINT la
liste blanche d'outils ; elle ne peut pas l'élargir (§13.9 règle 4).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .securite import droits as D

STATUTS = ("brouillon", "relecture", "tests", "publiee", "retiree")
CHAMPS_OBLIGATOIRES = ("nom", "description", "version", "module", "niveau", "roles", "outils", "proprietaire", "revue")


class RefusSkill(Exception):
    pass


def lire_entete(texte: str) -> tuple[dict, str]:
    """En-tête YAML simple (clé: valeur, listes [a, b] ou « - x », texte replié « > »)."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", texte, re.S)
    if not m:
        raise ValueError("SKILL.md : en-tête --- … --- absent")
    entete, corps = {}, m.group(2).strip()
    cle, plie = None, False
    for ligne in m.group(1).splitlines():
        sans_comm = re.sub(r"\s+#.*$", "", ligne)
        if not sans_comm.strip():
            continue
        if re.match(r"^\s+-\s+", sans_comm) and cle:
            entete.setdefault(cle, [])
            if isinstance(entete[cle], list):
                entete[cle].append(sans_comm.strip()[2:].strip())
            continue
        if plie and ligne.startswith((" ", "\t")) and cle:
            entete[cle] = (entete[cle] + " " + ligne.strip()).strip()
            continue
        km = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", sans_comm)
        if not km:
            continue
        cle, val = km.group(1), km.group(2).strip()
        plie = val in (">", "|")
        if plie:
            entete[cle] = ""
        elif val.startswith("[") and val.endswith("]"):
            entete[cle] = [x.strip().strip("'\"") for x in val[1:-1].split(",") if x.strip()]
        elif val == "":
            entete[cle] = []
        else:
            entete[cle] = val.strip("'\"")
    return entete, corps


def empreinte(chemin: Path) -> str:
    return "sha256:" + hashlib.sha256(chemin.read_bytes()).hexdigest()


def etapes(corps: str) -> list[dict]:
    """Découpe « ## Étape n » pour les démarches longues pilotées par le harness (§13.6)."""
    parties = re.split(r"(?m)^##\s+[ÉE]tape\s+(\d+)\s*[–:-]?\s*(.*)$", corps)
    res = []
    for i in range(1, len(parties) - 1, 3):
        res.append({"n": int(parties[i]), "titre": parties[i + 1].strip(), "contenu": parties[i + 2].strip()})
    return res


@dataclass
class Skill:
    nom: str
    entete: dict
    corps: str
    chemin: Path
    inscription: dict

    @property
    def outils(self) -> list[str]:
        return list(self.entete.get("outils") or [])


class Registre:
    def __init__(self, dossier: str | Path, registre: str | Path, journal=None, outils_connus: dict | None = None):
        self.dossier, self.fichier = Path(dossier), Path(registre)
        self.journal = journal
        self.outils_connus = outils_connus or {}

    def lire(self) -> dict:
        if not self.fichier.is_file():
            return {"skills": []}
        return json.loads(self.fichier.read_text(encoding="utf-8"))

    def ecrire(self, reg: dict) -> None:
        tmp = self.fichier.with_suffix(".tmp")
        tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.fichier)

    def inscription(self, nom: str) -> dict | None:
        return next((s for s in self.lire().get("skills", []) if s.get("nom") == nom), None)

    def controler_fichier(self, nom: str) -> tuple[dict, str, list[str]]:
        """(en-tête, corps, erreurs de forme) — utilisé à la publication et par les tests."""
        f = self.dossier / nom / "SKILL.md"
        if not f.is_file():
            return {}, "", [f"{nom} : SKILL.md absent"]
        ent, corps = lire_entete(f.read_text(encoding="utf-8"))
        err = [f"champ manquant : {c}" for c in CHAMPS_OBLIGATOIRES if c not in ent]
        if ent.get("nom") != nom:
            err.append("le champ nom ne correspond pas au dossier")
        if len(corps) / 3.5 > 2000:
            err.append("corps > 2 000 tokens : découper en ressources")
        if not (self.dossier / nom / "tests.json").is_file():
            err.append("tests.json absent")
        for o in ent.get("outils") or []:
            meta = self.outils_connus.get(o)
            if meta is None:
                err.append(f"outil inconnu : {o}")
            elif not meta.lecture_seule:
                err.append(f"outil d'écriture interdit : {o}")
        if ent.get("niveau") not in ("groupe", "site", "les deux"):
            err.append("niveau : groupe | site | les deux")
        return ent, corps, err

    def publier(self, nom: str, statut: str = "publiee") -> dict:
        if statut not in STATUTS:
            raise ValueError(f"statut inconnu : {statut}")
        ent, _, err = self.controler_fichier(nom)
        if err and statut == "publiee":
            raise RefusSkill("; ".join(err))
        reg = self.lire()
        reg.setdefault("skills", [])
        ins = {"nom": nom, "version": ent.get("version", ""), "statut": statut, "module": ent.get("module", ""),
               "proprietaire": ent.get("proprietaire", ""), "revue": ent.get("revue", ""),
               "empreinte": empreinte(self.dossier / nom / "SKILL.md"), "inscrit_le": date.today().isoformat()}
        reg["skills"] = [s for s in reg["skills"] if s.get("nom") != nom] + [ins]
        reg["skills"].sort(key=lambda s: s["nom"])
        self.ecrire(reg)
        return ins

    def catalogue(self, compte: dict | None = None) -> list[dict]:
        """Niveau 1 du chargement progressif : nom + description des skills publiées et autorisées."""
        res = []
        for ins in self.lire().get("skills", []):
            if ins.get("statut") != "publiee":
                continue
            try:
                ent, _ = lire_entete((self.dossier / ins["nom"] / "SKILL.md").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if compte is not None and not self._role_ok(ent, compte):
                continue
            res.append({"nom": ins["nom"], "description": ent.get("description", "")})
        return res

    @staticmethod
    def _role_ok(ent: dict, compte: dict) -> bool:
        roles = set(ent.get("roles") or [])
        return not roles or bool(roles & D.roles_metier(compte))

    def proposer(self, question: str, compte: dict, moteur, seuil: float = 0.6) -> dict | None:
        """Mode B (§13.5) : skill du catalogue la plus proche de la question, au-delà d'un seuil de similarité.

        Elle est seulement PROPOSÉE : le portail demande l'accord de l'utilisateur, puis la redemande
        explicitement (mode A), avec tous les contrôles de `charger`.
        """
        cat = self.catalogue(compte)
        if not cat:
            return None
        cle = (getattr(moteur, "nom", ""), tuple((s["nom"], s["description"]) for s in cat))
        if getattr(self, "_cache_prop", (None,))[0] != cle:
            self._cache_prop = (cle, moteur.embed([s["description"] for s in cat]))
        vecs = self._cache_prop[1]
        q = moteur.embed([question])[0]
        nq = sum(x * x for x in q) ** 0.5 or 1.0
        meilleur = max(((sum(a * b for a, b in zip(q, v)) / (nq * (sum(x * x for x in v) ** 0.5 or 1.0)), s)
                        for v, s in zip(vecs, cat)), key=lambda x: x[0])
        if meilleur[0] < seuil:
            return None
        return {"nom": meilleur[1]["nom"], "description": meilleur[1]["description"], "similarite": round(meilleur[0], 3)}

    def pour_ecran(self, compte: dict, ecran: str) -> list[dict]:
        """Mode A (§13.5) : skills publiées dont un déclencheur correspond à l'écran (« Module/ecran »)."""
        res = []
        for s in self.catalogue(compte):
            ent, _ = lire_entete((self.dossier / s["nom"] / "SKILL.md").read_text(encoding="utf-8"))
            if ecran in (ent.get("declencheurs") or []):
                res.append(s)
        return res

    def charger(self, nom: str, compte: dict, site: str = "") -> Skill:
        def refus(motif: str):
            if self.journal:
                self.journal.ecrire("skill", utilisateur=compte.get("login", ""), skill=nom, decision="refusé", motif=motif)
            raise RefusSkill(motif)

        ins = self.inscription(nom)
        if not ins:                                             # 1. existe au registre
            refus("skill absente du registre")
        f = self.dossier / nom / "SKILL.md"
        if not f.is_file() or empreinte(f) != ins.get("empreinte"):   # 2. empreinte
            refus("empreinte de la skill différente de celle publiée")
        if ins.get("statut") != "publiee":                     # 3. statut
            refus(f"skill au statut « {ins.get('statut')} »")
        ent, corps = lire_entete(f.read_text(encoding="utf-8"))
        if not self._role_ok(ent, compte):                      # 4. rôle
            refus("rôle de l'utilisateur non autorisé pour cette skill")
        niveau = ent.get("niveau")
        if niveau == "site" and site and not D.peut_site(compte, site):
            refus(f"site {site} hors des droits de l'utilisateur")
        if niveau == "groupe" and not D.peut(compte, D.GROUPE):
            refus("skill de niveau groupe : droit sur le groupe requis")
        if self.journal:
            self.journal.ecrire("skill", utilisateur=compte.get("login", ""), skill=nom, version=ins.get("version"),
                                decision="accepté", motif="chargée")
        return Skill(nom, ent, corps, f, ins)
