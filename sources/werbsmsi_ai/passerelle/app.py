# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Passerelle WerbSMSI.AI = harness HTTP (roadmap §2, §17 phase 2).

Points d'entrée :
  GET  /sante     état du service (moteur, index, journal) — sans authentification, sans détail sensible
  GET  /version   configuration figée : modèles et empreintes, version du corpus, du prompt, des outils,
                  identité de la passerelle (clé publique, empreinte, version du contrat d'API)
  POST /identite  signe un défi du portail : preuve d'identité (verrou 3 de l'activation, IA optionnelle)
  POST /question  question → réponse en flux SSE (ou JSON si "flux": false)

Authentification : ticket du socle (en-tête `Authorization: WerbTicket <ticket>`),
vérifié avec le fichier de comptes de l'espace (droits relus à chaque question).
Le mode « aucune » (développement) n'est accepté qu'en écoute locale et ne donne
accès qu'aux passages publics (niveau « tous »).

Le moteur LLM reste sur 127.0.0.1 ; seule la passerelle est exposée (§11).
"""
from __future__ import annotations

import json
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from .. import PRODUIT, VERSION, config as cfgmod, fabrique
from ..assistant import COMPTE_ANONYME
from ..securite import droits as D
from ..securite.identite import CONTRAT_API, Identite
from ..securite.journal import JournalRetours
from ..securite.limites import LimiteurDebit
from ..securite.ticket import Comptes, ErreurTicket

HOTES_LOCAUX = ("127.0.0.1", "localhost", "::1")


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=8000)


class Demande(BaseModel):
    model_config = {"extra": "forbid"}
    question: str = Field(min_length=1, max_length=4000)
    historique: list[Message] = Field(default_factory=list, max_length=20)
    contexte_page: dict | None = None
    skill: str | None = Field(default=None, max_length=80, pattern=r"^[a-z0-9-]+$")
    site: str = Field(default="", max_length=40, pattern=r"^[A-Z0-9_-]*$")
    flux: bool = True
    # Outils que le client sait exécuter sur ses propres données (option A, phase 4) ; absent : aucun outil proposé
    outils_client: list[Annotated[str, Field(pattern=r"^[a-z0-9_]{3,40}$")]] | None = Field(default=None, max_length=20)


class ResultatOutil(BaseModel):
    model_config = {"extra": "forbid"}
    trace: str = Field(pattern=r"^[0-9a-f]{16}$")
    appel: str = Field(pattern=r"^[0-9a-f]{12}$")
    resultat: dict | list | str | int | float | bool | None = None


class Retour(BaseModel):
    model_config = {"extra": "forbid"}
    trace: str = Field(pattern=r"^[0-9a-f]{16}$")
    note: Literal["+", "-"]
    commentaire: str = Field(default="", max_length=1000)
    question: str = Field(default="", max_length=2000)      # transmise par l'utilisateur qui donne son avis


class Defi(BaseModel):
    model_config = {"extra": "forbid"}
    defi: str = Field(min_length=22, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


def sse(ev: dict) -> str:
    return f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"


def creer_app(cfg=None, moteur=None) -> FastAPI:
    cfg = cfg or cfgmod.charger()
    pcfg, lcfg = cfg.section("passerelle"), cfg.section("limites")
    mode_auth = pcfg.get("authentification", "ticket")
    if mode_auth == "aucune" and pcfg.get("hote", "127.0.0.1") not in HOTES_LOCAUX:
        raise RuntimeError("Authentification « aucune » refusée hors écoute locale.")
    comptes = Comptes(cfg.chemin(pcfg["espace"])) if mode_auth == "ticket" and pcfg.get("espace") else None

    assistant, etat = fabrique.construire(cfg, moteur)
    if mode_auth == "ticket" and comptes is None:
        etat.alerter("authentification par ticket sans espace configuré (passerelle.espace)")
    limiteur = LimiteurDebit(lcfg.get("questions_par_minute", 6))
    limiteur_identite = LimiteurDebit(30)
    identite = None
    if pcfg.get("identite"):
        f = cfg.chemin(pcfg["identite"])
        if f.is_file():
            identite = Identite.charger(f)
            etat.infos["identite"] = identite.publique()
        else:
            etat.infos["identite"] = None
            etat.infos.setdefault("avertissements", []).append(
                "identité de la passerelle absente : le portail ne pourra pas l'activer (outils/identite.py initialiser)")
    etat.infos["contrat_api"] = CONTRAT_API
    retours = JournalRetours(cfg.chemin(cfg.section("journal").get("retours", "donnees/journaux/retours.jsonl")))
    f_sugg = cfg.chemin("config/suggestions.json")
    SUGGESTIONS = json.loads(f_sugg.read_text(encoding="utf-8")).get("modules", {}) if f_sugg.is_file() else {}
    audit = assistant.journal_audit if assistant else None

    app = FastAPI(title=PRODUIT, version=VERSION, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.etat, app.state.assistant = etat, assistant
    if pcfg.get("origines_autorisees"):
        # « null » : portail ouvert en file://. Aucun risque propre : toute question exige un ticket valide.
        app.add_middleware(CORSMiddleware, allow_origins=pcfg["origines_autorisees"], allow_methods=["GET", "POST"],
                           allow_headers=["Authorization", "Content-Type"], allow_credentials=False, max_age=600)

    @app.middleware("http")
    async def entetes_securite(request: Request, call_next):
        r = await call_next(request)
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["Content-Security-Policy"] = "default-src 'none'"
        return r

    def identifier(autorisation: str | None, ip: str) -> dict:
        if mode_auth == "aucune":
            return dict(COMPTE_ANONYME)
        schema, _, ticket = (autorisation or "").partition(" ")
        if schema != "WerbTicket" or not ticket or comptes is None:
            raise HTTPException(401, "Connexion au portail WerbSMSI requise.")
        try:
            return comptes.verifier(ticket.strip())
        except ErreurTicket as e:
            if audit:
                audit.ecrire("authentification", decision="refusé", motif=str(e), ip=ip)
            raise HTTPException(401, "Session invalide ou expirée : reconnectez-vous au portail.")

    @app.get("/sante")
    def sante():
        moteur_ok = assistant is not None and assistant.moteur.version() not in ("injoignable",)
        statut = "ok" if etat.pret and moteur_ok else "degrade"
        return JSONResponse({"statut": statut, "moteur": "ok" if moteur_ok else "injoignable",
                             "index": "ok" if assistant else "absent", "alertes": len(etat.alertes)},
                            status_code=200 if statut == "ok" else 503)

    @app.get("/version")
    def version():
        return {**etat.infos, "pret": etat.pret, "alertes": etat.alertes,
                "configuration": {"moteur": {k: cfg.section("moteur").get(k) for k in ("type", "modele_chat", "modele_embedding")},
                                  "authentification": mode_auth, "limites": lcfg}}

    @app.post("/identite")
    def prouver_identite(demande: Defi, request: Request):
        """Verrou 3 : le portail vérifie la signature avec la clé publique déclarée dans werbsmsi.ia.json."""
        if identite is None:
            raise HTTPException(503, "Identité de la passerelle non configurée.")
        ok, attente = limiteur_identite.autoriser(request.client.host if request.client else "")
        if not ok:
            raise HTTPException(429, f"Trop de demandes : réessayez dans {attente:.0f} s.")
        return identite.signer_defi(demande.defi)

    @app.post("/question")
    def question(demande: Demande, request: Request, authorization: str | None = Header(default=None)):
        ip = request.client.host if request.client else ""
        compte = identifier(authorization, ip)
        if not etat.pret or assistant is None:
            raise HTTPException(503, "Assistant indisponible (configuration à vérifier par l'administrateur).")
        if len(demande.question) > lcfg.get("longueur_question", 2000):
            raise HTTPException(413, f"Question trop longue (maximum {lcfg.get('longueur_question', 2000)} caractères).")
        ok, attente = limiteur.autoriser(compte["login"])
        if not ok:
            raise HTTPException(429, f"Trop de questions : réessayez dans {attente:.0f} s.")
        historique = [m.model_dump() for m in demande.historique][-lcfg.get("taille_historique", 10):]
        # Mesure 7 : codes des sites hors droits masqués dans la réponse (rien à masquer pour un compte du groupe)
        masques = [] if D.peut(compte, D.GROUPE) or comptes is None else [s for s in comptes.sites() if not D.peut_site(compte, s)]
        kw = dict(compte=compte, historique=historique, contexte_page=demande.contexte_page, skill=demande.skill,
                  site=demande.site, masques=masques)
        if not demande.flux:
            return assistant.repondre(demande.question, **kw)       # sans flux : pas d'outil (le client ne pourrait pas répondre)
        kw["outils_client"] = demande.outils_client

        async def flux():
            """Flux SSE ; si le client coupe (bouton « Arrêter »), le générateur est fermé et le moteur s'arrête."""
            gen = assistant.repondre_flux(demande.question, **kw)
            try:
                while True:
                    if await request.is_disconnected():
                        break
                    ev = await run_in_threadpool(next, gen, None)
                    if ev is None:
                        break
                    yield sse(ev)
            finally:
                await run_in_threadpool(gen.close)
        return StreamingResponse(flux(), media_type="text/event-stream",
                                 headers={"X-Accel-Buffering": "no"})

    @app.post("/resultat_outil")
    async def resultat_outil(request: Request, authorization: str | None = Header(default=None)):
        """Option A : le portail dépose le résultat d'un outil qu'il a exécuté sur ses données, pour SA question en cours.
        Refusé pour un autre compte, un appel inconnu, expiré ou déjà servi, ou un résultat trop volumineux."""
        compte = identifier(authorization, request.client.host if request.client else "")
        brut = await request.body()
        if len(brut) > 2 * lcfg.get("taille_resultat_outil", 20000) + 1000:
            raise HTTPException(413, "Résultat d'outil trop volumineux.")
        try:
            r = ResultatOutil.model_validate_json(brut)
        except ValueError:
            raise HTTPException(422, "Résultat d'outil invalide.")
        if assistant is None or not assistant.attente.deposer(r.trace, r.appel, compte["login"], r.resultat):
            if audit:
                audit.ecrire("outil", utilisateur=compte["login"], decision="refusé", motif="dépôt de résultat inattendu", question=r.trace)
            raise HTTPException(404, "Aucun appel d'outil en attente pour cette question.")
        return {"recu": True}

    @app.post("/retour")
    def retour(demande: Retour, request: Request, authorization: str | None = Header(default=None)):
        """👍 / 👎 sur une réponse (§10.2) : alimente le tableau des manques et le jeu d'évaluation."""
        compte = identifier(authorization, request.client.host if request.client else "")
        ok, attente = limiteur.autoriser("retour:" + compte["login"])
        if not ok:
            raise HTTPException(429, f"Trop de retours : réessayez dans {attente:.0f} s.")
        retours.ecrire(compte["login"], demande.model_dump())
        return {"enregistre": True}

    @app.get("/suggestions")
    def suggestions(request: Request, module: str = Query(default="", max_length=40, pattern=r"^[\w.-]*$"),
                    ecran: str = Query(default="", max_length=60, pattern=r"^[\w./-]*$"),
                    authorization: str | None = Header(default=None)):
        """Questions suggérées selon l'écran (§14.5) et démarches proposées par bouton (mode A)."""
        compte = identifier(authorization, request.client.host if request.client else "")
        qs = SUGGESTIONS.get(module) or SUGGESTIONS.get("_defaut", [])
        skills = assistant.registre.pour_ecran(compte, f"{module}/{ecran}") if assistant and assistant.registre and ecran else []
        return {"questions": qs[:6], "skills": skills}

    return app
