# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Lot 1 de la phase 3 (côté passerelle) : retours, suggestions, skills (modes A et B), arrêt du flux, mention IA, manques."""
import json
import os
import subprocess
import sys

from fastapi.testclient import TestClient

from werbsmsi_ai import config as C, fabrique, skills as S
from werbsmsi_ai.passerelle.app import creer_app
from werbsmsi_ai.securite.harness import charger_outils

from conftest import COMPTES, RACINE


def client(env, **surcharges):
    cfg = C.charger(env["cfg"].racine / "config" / "werbsmsi_ai.json", surcharges or None)
    return TestClient(creer_app(cfg, env["moteur"])), cfg


def publier_demarrage(env):
    S.Registre(env["module"] / "skills", env["module"] / "skills" / "registre.json", None, charger_outils()[0]).publier("demarrage-smsi")


def test_retour(env, ticket):
    c, cfg = client(env)
    h = {"Authorization": "WerbTicket " + ticket("lyon")}
    assert c.post("/retour", json={"trace": "0" * 16, "note": "-"}).status_code == 401
    assert c.post("/retour", headers=h, json={"trace": "xyz", "note": "-"}).status_code == 422
    assert c.post("/retour", headers=h, json={"trace": "0" * 16, "note": "?"}).status_code == 422
    r = c.post("/retour", headers=h, json={"trace": "a" * 16, "note": "-", "commentaire": "incomplet", "question": "Q ?"})
    assert r.json() == {"enregistre": True}
    ligne = json.loads(cfg.chemin("donnees/journaux/retours.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert ligne["note"] == "-" and ligne["qui"] != "lyon" and ligne["commentaire"] == "incomplet"


def test_suggestions_et_mode_a(env, ticket):
    (env["module"] / "config" / "suggestions.json").write_text(
        (RACINE / "config" / "suggestions.json").read_text(encoding="utf-8"), encoding="utf-8")
    publier_demarrage(env)
    c, _ = client(env)
    h = {"Authorization": "WerbTicket " + ticket("rssi")}
    r = c.get("/suggestions?module=WerbNIS2", headers=h).json()
    assert any("NIS2" in q for q in r["questions"]) and r["skills"] == []
    r = c.get("/suggestions?module=Portail&ecran=accueil", headers=h).json()
    assert [s["nom"] for s in r["skills"]] == ["demarrage-smsi"]
    assert c.get("/suggestions?module=../x", headers=h).status_code == 422
    assert c.get("/suggestions?module=Inconnu", headers=h).json()["questions"]           # questions par défaut


def test_proposition_skill_mode_b(env):
    publier_demarrage(env)
    cfg = C.charger(env["cfg"].racine / "config" / "werbsmsi_ai.json", {"skills": {"seuil_proposition": 0.05}})
    a, _ = fabrique.construire(cfg, env["moteur"])
    ev = list(a.repondre_flux("Guide les premiers pas de la démarche SMSI : rôles, périmètre, ordre des modules",
                              compte=COMPTES[0]))
    prop = [e for e in ev if e["type"] == "proposition_skill"]
    assert prop and prop[0]["skill"]["nom"] == "demarrage-smsi"
    assert not any(e["type"] == "etape" and e["etape"] == "skill" for e in ev)              # proposée, jamais chargée
    cfg2 = C.charger(env["cfg"].racine / "config" / "werbsmsi_ai.json", {"skills": {"seuil_proposition": 0.99}})
    a2, _ = fabrique.construire(cfg2, env["moteur"])
    assert not any(e["type"] == "proposition_skill" for e in a2.repondre_flux("tarte tatin", compte=COMPTES[0]))


def test_fin_mention_et_interruption(env):
    a, _ = fabrique.construire(env["cfg"], env["moteur"])
    fin = [e for e in a.repondre_flux("mesure 1.1-EI/EE") if e["type"] == "fin"][0]
    assert fin["mention"].startswith("Réponse générée par une IA locale") and fin["contrat_api"] == "1"
    gen = a.repondre_flux("mesure 1.1-EI/EE ?")
    for ev in gen:
        if ev["type"] == "texte":
            break
    gen.close()                                                   # le client coupe le flux
    dossier = env["cfg"].chemin(env["cfg"].section("journal")["traces"])
    derniere = json.loads(sorted(dossier.glob("*.jsonl"))[-1].read_text(encoding="utf-8").splitlines()[-1])
    assert derniere["etapes"][-1]["etape"] == "interrompu"


def test_tableau_des_manques(env):
    a, _ = fabrique.construire(env["cfg"], env["moteur"])
    for q in ("mesure 1.1-EI/EE", "recette de la tarte tatin", "coffre-fort KeePass"):
        a.repondre(q)
    r = subprocess.run([sys.executable, str(RACINE / "outils" / "manques.py"), "--json"], capture_output=True, text=True,
                       encoding="utf-8", env={**os.environ, "WERBSMSI_AI_CONFIG": str(env["cfg"].racine / "config" / "werbsmsi_ai.json")})
    d = json.loads(r.stdout)
    assert d["questions"] == 3 and "refus" in d and sum(c["questions"] for c in d["par_module"].values()) == 3


def test_skill_chargee_dans_l_assistant(env, ticket):
    """Mode A de bout en bout : skill publiée chargée, corps injecté, outils restreints, trace."""
    publier_demarrage(env)
    a, _ = fabrique.construire(env["cfg"], env["moteur"])
    ev = list(a.repondre_flux("Par où commencer ?", compte=COMPTES[0], skill="demarrage-smsi"))
    assert ("etape", "skill") in [(e["type"], e.get("etape")) for e in ev] and ev[-1]["type"] == "fin"
    messages = env["moteur"].appels[-1]["messages"]
    assert any("Démarche en cours (skill)" in m["content"] for m in messages if m["role"] == "system")
