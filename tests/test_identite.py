# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Identité de la passerelle, certificats TLS internes, CORS pour le portail en file:// (IA optionnelle, verrou 3)."""
import secrets

import pytest
from cryptography import x509
from fastapi.testclient import TestClient

from werbsmsi_ai import config as C
from werbsmsi_ai.passerelle.app import creer_app
from werbsmsi_ai.securite import identite as I


def test_signature_format_webcrypto(tmp_path):
    idt = I.Identite.creer(tmp_path / "id.pem")
    defi = I.b64u(secrets.token_bytes(32))
    r = idt.signer_defi(defi)
    assert len(I.deb64u(r["signature"])) == 64 and r["algorithme"] == "ES256"   # P1363 : r ‖ s
    assert I.verifier_signature(r["cle_publique"], defi, r["signature"])
    assert not I.verifier_signature(r["cle_publique"], defi + "x", r["signature"])
    autre = I.Identite.creer(tmp_path / "autre.pem")
    assert not I.verifier_signature(autre.jwk, defi, r["signature"])           # fausse passerelle
    assert I.Identite.charger(tmp_path / "id.pem").empreinte == idt.empreinte
    with pytest.raises(FileExistsError):
        I.Identite.creer(tmp_path / "id.pem")
    with pytest.raises(ValueError):
        idt.signer_defi("court")


def test_empreinte_rfc7638():
    # Forme canonique RFC 7638 pour une clé EC : membres crv, kty, x, y dans cet ordre, sans espace ; autres champs ignorés
    import base64, hashlib
    x, y = "f83OJ3D2xF1Bg8vub9tLe1gHMzV76e8Tus9uPHvRVEU", "x_FEzRu9m36HLN_tue659LNpXW6pCyStikYjKIWI5a0"
    canon = '{"crv":"P-256","kty":"EC","x":"' + x + '","y":"' + y + '"}'
    attendu = "sha256:" + base64.urlsafe_b64encode(hashlib.sha256(canon.encode()).digest()).decode().rstrip("=")
    assert I.empreinte_jwk({"kty": "EC", "y": y, "x": x, "crv": "P-256", "kid": "ignoré", "use": "sig"}) == attendu


def test_certificats(tmp_path):
    f = I.creer_certificats(tmp_path, ["127.0.0.1", "localhost", "werbsmsi-ai.interne"])
    cert = x509.load_pem_x509_certificate(f["cert"].read_bytes())
    ac = x509.load_pem_x509_certificate(f["ac_cert"].read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert "werbsmsi-ai.interne" in san.get_values_for_type(x509.DNSName)
    assert [str(i) for i in san.get_values_for_type(x509.IPAddress)] == ["127.0.0.1"]
    assert cert.issuer == ac.subject
    cert.verify_directly_issued_by(ac)
    assert ac.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    with pytest.raises(FileExistsError):
        I.creer_certificats(tmp_path)


def client(env, identite_chemin):
    cfg = C.charger(env["cfg"].racine / "config" / "werbsmsi_ai.json",
                    {"passerelle": {"identite": str(identite_chemin), "origines_autorisees": ["null"]}})
    return TestClient(creer_app(cfg, env["moteur"]))


def test_passerelle_identite_et_cors(env, tmp_path, ticket):
    idt = I.Identite.creer(tmp_path / "id.pem")
    c = client(env, tmp_path / "id.pem")
    v = c.get("/version").json()
    assert v["identite"]["empreinte"] == idt.empreinte and v["contrat_api"] == "1"
    defi = I.b64u(secrets.token_bytes(32))
    r = c.post("/identite", json={"defi": defi}, headers={"Origin": "null"})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == "null"
    assert I.verifier_signature(v["identite"]["cle_publique"], defi, r.json()["signature"])
    assert c.post("/identite", json={"defi": "x"}).status_code == 422
    assert c.post("/identite", json={"defi": defi, "autre": 1}).status_code == 422
    # Pré-vol CORS d'une question depuis le portail (file://) : autorisé, mais la question exige un ticket
    pv = c.options("/question", headers={"Origin": "null", "Access-Control-Request-Method": "POST",
                                         "Access-Control-Request-Headers": "authorization,content-type"})
    assert pv.status_code == 200 and pv.headers["access-control-allow-origin"] == "null"
    assert c.post("/question", json={"question": "x"}, headers={"Origin": "null"}).status_code == 401
    ok = c.post("/question", json={"question": "mesure 1.1-EI/EE", "flux": False},
                headers={"Origin": "null", "Authorization": "WerbTicket " + ticket("lyon")})
    assert ok.status_code == 200
    # Une autre origine web n'est pas autorisée
    autre = c.get("/sante", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in autre.headers


def test_passerelle_sans_identite(env, tmp_path):
    c = client(env, tmp_path / "absent.pem")
    v = c.get("/version").json()
    assert v["identite"] is None and any("identité" in a for a in v["avertissements"])
    assert c.post("/identite", json={"defi": I.b64u(secrets.token_bytes(32))}).status_code == 503
    assert c.get("/sante").json()["statut"] == "ok"        # l'identité ne sert qu'au portail : pas de dégradation
