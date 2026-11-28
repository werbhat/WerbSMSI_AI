# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Kit d'installation : réglage local, extraction sûre, certificat, santé, contrôles de démarrage."""
from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE / "outils"))

import _installation as K  # noqa: E402
import install as INST  # noqa: E402
from werbsmsi_ai import config as C  # noqa: E402
from werbsmsi_ai.securite import identite as I  # noqa: E402


def test_reglage_local_fusionne_seulement_avec_la_configuration_par_defaut(tmp_path, monkeypatch):
    defaut = tmp_path / "werbsmsi_ai.json"
    defaut.write_text(json.dumps({"passerelle": {"port": 8443, "espace": ""}, "moteur": {"type": "ollama"}}), encoding="utf-8")
    local = tmp_path / "local.json"
    local.write_text(json.dumps({"passerelle": {"espace": "D:/espace"}}), encoding="utf-8")
    monkeypatch.setattr(C, "FICHIER_DEFAUT", defaut)
    monkeypatch.setattr(C, "FICHIER_LOCAL", local)
    monkeypatch.delenv("WERBSMSI_AI_CONFIG", raising=False)
    cfg = C.charger()
    assert cfg.section("passerelle") == {"port": 8443, "espace": "D:/espace"}
    autre = tmp_path / "essai.json"
    autre.write_text(defaut.read_text(encoding="utf-8"), encoding="utf-8")
    assert C.charger(autre).section("passerelle")["espace"] == ""        # fichier explicite : pas de réglage local


def test_ecrire_local_conserve_les_autres_reglages(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "LOCAL", tmp_path / "local.json")
    K.ecrire_local({"passerelle": {"hote": "0.0.0.0"}})
    K.ecrire_local({"passerelle": {"espace": "E"}})
    d = json.loads((tmp_path / "local.json").read_text(encoding="utf-8"))
    assert d["passerelle"] == {"hote": "0.0.0.0", "espace": "E"}


def test_extraction_refuse_une_sortie_du_dossier(tmp_path):
    archive = tmp_path / "piege.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("../hors.txt", "x")
    with pytest.raises(ValueError, match="suspect"):
        INST.extraire(archive, tmp_path / "cible")
    assert not (tmp_path / "hors.txt").exists()


def test_extraction_archive_normale(tmp_path):
    archive = tmp_path / "ollama-windows-amd64.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("ollama.exe", "binaire")
        z.writestr("lib/ollama/x.dll", "dll")
    INST.extraire(archive, tmp_path / "ollama-1.0.0")
    assert (tmp_path / "ollama-1.0.0" / "ollama.exe").read_text() == "binaire"


def test_empreinte_sha1_du_certificat(tmp_path):
    f = I.creer_certificats(tmp_path, I.HOTES_TLS)
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    attendu = x509.load_pem_x509_certificate(f["ac_cert"].read_bytes()).fingerprint(hashes.SHA1()).hex().upper()
    assert K.empreinte_sha1_pem(f["ac_cert"]) == attendu


def test_sante_passerelle_arretee(monkeypatch):
    monkeypatch.setattr(K, "passerelle", lambda: {"hote": "127.0.0.1", "port": 1})
    etat, _ = K.sante(delai=1)
    assert etat == "arretee"


def test_controles_signalent_l_espace_manquant(monkeypatch, capsys):
    import service as D
    monkeypatch.setattr(K, "passerelle", lambda: {"authentification": "ticket", "espace": ""})
    assert D.controles() is False
    assert "espace WerbSMSI" in capsys.readouterr().out


def test_processus_inexistant():
    assert K.processus_vivant(4_000_000) is False


def test_lanceurs_presents_et_fins_de_ligne():
    for nom in ("install", "start", "stop", "status", "deploy"):
        cmd = (RACINE / f"{nom}.cmd").read_bytes()
        assert b"\r\n" in cmd and b"\n" not in cmd.replace(b"\r\n", b"")      # CRLF strict pour cmd.exe
        assert b"\r" not in (RACINE / f"{nom}.sh").read_bytes()


