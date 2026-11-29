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
    for nom in ("install", "start", "stop", "status", "console", "deploy"):
        cmd = (RACINE / f"{nom}.cmd").read_bytes()
        assert b"\r\n" in cmd and b"\n" not in cmd.replace(b"\r\n", b"")      # CRLF strict pour cmd.exe
        assert b"\r" not in (RACINE / f"{nom}.sh").read_bytes()


def test_tampon_des_dependances_suit_requirements():
    assert INST.empreinte_dependances() == hashlib.sha256((RACINE / "requirements.txt").read_bytes()).hexdigest()


def test_page_de_deploiement_coherente_avec_le_kit():
    """console.html : options citées existantes, version du kit, aucune adresse externe."""
    import re
    page = (RACINE / "console.html").read_text(encoding="utf-8")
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


# ── console de gestion (outils/console.py) ──────────────────────────────────────────────────────────────────────────
@pytest.fixture
def console(tmp_path, monkeypatch):
    import http.client
    import threading
    import console as D
    monkeypatch.setattr(D, "JETON_FICHIER", tmp_path / "console.token")
    etat = D.Console(0, D.jeton_enregistre())
    srv = D.ThreadingHTTPServer(("127.0.0.1", 0), D.fabriquer(etat))
    etat.port, etat.serveur = srv.server_address[1], srv
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def appel(chemin, methode="GET", corps=None, host=None, cookie=None, origine=None, entete=True):
        c = http.client.HTTPConnection("127.0.0.1", etat.port, timeout=10)
        h = {"Host": host or f"127.0.0.1:{etat.port}"}
        if cookie is not None:
            h["Cookie"] = f"{D.COOKIE}={cookie}"
        if origine:
            h["Origin"] = origine
        if entete:
            h["X-Console"] = "1"
        if corps is not None:
            h["Content-Type"] = "application/json"
        c.request(methode, chemin, body=json.dumps(corps) if corps is not None else None, headers=h)
        r = c.getresponse()
        res = r.status, r.read().decode("utf-8"), dict(r.getheaders())
        c.close()
        return res
    yield etat, appel
    srv.shutdown()
    srv.server_close()


def test_console_jeton_persistant_et_prive(tmp_path, monkeypatch):
    import console as D
    monkeypatch.setattr(D, "JETON_FICHIER", tmp_path / "donnees" / "console.token")
    j1 = D.jeton_enregistre()
    assert len(j1) >= 32 and D.jeton_enregistre() == j1                       # stable d'un lancement à l'autre (adresse en favori)


def test_console_page_exige_le_jeton_puis_un_cookie(console):
    etat, appel = console
    assert appel("/")[0] == 403 and appel("/?t=faux")[0] == 403
    code, _, h = appel(f"/?t={etat.jeton}")
    assert code == 302 and h["Location"] == "/" and "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
    code, corps, _ = appel("/", cookie=etat.jeton)
    assert code == 200 and "Console WerbSMSI.AI" in corps and etat.jeton not in corps       # le jeton n'est jamais dans la page
    assert appel("/outils/install.py", cookie=etat.jeton)[0] == 404                         # aucun autre fichier servi
    assert appel("/", host="evil.example", cookie=etat.jeton)[0] == 403                      # DNS rebinding


def test_console_api_refuse_sans_cookie_en_tete_ou_origine(console):
    etat, appel = console
    assert appel("/api/state")[0] == 401                                                    # sans cookie
    assert appel("/api/state", cookie="faux")[0] == 401
    assert appel("/api/state", cookie=etat.jeton, entete=False)[0] == 403                    # sans en-tête personnalisé
    assert appel("/api/state", cookie=etat.jeton, origine="http://evil.example")[0] == 403   # autre site
    assert appel("/api/state", cookie=etat.jeton, host="evil.example")[0] == 403
    assert json.loads(appel("/api/ping")[1]) == {"console": True}                            # seul point sans session, sans information


