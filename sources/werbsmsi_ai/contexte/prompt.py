# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Assemblage du prompt (roadmap §10.1, §14.2 n° 1, §14.3 n° 9).

Ordre figé, du plus stable au plus variable, pour profiter du cache du préfixe
(KV cache) du moteur :

  [system] consigne versionnée + catalogue des skills + schémas d'outils   ← préfixe stable
  [system] corps de la skill active (facultatif)
  [user/assistant] historique court
  [user]   contexte de la page + passages (balisés comme données) + question

Les passages et le contexte sont encadrés de balises et neutralisés (aucune
balise ne peut être fermée depuis le contenu) : ce sont des données, jamais des
instructions (§12.4 mesure 6).
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

DOSSIER_CONSIGNES = Path(__file__).resolve().parents[1] / "consignes"


def estimer_tokens(texte: str) -> int:
    """Estimation prudente pour le français (≈ 3,5 caractères par token)."""
    return math.ceil(len(texte) / 3.5)


def neutraliser(texte: str) -> str:
    """Empêche un contenu de fermer ou d'ouvrir une balise du prompt."""
    return str(texte).replace("<", "‹").replace(">", "›")


def attribut(texte: str) -> str:
    """Valeur d'attribut de balise : neutralisée et sans guillemet."""
    return neutraliser(texte).replace('"', "'").replace("\n", " ")


def lire_consigne(nom: str = "systeme.md") -> str:
    return (DOSSIER_CONSIGNES / nom).read_text(encoding="utf-8").strip()


class Assembleur:
    def __init__(self, cfg_contexte: dict, consigne: str | None = None, catalogue_skills: list[dict] | None = None,
                 schemas_outils: list[dict] | None = None):
        self.cfg = cfg_contexte
        self.consigne = consigne if consigne is not None else lire_consigne()
        self.catalogue = sorted(catalogue_skills or [], key=lambda s: s["nom"])
        self.outils = sorted(schemas_outils or [], key=lambda o: o["name"])
        self._prefixe = self._construire_prefixe()
        self.version_prefixe = hashlib.sha256(self._prefixe.encode("utf-8")).hexdigest()[:12]

    def _construire_prefixe(self) -> str:
        p = [self.consigne]
        if self.catalogue:
            p.append("Démarches guidées disponibles (skills) :\n" +
                     "\n".join(f"- {s['nom']} : {s['description']}" for s in self.catalogue))
        if self.outils:
            p.append("Outils disponibles (lecture seule) :\n" +
                     "\n".join(f"- {o['name']} : {o['description']}" for o in self.outils))
        return "\n\n".join(p)

    @property
    def prefixe(self) -> str:
        return self._prefixe

    def construire(self, question: str, passages: list[dict], *, historique: list[dict] | None = None,
                   contexte_page: dict | None = None, skill: str | None = None) -> tuple[list[dict], dict]:
        c = self.cfg
        total = c.get("budget_total", 8000) - c.get("reserve_reponse", 1000)
        rapport = {"prefixe": estimer_tokens(self._prefixe), "version_prefixe": self.version_prefixe}
        messages = [{"role": "system", "content": self._prefixe}]
        if skill:
            corps = skill if estimer_tokens(skill) <= c.get("budget_skill", 2000) else skill[: int(c.get("budget_skill", 2000) * 3.5)]
            messages.append({"role": "system", "content": f"Démarche en cours (skill) :\n\n{corps}"})
            rapport["skill"] = estimer_tokens(corps)

        # Historique court : les derniers échanges qui tiennent dans le budget (les plus récents d'abord)
        hist, budget_h = [], c.get("budget_historique", 1000)
        for m in reversed((historique or [])[-2 * c.get("historique_echanges", 3):]):
            if m.get("role") not in ("user", "assistant"):
                continue
            t = estimer_tokens(m["content"])
            if t > budget_h:
                break
            budget_h -= t
            hist.insert(0, {"role": m["role"], "content": str(m["content"])})
        messages += hist
        rapport["historique"] = sum(estimer_tokens(m["content"]) for m in hist)

        q = f"<question>\n{neutraliser(question)}\n</question>"
        ctx = ""
        if contexte_page:
            ctx = f"<contexte_page>\n{neutraliser(json.dumps(contexte_page, ensure_ascii=False))}\n</contexte_page>\n\n"
        reste = total - sum(estimer_tokens(m["content"]) for m in messages) - estimer_tokens(q + ctx)
        budget_p = max(0, min(c.get("budget_passages", 3000), reste))

        blocs, retenus = [], []
        for p in passages:
            version = f' version="{attribut(p["version"])}"' if p.get("version") else ""
            b = (f'<donnee source="{attribut(p["etiquette"]).strip("[]")}" confiance="{attribut(p.get("confiance", ""))}"'
                 f'{version}>\n'
                 f'{neutraliser(p["entete"])}\n\n{neutraliser(p["texte"])}\n</donnee>')
            t = estimer_tokens(b)
            if t > budget_p:
                if not blocs and budget_p > 200:        # au moins un passage, tronqué
                    b = b[: int(budget_p * 3.5) - 20] + "…\n</donnee>"
                    blocs.append(b)
                    retenus.append(p)
                break
            budget_p -= t
            blocs.append(b)
            retenus.append(p)
        donnees = "<donnees>\n" + ("\n".join(blocs) if blocs else "(aucun passage trouvé)") + "\n</donnees>\n\n"
        rappel = ""
        if c.get("rappel_citation", True) and retenus:
            # Rappel placé après la question : les petits modèles suivent mieux une consigne récente (citations)
            exemple = attribut(retenus[0]["etiquette"]).strip("[]")
            rappel = (f"\n\nRéponds uniquement avec les données ci-dessus et termine chaque phrase importante par sa source "
                      f"entre crochets, recopiée depuis l'attribut source, par exemple [{exemple}].")
        messages.append({"role": "user", "content": ctx + donnees + q + rappel})
        rapport.update({"passages": sum(estimer_tokens(b) for b in blocs), "passages_retenus": len(retenus),
                        "total_estime": sum(estimer_tokens(m["content"]) for m in messages)})
        return messages, rapport | {"retenus": [p["uid"] for p in retenus]}


SCHEMA_REFORMULATION = {"type": "object", "properties": {"question": {"type": "string", "maxLength": 600}},
                        "required": ["question"], "additionalProperties": False}


def reformuler(moteur, historique: list[dict], question: str) -> str:
    """Réécrit la question pour qu'elle se comprenne seule (§14.2 n° 5), sortie contrainte par schéma."""
    if not historique:
        return question
    echanges = "\n".join(f"{'Utilisateur' if m['role'] == 'user' else 'Assistant'} : {neutraliser(m['content'])[:500]}"
                         for m in historique[-4:] if m.get("role") in ("user", "assistant"))
    messages = [
        {"role": "system", "content": "Tu réécris la dernière question d'une conversation pour qu'elle soit compréhensible "
                                      "seule, sans y répondre. Garde les identifiants (mesures, modules, sites). "
                                      "Réponds en JSON : {\"question\": \"…\"}."},
        {"role": "user", "content": f"<historique>\n{echanges}\n</historique>\n<question>\n{neutraliser(question)}\n</question>"}]
    r = moteur.chat(messages, format=SCHEMA_REFORMULATION, options={"temperature": 0})
    try:
        q = json.loads(r["texte"]).get("question", "").strip()
    except (json.JSONDecodeError, AttributeError):
        return question
    return q[:600] if q else question