def test_tampon_des_dependances_suit_requirements():
    assert INST.empreinte_dependances() == hashlib.sha256((RACINE / "requirements.txt").read_bytes()).hexdigest()


def test_page_de_deploiement_coherente_avec_le_kit():
    """deploiement.html : options citées existantes, version du kit, aucune adresse externe."""
    import re
    page = (RACINE / "deploiement.html").read_text(encoding="utf-8")
    scripts = "".join((RACINE / "outils" / f).read_text(encoding="utf-8") for f in ("install.py", "service.py", "engine.py", "preparer_kit.py"))
    texte = re.sub(r"<style>.*?</style>", "", page, flags=re.S)          # variables CSS (--fond…) écartées
    for option in set(re.findall(r"(?<![\w-])--[a-z][a-z-]+", texte)):
        assert f'"{option}"' in scripts, f"option inconnue dans deploiement.html : {option}"
    version = re.search(r'VERSION = "([^"]+)"', (RACINE / "sources" / "werbsmsi_ai" / "__init__.py").read_text(encoding="utf-8")).group(1)
    assert f'<span id="version-kit">{version}</span>' in page
    for url in re.findall(r"https?://[A-Za-z0-9.-]+(?::[0-9]+)?", page):
        assert url.startswith(("https://127.0.0.1:8443", "https://werbsmsi-ai.interne:8443")), url
    assert "default-src 'none'" in page


def test_source_absente_ignoree_et_secours_depuis_le_module_publie(tmp_path):
    from werbsmsi_ai.indexation import extraire as E
    html = tmp_path / "WerbSMSI/modules/conformite/WerbIEC62443/application/WerbIEC62443.html"
    html.parent.mkdir(parents=True)
    html.write_text('<script>window.SEED={"fr":{"1":"FR1"},"referentiel":[{"id":"SR 1.1","fr":1,"titre":"T","texte":"x"}]}</script>', encoding="utf-8")
    E.AVERTISSEMENTS.clear()
    s = E.extraire_iec62443(tmp_path, "WerbIEC62443/sources/src/referentiel.json", secours="WerbSMSI/modules/conformite/WerbIEC62443/application/WerbIEC62443.html")
    assert [x.mesure for x in s] == ["SR 1.1"]
    assert E.extraire_exigences_cartosi(tmp_path, "WerbSMSI/charte/exigences/referentiels.json") == []
    assert any("lue dans le module publié" in a for a in E.AVERTISSEMENTS) and any("ignorée" in a for a in E.AVERTISSEMENTS)


def test_espace_trouve_dans_un_sous_dossier(tmp_path, monkeypatch):
    (tmp_path / "SMSI_X").mkdir()
    (tmp_path / "SMSI_X" / K.FICHIER_COMPTES).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(K, "LOCAL", tmp_path / "local.json")
    monkeypatch.setattr(K, "passerelle", lambda: {})
    a = type("A", (), {"espace": str(tmp_path), "verifier": False, "non_interactif": True})()
    assert INST.espace(a) is True
    assert json.loads((tmp_path / "local.json").read_text(encoding="utf-8"))["passerelle"]["espace"] == str(tmp_path / "SMSI_X")


