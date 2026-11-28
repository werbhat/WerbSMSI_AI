# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Circuit d'import des sources externes côté système IA (roadmap §15.3 étapes 6 à 11).

  importer  : clé (lecture seule) → vérification signature, empreintes, rapport de
              station blanche → copie en sas/quarantaine/<lot>/ ; tout écart rejette le LOT
  controler : type réel, extraction en processus isolé, contrôles automatiques
              → sas/a_valider/<lot>/ avec fiche de source pré-remplie par fichier
  valider   : validation humaine d'un fichier (fiche complétée) → corpus/externe/<id>/,
              fiche « publiee » au registre ; l'ancienne version passe « obsolete »
  rejeter   : rejet motivé d'un fichier
  retirer   : source publiée retirée (désindexée), fiche et journal conservés

Chaque étape est journalisée (journal d'audit chaîné). Après validation ou
retrait, réindexer (outils/indexer.py).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from . import controles as K
from .externe import ecrire_registre, lire_registre
from .manifeste import sha256_fichier, verifier_signature

EXTRACTEUR = Path(__file__).with_name("extracteur.py")
RE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,80}$")
CONFIANCES = ("officielle", "interne", "tiers")


class ErreurSas(Exception):
    pass


def _dirs(cfg) -> dict[str, Path]:
    base = cfg.chemin(cfg.section("sas").get("dossier", "sas"))
    d = {k: base / k for k in ("quarantaine", "a_valider", "rejets", "sortant")}
    for p in d.values():
        p.mkdir(parents=True, exist_ok=True)
    return d


def politique(cfg) -> dict:
    return json.loads(cfg.chemin(cfg.section("sas").get("politique", "config/politique_import.json")).read_text(encoding="utf-8"))


def _etat(dossier: Path) -> dict:
    return json.loads((dossier / "etat.json").read_text(encoding="utf-8"))


def _ecrire_etat(dossier: Path, etat: dict) -> None:
    (dossier / "etat.json").write_text(json.dumps(etat, ensure_ascii=False, indent=2), encoding="utf-8")


def _rejeter_lot(d: dict, lot: str, source: Path | None, motif: str, journal, operateur: str = "") -> None:
    cible = d["rejets"] / lot
    cible.mkdir(parents=True, exist_ok=True)
    (cible / "motif.json").write_text(json.dumps({"lot": lot, "motif": motif, "le": date.today().isoformat()},
                                                 ensure_ascii=False, indent=2), encoding="utf-8")
    journal.ecrire("sas", etape="import", lot=lot, decision="refusé", motif=motif, operateur=operateur)
    raise ErreurSas(f"Lot {lot} rejeté : {motif}")


def importer(cfg, dossier_cle: str | Path, journal) -> str:
    src = Path(dossier_cle)
    pol = politique(cfg)
    d = _dirs(cfg)
    lot_provisoire = re.sub(r"[^\w-]", "_", src.name)[:60] or "lot"
    try:
        manifeste, operateur = verifier_signature(src, pol.get("operateurs", []))
    except ValueError as e:
        _rejeter_lot(d, lot_provisoire, src, str(e), journal)
    lot = re.sub(r"[^\w-]", "_", str(manifeste.get("lot", "")))[:60]
    if not lot:
        _rejeter_lot(d, lot_provisoire, src, "lot sans identifiant", journal, operateur)
    if (d["quarantaine"] / lot).exists() or (d["a_valider"] / lot).exists():
        raise ErreurSas(f"Lot {lot} déjà importé.")
    fichiers = manifeste.get("fichiers", [])
    if len(fichiers) > pol.get("fichiers_max_par_lot", 200):
        _rejeter_lot(d, lot, src, "trop de fichiers dans le lot", journal, operateur)
    if sum(f.get("taille", 0) for f in fichiers) > pol.get("taille_max_lot_mo", 500) * 2**20:
        _rejeter_lot(d, lot, src, "lot trop volumineux", journal, operateur)
    base = (src / "fichiers").resolve()
    for f in fichiers:
        p = (base / f["chemin"]).resolve()
        if base not in p.parents or not p.is_file():                       # chemin hors du lot ou absent
            _rejeter_lot(d, lot, src, f"fichier absent ou hors du lot : {f['chemin']}", journal, operateur)
        if p.stat().st_size != f.get("taille") or sha256_fichier(p) != f.get("sha256"):
            _rejeter_lot(d, lot, src, f"empreinte différente du manifeste : {f['chemin']}", journal, operateur)
    reels = {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()}
    if reels != {f["chemin"] for f in fichiers}:
        _rejeter_lot(d, lot, src, "fichiers présents sur la clé mais absents du manifeste", journal, operateur)
    rapport = src / "rapport_station_blanche.json"
    if pol.get("rapport_station_blanche_obligatoire", True):
        if not rapport.is_file():
            _rejeter_lot(d, lot, src, "rapport de station blanche absent", journal, operateur)
        r = json.loads(rapport.read_text(encoding="utf-8"))
        analyses = {x.get("chemin"): x for x in r.get("fichiers", [])}
        for f in fichiers:
            x = analyses.get(f["chemin"])
            if not x or x.get("verdict") != "sain" or x.get("sha256") != f["sha256"]:
                _rejeter_lot(d, lot, src, f"fichier non déclaré sain par la station blanche : {f['chemin']}", journal, operateur)
    cible = d["quarantaine"] / lot
    shutil.copytree(src, cible)
    _ecrire_etat(cible, {"lot": lot, "operateur": operateur, "importe_le": date.today().isoformat(), "statut": "quarantaine",
                         "fichiers": {f["chemin"]: {"statut": "quarantaine"} for f in fichiers}})
    journal.ecrire("sas", etape="import", lot=lot, decision="accepté", motif="quarantaine", operateur=operateur,
                   fichiers=len(fichiers))
    return lot


