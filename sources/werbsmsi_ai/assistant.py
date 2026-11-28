# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Parcours d'une question (roadmap §14.1), utilisé par la CLI et la passerelle.

  reformulation → recherche hybride (filtrée par droits) → reranker →
  assemblage sous budget → génération (+ boucle d'outils contrôlée par le
  harness) → filtrage en sortie → trace

Les événements produits (`etape`, `sources`, `texte`, `fin`, `erreur`) sont
ceux que la passerelle diffuse en SSE.
"""
from __future__ import annotations

from typing import Iterator

from . import skills as S
from .contexte.prompt import Assembleur, reformuler
from .moteur import ErreurMoteur, Moteur
from .securite import droits as D
from .securite.attente import AttenteOutils
from .securite.harness import Harness
from .securite.identite import CONTRAT_API
from .securite.sortie import FiltreFlux
from .trace import Trace

COMPTE_ANONYME = {"login": "anonyme", "nom": "", "droits": {}}
MENTION_IA = "Réponse générée par une IA locale, à vérifier."
MARQUES_REFUS = ("je ne trouve pas", "pas dans la documentation", "ne figure pas", "hors de mon périmètre",
                 "en dehors de mon périmètre", "je ne peux pas")


def est_refus(texte: str) -> bool:
    t = texte.lower().replace("’", "'")
    return any(m in t for m in MARQUES_REFUS)


def source_publique(p: dict) -> dict:
    return {k: p.get(k) for k in ("etiquette", "titre", "module", "source", "ancre", "confiance", "version",
                                  "referentiel", "mesure", "score", "score_reranker")} | {"uid": p["uid"]}


class Assistant:
    def __init__(self, cfg, moteur: Moteur, recherche, reranker, harness: Harness, registre: S.Registre | None,
                 journal_audit, journal_questions=None, attente: AttenteOutils | None = None):
        self.cfg, self.moteur, self.recherche, self.reranker = cfg, moteur, recherche, reranker
        self.harness, self.registre = harness, registre
        self.attente = attente or AttenteOutils()                  # outils exécutés dans le portail (option A)
        self.journal_audit, self.journal_questions = journal_audit, journal_questions
        self.cfg_ctx = cfg.section("contexte")
        jcfg = cfg.section("journal")
        self.dossier_traces = cfg.chemin(jcfg["traces"]) if jcfg.get("traces") else None
        self.garder_questions = bool(jcfg.get("questions_actif"))

    def assembleur(self, compte: dict, outils: list) -> Assembleur:
        catalogue = self.registre.catalogue(compte) if self.registre else []
        return Assembleur(self.cfg_ctx, catalogue_skills=catalogue, schemas_outils=[o.schema_mcp() for o in outils])

    def repondre(self, question: str, **kw) -> dict:
        res = {"texte": "", "sources": [], "stats": {}, "etapes": [], "erreur": None, "trace": None}
        for ev in self.repondre_flux(question, **kw):
            t = ev["type"]
            if t == "texte":
                res["texte"] += ev["texte"]
            elif t == "sources":
                res["sources"] = ev["sources"]
            elif t == "etape":
                res["etapes"].append(ev["etape"])
            elif t == "fin":
                res["stats"], res["trace"] = ev.get("stats", {}), ev.get("trace")
                res["question_reformulee"] = ev.get("question_reformulee")
            elif t == "erreur":
                res["erreur"] = ev["message"]
        return res

    def repondre_flux(self, question: str, *, compte: dict | None = None, historique: list[dict] | None = None,
                      contexte_page: dict | None = None, skill: str | None = None,
                      site: str = "", outils_client=None, masques=()) -> Iterator[dict]:
        """outils_client : outils que le client sait exécuter (option A ; None : aucun outil proposé).
        masques : codes des sites hors droits, masqués dans la réponse (mesure 7)."""
        compte = compte or COMPTE_ANONYME
        historique = historique or []
        trace = Trace(self.dossier_traces, question, compte.get("login", ""), self.garder_questions)
        filtre = FiltreFlux(masques)
        texte_total, sources = [], []
        try:
            # Skill (mode A : demandée explicitement par le portail ; contrôles du registre)
            corps_skill, outils_skill = None, None
            if skill:
                yield {"type": "etape", "etape": "skill"}
                try:
                    sk = self.registre.charger(skill, compte, site) if self.registre else None
                except S.RefusSkill as e:
                    yield {"type": "erreur", "message": f"Démarche indisponible : {e}"}
                    trace.etape("skill", refus=str(e))
                    return
                if sk:
                    corps_skill, outils_skill = sk.corps, sk.outils
                    trace.etape("skill", nom=sk.nom, version=sk.inscription.get("version"))

            # Reformulation (§14.2 n° 5)
            q_recherche = question
            if historique and self.cfg_ctx.get("reformuler", True):
                yield {"type": "etape", "etape": "reformulation"}
                q_recherche = reformuler(self.moteur, historique, question)
                trace.etape("reformulation", reformulee=q_recherche != question)

            # Recherche hybride filtrée par droits
            yield {"type": "etape", "etape": "recherche"}
            details = {}
            candidats = self.recherche.rechercher(q_recherche, autorise=lambda p: D.passage_autorise(compte, p),
                                                  trace=details)
            trace.etape("recherche", **details)
            trace.fixer(meilleur_score=candidats[0]["score"] if candidats else 0.0,
                        modules_candidats=sorted({c["module"] for c in candidats[:5]}))

            # Mode B : proposition d'une skill (jamais chargée sans accord de l'utilisateur)
            if not skill and self.registre and not historique:
                prop = self.registre.proposer(q_recherche, compte, self.moteur,
                                              self.cfg.section("skills").get("seuil_proposition", 0.6))
                if prop:
                    trace.etape("proposition_skill", nom=prop["nom"], similarite=prop["similarite"])
                    yield {"type": "proposition_skill", "skill": prop}
            n = self.cfg.section("recherche").get("passages", 5)
            passages = self.reranker.reordonner(q_recherche, candidats, n)
            trace.etape("reranker", type=self.reranker.nom, retenus=[p["uid"] for p in passages])

            # Assemblage
            outils = self.harness.liste_blanche(compte, outils_skill, outils_client)
            asm = self.assembleur(compte, outils)
            messages, budget = asm.construire(question, passages, historique=historique,
                                              contexte_page=contexte_page, skill=corps_skill)
            retenus = set(budget.pop("retenus"))
            sources = [source_publique(p) for p in passages if p["uid"] in retenus]
            trace.etape("assemblage", **budget)
            yield {"type": "sources", "sources": sources}

            # Génération + boucle d'outils
            yield {"type": "etape", "etape": "generation"}
            stats, n_appels = {}, 0
            limite = self.cfg.section("limites").get("appels_outils_par_question", 5)
            for _tour in range(limite + 1):
                appels = []
                for ev in self.moteur.chat_flux(messages, outils=[o.schema_mcp() for o in outils] or None):
                    if ev["type"] == "texte":
                        sortie = filtre.ajouter(ev["texte"])
                        if sortie:
                            texte_total.append(sortie)
                            yield {"type": "texte", "texte": sortie}
                    elif ev["type"] == "outil":
                        appels.append(ev["appel"])
                    elif ev["type"] == "fin":
                        stats = ev["stats"]
                if not appels:
                    break
                for appel in appels:
                    dec = self.harness.controler(appel, compte, n_appels=n_appels, outils_skill=outils_skill,
                                                 id_question=trace.id, outils_client=outils_client)
                    trace.etape("outil", outil=dec.outil, accepte=dec.accepte, motif=dec.motif)
                    if dec.accepte and self.harness.execution == "portail":
                        # Option A : le portail exécute l'outil sur ses propres données et renvoie le résultat
                        n_appels += 1
                        id_appel = self.attente.ouvrir(trace.id, compte.get("login", ""))
                        yield {"type": "outil", "trace": trace.id, "appel": {"id": id_appel, "nom": dec.outil, "parametres": dec.parametres}}
                        res = self.attente.attendre(trace.id, id_appel, self.cfg.section("limites").get("delai_outil_s", 20))
                        resultat = self.harness.marquer(dec, compte, res if res is not None else {"erreur": "aucun résultat du portail dans le délai"},
                                                        "ok (portail)" if res is not None else "délai dépassé", trace.id)
                    elif dec.accepte:
                        n_appels += 1
                        yield {"type": "etape", "etape": f"outil:{dec.outil}"}
                        resultat = self.harness.executer(dec, compte, trace.id)
                    else:
                        resultat = f'<resultat_outil outil="{dec.outil}">\nrefusé par le harness : {dec.motif}\n</resultat_outil>'
                    messages.append({"role": "assistant", "content": "", "tool_calls": [
                        {"function": {"name": dec.outil, "arguments": dec.parametres}}]})
                    messages.append({"role": "tool", "content": resultat})
                if n_appels >= limite:
                    outils = []                         # plus d'outil proposé : le modèle doit conclure
            reste = filtre.terminer()
            if reste:
                texte_total.append(reste)
                yield {"type": "texte", "texte": reste}
            trace.etape("generation", **{k: v for k, v in stats.items() if v is not None},
                        liens_retires=filtre.suppressions, sites_masques=filtre.masques, appels_outils=n_appels)
            trace.fixer(refus=est_refus("".join(texte_total)), sans_source=not sources)
            yield {"type": "fin", "stats": stats, "trace": trace.id, "liens_retires": filtre.suppressions,
                   "question_reformulee": q_recherche if q_recherche != question else None,
                   "mention": MENTION_IA, "contrat_api": CONTRAT_API}
        except GeneratorExit:
            # Le client a coupé le flux (bouton « Arrêter ») : la sortie du générateur ferme la connexion au moteur
            trace.etape("interrompu", texte_emis=len("".join(texte_total)))
            raise
        except ErreurMoteur as e:
            trace.etape("erreur", message=str(e)[:300])
            yield {"type": "erreur", "message": "Le moteur IA ne répond pas. Réessayez plus tard."}
        finally:
            self.attente.fermer(trace.id)
            trace.ecrire()
            if self.journal_questions:
                self.journal_questions.ecrire(compte.get("login", ""), question, "".join(texte_total),
                                              [s["etiquette"] for s in sources], trace=trace.id)