# ── lanceur local de l'assistant de déploiement (outils/deploy_ui.py) ───────────────────────────────────────────────
@pytest.fixture
def lanceur():
    import http.client
    import threading
    import deploy_ui as D
    etat = D.Lanceur(0)
    srv = D.ThreadingHTTPServer(("127.0.0.1", 0), D.fabriquer(etat))
    etat.port, etat.serveur = srv.server_address[1], srv
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def appel(chemin, methode="GET", corps=None, host=None, jeton=None, origine=None):
        c = http.client.HTTPConnection("127.0.0.1", etat.port, timeout=10)
        h = {"Host": host or f"127.0.0.1:{etat.port}"}
        if jeton is not None:
            h["X-Token"] = jeton
        if origine:
            h["Origin"] = origine
        if corps is not None:
            h["Content-Type"] = "application/json"
        c.request(methode, chemin, body=json.dumps(corps) if corps is not None else None, headers=h)
        r = c.getresponse()
        res = r.status, r.read().decode("utf-8")
        c.close()
        return res
    yield etat, appel
    srv.shutdown()
    srv.server_close()


def test_lanceur_refuse_sans_jeton_mauvais_hote_ou_mauvaise_origine(lanceur):
    etat, appel = lanceur
    assert appel("/")[0] == 403                                                           # page sans jeton
    assert appel(f"/?t={etat.jeton}", host="evil.example")[0] == 403                      # DNS rebinding
    assert appel("/api/run", "POST", {"action": "status"})[0] == 401                      # appel sans jeton
    assert appel("/api/run", "POST", {"action": "status"}, jeton="faux")[0] == 401
    assert appel("/api/run", "POST", {"action": "status"}, jeton=etat.jeton, origine="http://evil.example")[0] == 403


def test_lanceur_sert_la_page_avec_le_jeton_et_rien_d_autre(lanceur):
    etat, appel = lanceur
    code, corps = appel(f"/?t={etat.jeton}")
    assert code == 200 and f'name="deploy-token" content="{etat.jeton}"' in corps
    assert appel(f"/outils/install.py?t={etat.jeton}")[0] == 404                           # aucun autre fichier servi


def test_lanceur_liste_blanche_et_parametres_valides(lanceur, tmp_path):
    etat, appel = lanceur
    for action, params in (("format_c", {}), ("install", {}), ("install", {"space": str(tmp_path / "absent")}),
                           ("install", {"space": str(tmp_path), "mode": "horsligne", "support": str(tmp_path)})):
        code, corps = appel("/api/run", "POST", {"action": action, "params": params}, jeton=etat.jeton)
        assert code == 422, (action, corps)
    import deploy_ui as D
    cmds = D.commandes("install", {"space": str(tmp_path), "mode": "connecte", "trust": True})
    assert cmds[0][-1] == "--trust-certificate" and "--non-interactive" in cmds[0] and str(tmp_path) in cmds[0]
    assert all(isinstance(a, str) for c in cmds for a in c)                                # liste d'arguments, jamais une chaîne de shell


def test_lanceur_execute_une_action_et_rend_la_sortie(lanceur, monkeypatch):
    import time
    import deploy_ui as D
    etat, appel = lanceur
    monkeypatch.setattr(D, "commandes", lambda action, p: [[sys.executable, "-c", "print('bonjour ✔')"]])
    code, corps = appel("/api/run", "POST", {"action": "status"}, jeton=etat.jeton)
    assert code == 200
    job = json.loads(corps)["id"]
    for _ in range(50):
        code, corps = appel(f"/api/job/{job}?from=0", jeton=etat.jeton)
        r = json.loads(corps)
        if r["fini"]:
            break
        time.sleep(0.1)
    assert r["fini"] and r["code"] == 0 and any("bonjour ✔" in l for l in r["lignes"])
    assert appel("/api/job/inconnu", jeton=etat.jeton)[0] == 404


def test_page_commandes_windows_avec_le_prefixe_powershell():
    page = (RACINE / "deploiement.html").read_text(encoding="utf-8")
    deux = chr(92) * 2                                       # la page contient .\install.cmd (échappement JavaScript)
    for nom in ("install", "start", "stop", "status"):
        assert 'win ? ".' + deux + nom + '.cmd"' in page, nom
    assert (RACINE / "outils" / "deploy_ui.py").is_file() and b"\r\n" in (RACINE / "deploy.cmd").read_bytes()