def _extraire_isole(chemin: Path, delai_s: int = 60) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        sortie = Path(tmp) / "sortie.json"
        try:
            subprocess.run([sys.executable, "-I", str(EXTRACTEUR), str(chemin), str(sortie)], cwd=tmp, timeout=delai_s,
                           capture_output=True, env={"SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")})
        except subprocess.TimeoutExpired:
            return {"ok": False, "erreur": "délai d'extraction dépassé"}
        if not sortie.is_file():
            return {"ok": False, "erreur": "extracteur sans résultat"}
        return json.loads(sortie.read_text(encoding="utf-8"))


def controler(cfg, lot: str, journal) -> dict:
    d = _dirs(cfg)
    q = d["quarantaine"] / lot
    if not q.is_dir():
        raise ErreurSas(f"Lot {lot} absent de la quarantaine.")
    pol = politique(cfg)
    manifeste = json.loads((q / "manifeste.json").read_text(encoding="utf-8"))
    etat = _etat(q)
    for f in manifeste["fichiers"]:
        chemin = q / "fichiers" / f["chemin"]
        ext = chemin.suffix.lower()
        ctrl = []
        if ext not in pol.get("formats_acceptes", []):
            ctrl.append(("format", "✘", f"format {ext} non autorisé par la politique"))
        elif f["taille"] > pol.get("taille_max_fichier_mo", 50) * 2**20:
            ctrl.append(("taille", "✘", "fichier trop volumineux"))
        else:
            ctrl += K.type_reel(chemin, ext)
        extrait = None
        if K.bilan(ctrl) != "rejet":
            if ext in pol.get("formats_extraits_phase2", []):
                r = _extraire_isole(chemin)
                if r.get("ok"):
                    extrait = r["texte"]
                    ctrl.append(("extraction", "✔", f"{len(extrait)} caractères"))
                    ctrl += K.sur_texte(extrait, pol, r.get("alertes"), r.get("cache", ""))
                else:
                    ctrl.append(("extraction", "✘", r.get("erreur", "échec")))
            else:
                ctrl.append(("extraction", "⚠", f"extraction {ext} en attente du bac à sable conteneur"))
        bilan = K.bilan(ctrl)
        ident = re.sub(r"[^a-z0-9-]+", "-", Path(f["chemin"]).stem.lower()).strip("-")[:60] or "document"
        etat["fichiers"][f["chemin"]] = {
            "statut": "rejete" if bilan == "rejet" else ("a_valider" if extrait is not None else "quarantaine"),
            "bilan": bilan, "controles": [{"controle": c, "niveau": n, "detail": x} for c, n, x in ctrl],
            "fiche": {"id": ident, "titre": f.get("titre", Path(f["chemin"]).stem), "editeur": f.get("editeur", ""),
                      "type": f.get("type", "guide"), "version": f.get("version", ""),
                      "date_publication": f.get("date_publication", ""), "url_origine": f.get("url_origine", ""),
                      "date_import": date.today().isoformat(), "empreinte": "sha256:" + f["sha256"],
                      "licence": f.get("licence", ""), "confiance": f.get("confiance", "tiers"),
                      "classification": "public", "remplace": f.get("remplace", ""), "statut": "a_valider",
                      "validateur": "", "themes": f.get("themes", []), "referentiels_lies": f.get("referentiels_lies", []),
                      "droits": "tous", "lot": lot, "fichier": f["chemin"]}}
        if extrait is not None:
            (q / "extraits").mkdir(exist_ok=True)
            (q / "extraits" / f"{ident}.md").write_text(extrait, encoding="utf-8")
        journal.ecrire("sas", etape="controle", lot=lot, fichier=f["chemin"], decision=bilan,
                       motif="; ".join(f"{c} {n}" for c, n, _ in ctrl if n != "✔") or "ok")
    etat["statut"] = "a_valider"
    _ecrire_etat(q, etat)
    cible = d["a_valider"] / lot
    shutil.move(str(q), str(cible))
    return etat