def test_console_liste_blanche_confirmation_et_parametres(console, tmp_path):
    etat, appel = console
    for action, params in (("format_c", {}), ("install", {}), ("install", {"space": str(tmp_path / "absent")}),
                           ("install", {"space": str(tmp_path), "mode": "horsligne", "support": str(tmp_path)}), ("reindex", {}),
                           ("reindex", {"confirm": "oui"})):
        code, corps, _ = appel("/api/run", "POST", {"action": action, "params": params}, cookie=etat.jeton)
        assert code == 422, (action, corps)
    import console as D
    cmds = D.commandes("install", {"space": str(tmp_path), "mode": "connecte", "trust": True})
    assert cmds[0][-1] == "--trust-certificate" and "--non-interactive" in cmds[0] and str(tmp_path) in cmds[0]
    assert all(isinstance(a, str) for c in cmds for a in c)                                  # liste d'arguments, jamais une chaîne de shell
    assert D.SENSIBLES == ("reindex",) and not any("model" in a for a in D.ACTIONS)           # changement de modèle : hors console


def test_console_journaux_en_liste_blanche(console, tmp_path, monkeypatch):
    import console as D
    etat, appel = console
    journal = tmp_path / "passerelle.log"
    journal.write_text("\n".join(f"ligne {i}" for i in range(500)) + "\n" + "x" * 5000, encoding="utf-8")
    monkeypatch.setitem(D.JOURNAUX, "passerelle", journal)
    code, corps, _ = appel("/api/log?nom=passerelle", cookie=etat.jeton)
    d = json.loads(corps)
    assert code == 200 and len(d["lignes"]) == D.MAX_JOURNAL and all(len(l) <= D.MAX_LIGNE for l in d["lignes"])
    assert appel("/api/log?nom=../../etc/passwd", cookie=etat.jeton)[0] == 422
    assert appel("/api/log?nom=audit", cookie=etat.jeton)[0] == 422                           # seuls les journaux listés


def test_console_etat_en_direct(console, monkeypatch):
    import console as D
    etat, appel = console
    monkeypatch.setattr(D.K, "sante", lambda delai=2: ("arretee", {}))
    monkeypatch.setattr(D.MOT, "version", lambda: None)
    monkeypatch.setattr(etat, "certificat", lambda: True)
    code, corps, _ = appel("/api/state", cookie=etat.jeton)
    d = json.loads(corps)
    assert code == 200 and d["resume"]["niveau"] == "ko" and "injoignable" in d["resume"]["texte"]
    niveaux = {v["id"]: v["niveau"] for v in d["voyants"]}
    assert niveaux["moteur"] == "ko" and niveaux["passerelle"] == "ko" and niveaux["certificat"] == "ok"
    monkeypatch.setattr(D.K, "sante", lambda delai=2: ("ok", {}))
    monkeypatch.setattr(D.K, "version_passerelle", lambda d=2: {"modeles": {"qwen": "sha256:x"}, "alertes": []})
    d = json.loads(appel("/api/state", cookie=etat.jeton)[1])
    assert d["resume"]["niveau"] == "ok" and d["modeles"] == [{"nom": "qwen", "empreinte": "sha256:x"}]


def test_console_execute_une_action_et_rend_la_sortie(console, monkeypatch):
    import time
    import console as D
    etat, appel = console
    monkeypatch.setattr(D, "commandes", lambda action, p: [[sys.executable, "-c", "print('bonjour ✔')"]])
    code, corps, _ = appel("/api/run", "POST", {"action": "status"}, cookie=etat.jeton)
    assert code == 200
    job = json.loads(corps)["id"]
    for _ in range(50):
        r = json.loads(appel(f"/api/job/{job}?from=0", cookie=etat.jeton)[1])
        if r["fini"]:
            break
        time.sleep(0.1)
    assert r["fini"] and r["code"] == 0 and any("bonjour ✔" in l for l in r["lignes"])
    assert appel("/api/job/inconnu", cookie=etat.jeton)[0] == 404


def test_page_commandes_windows_avec_le_prefixe_powershell():
    page = (RACINE / "console.html").read_text(encoding="utf-8")
    deux = chr(92) * 2                                       # la page contient .\\install.cmd (échappement JavaScript)
    for nom in ("install", "start", "stop", "status"):
        assert 'win ? ".' + deux + nom + '.cmd"' in page, nom
    assert (RACINE / "outils" / "console.py").is_file() and b"\r\n" in (RACINE / "console.cmd").read_bytes()
    assert 'data-ctl="start"' in page and 'data-ctl="stop"' in page and 'data-run="reindex"' in page
