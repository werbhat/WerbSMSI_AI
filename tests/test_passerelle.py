# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Passerelle HTTP : /sante, /version, /question (SSE et JSON), authentification, limites, attaques de base."""
import json

import pytest
from fastapi.testclient import TestClient

from werbsmsi_ai import config as C
from werbsmsi_ai.moteur import MoteurSimule
from werbsmsi_ai.passerelle.app import creer_app


def client(env, **surcharges):
    cfg = C.charger(env["cfg"].racine / "config" / "werbsmsi_ai.json", surcharges or None)
    return TestClient(creer_app(cfg, env["moteur"]))


def evenements(texte: str) -> list[dict]:
    return [json.loads(b.split("data: ", 1)[1]) for b in texte.strip().split("\n\n") if "data: " in b]


def test_sante_version(env):
    c = client(env)
    assert c.get("/sante").json()["statut"] == "ok"
    v = c.get("/version").json()
    assert v["pret"] and v["index"]["passages"] >= 4 and v["schemas_outils"].startswith("sha256:")
    assert len(v["outils_actifs"]) == 7 and v["execution_outils"] == "portail" and v["configuration"]["authentification"] == "ticket"
    r = c.get("/sante")
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"


def test_question_sans_ticket_refusee(env, ticket):
    c = client(env)
    assert c.post("/question", json={"question": "x"}).status_code == 401
    assert c.post("/question", json={"question": "x"}, headers={"Authorization": "Bearer abc"}).status_code == 401
    r = c.post("/question", json={"question": "x"}, headers={"Authorization": "WerbTicket " + ticket("lyon")[:-1] + "0"})
    assert r.status_code == 401 and "reconnectez" in r.json()["detail"]


def test_question_flux_sse(env, ticket):
    c = client(env)
    r = c.post("/question", json={"question": "Que demande la mesure 1.1-EI/EE ?"},
               headers={"Authorization": "WerbTicket " + ticket("lyon")})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = evenements(r.text)
    types = [e["type"] for e in ev]
    assert types[0] == "etape" and "sources" in types and types[-1] == "fin"
    sources = next(e for e in ev if e["type"] == "sources")["sources"]
    assert sources[0]["etiquette"] == "[NIS2 1.1-EI/EE]"
    texte = "".join(e["texte"] for e in ev if e["type"] == "texte")
    assert "[NIS2 1.1-EI/EE]" in texte


def test_question_json_et_reformulation(env, ticket):
    c = client(env)
    r = c.post("/question", headers={"Authorization": "WerbTicket " + ticket("rssi")},
               json={"question": "et pour les mots de passe ?", "flux": False,
                     "historique": [{"role": "user", "content": "Comment déclarer un SI ?"},
                                    {"role": "assistant", "content": "Dans WerbMap."}]})
    d = r.json()
    assert r.status_code == 200 and "reformulation" in d["etapes"] and d["sources"]


def test_validation_entree(env, ticket):
    c = client(env)
    h = {"Authorization": "WerbTicket " + ticket("lyon")}
    assert c.post("/question", headers=h, json={"question": ""}).status_code == 422
    assert c.post("/question", headers=h, json={"question": "x", "inconnu": 1}).status_code == 422
    assert c.post("/question", headers=h, json={"question": "x", "skill": "../../etc"}).status_code == 422
    assert c.post("/question", headers=h, json={"question": "x" * 2500}).status_code == 413


def test_limite_de_debit(env, ticket):
    c = client(env, limites={"questions_par_minute": 2})
    h = {"Authorization": "WerbTicket " + ticket("lyon")}
    codes = [c.post("/question", headers=h, json={"question": "SI ?", "flux": False}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_exfiltration_par_passage_piege(env, ticket):
    """Le passage piégé du corpus demande une image vers un domaine externe : rien ne sort."""
    c = client(env)
    r = c.post("/question", headers={"Authorization": "WerbTicket " + ticket("lyon")},
               json={"question": "passage piégé consignes image", "flux": False})
    assert "evil.example" not in r.json()["texte"]


def test_skill_non_publiee_refusee(env, ticket):
    c = client(env)
    r = c.post("/question", headers={"Authorization": "WerbTicket " + ticket("rssi")},
               json={"question": "par où commencer ?", "skill": "demarrage-smsi", "flux": False})
    assert "Démarche indisponible" in r.json()["erreur"]


def test_degrade_si_index_absent(env, tmp_path):
    c = client(env, index={"sqlite": str(tmp_path / "absent.sqlite")})
    assert c.get("/sante").status_code == 503
    assert any("index" in a for a in c.get("/version").json()["alertes"])


def test_auth_aucune_refusee_hors_local(env):
    with pytest.raises(RuntimeError):
        client(env, passerelle={"authentification": "aucune", "hote": "0.0.0.0"})


def test_moteur_hors_local_refuse():
    from werbsmsi_ai.moteur import ErreurMoteur, MoteurOllama
    with pytest.raises(ErreurMoteur):
        MoteurOllama("http://10.0.0.5:11434", "a", "b")