def valider(cfg, lot: str, fichier: str, journal, *, validateur: str, confiance: str, droits: str = "tous",
            complements: dict | None = None) -> dict:
    d = _dirs(cfg)
    av = d["a_valider"] / lot
    etat = _etat(av)
    e = etat["fichiers"].get(fichier)
    if not e or e.get("statut") != "a_valider":
        raise ErreurSas("Fichier absent ou non validable (rejeté, déjà traité, ou extraction en attente).")
    if confiance not in CONFIANCES:
        raise ErreurSas(f"Niveau de confiance : {', '.join(CONFIANCES)}.")
    if not validateur.strip():
        raise ErreurSas("Le validateur doit être nommé.")
    if any(c["niveau"] == "✘" for c in e["controles"]):
        raise ErreurSas("Un contrôle est en rejet : validation impossible.")
    if not re.fullmatch(r"tous|groupe|site:[A-Z0-9_-]{1,40}|role:[a-z_]{1,40}", droits):
        raise ErreurSas("Droits : tous | groupe | site:<CODE> | role:<rôle>.")
    fiche = {**e["fiche"], **(complements or {}), "confiance": confiance, "droits": droits, "validateur": validateur,
             "statut": "publiee", "valide_le": date.today().isoformat()}
    if not RE_ID.match(fiche["id"]):
        raise ErreurSas("Identifiant de source invalide (minuscules, chiffres, tirets).")
    reg = lire_registre(cfg)
    if any(s["id"] == fiche["id"] and s["statut"] == "publiee" for s in reg["sources"]):
        raise ErreurSas(f"Une source publiée porte déjà l'identifiant {fiche['id']} : choisir un autre id ou retirer l'ancienne.")
    dest = cfg.chemin(cfg.section("corpus").get("externe", "corpus/externe")) / fiche["id"]
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(av / "extraits" / f"{e['fiche']['id']}.md", dest / "texte.md")
    shutil.copy2(av / "fichiers" / fichier, dest / f"original{Path(fichier).suffix.lower()}")
    (dest / "fiche.json").write_text(json.dumps(fiche, ensure_ascii=False, indent=2), encoding="utf-8")
    if fiche.get("remplace"):
        for s in reg["sources"]:
            if s["id"] == fiche["remplace"] and s["statut"] == "publiee":
                s["statut"], s["remplacee_par"] = "obsolete", fiche["id"]
                journal.ecrire("sas", etape="obsolescence", source=s["id"], decision="obsolète", motif=f"remplacée par {fiche['id']}")
    reg["sources"] = [s for s in reg["sources"] if s["id"] != fiche["id"]] + [fiche]
    ecrire_registre(cfg, reg)
    e["statut"] = "publie"
    _ecrire_etat(av, etat)
    journal.ecrire("sas", etape="validation", lot=lot, fichier=fichier, source=fiche["id"], decision="accepté",
                   motif=f"validée par {validateur} ({confiance})", empreinte=fiche["empreinte"])
    return fiche


def rejeter(cfg, lot: str, fichier: str, journal, *, motif: str, par: str) -> None:
    av = _dirs(cfg)["a_valider"] / lot
    etat = _etat(av)
    if fichier not in etat["fichiers"]:
        raise ErreurSas("Fichier inconnu dans ce lot.")
    etat["fichiers"][fichier].update({"statut": "rejete", "motif": motif, "par": par})
    _ecrire_etat(av, etat)
    journal.ecrire("sas", etape="validation", lot=lot, fichier=fichier, decision="refusé", motif=f"{motif} ({par})")


def retirer(cfg, ident: str, journal, *, motif: str, par: str) -> None:
    reg = lire_registre(cfg)
    s = next((x for x in reg["sources"] if x["id"] == ident), None)
    if not s:
        raise ErreurSas(f"Source {ident} inconnue.")
    s.update({"statut": "retiree", "retiree_le": date.today().isoformat(), "motif_retrait": motif})
    ecrire_registre(cfg, reg)
    texte = cfg.chemin(cfg.section("corpus").get("externe", "corpus/externe")) / ident / "texte.md"
    texte.unlink(missing_ok=True)
    journal.ecrire("sas", etape="retrait", source=ident, decision="retirée", motif=f"{motif} ({par})")


def verifier_integrite(cfg, journal) -> list[str]:
    """Empreintes des originaux des sources publiées (§15.5 règle 6) : tout écart retire la source."""
    ecarts = []
    base = cfg.chemin(cfg.section("corpus").get("externe", "corpus/externe"))
    for s in lire_registre(cfg)["sources"]:
        if s["statut"] not in ("publiee", "obsolete"):
            continue
        orig = next((base / s["id"]).glob("original.*"), None)
        if orig is None or "sha256:" + sha256_fichier(orig) != s.get("empreinte"):
            ecarts.append(s["id"])
            retirer(cfg, s["id"], journal, motif="empreinte de l'original différente", par="contrôle d'intégrité")
    return ecarts
