# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Construction de l'index (roadmap §8.3, §9.3).

Extraction → découpage → en-têtes de contexte → embeddings → index.

- Phase 1 : `index.json` (passages + vecteurs), recherche cosinus en mémoire.
- Phase 2 : `index.sqlite` : table des passages, FTS5 (mots-clés, sans accents)
  et sqlite-vec (vecteurs, distance cosinus), dans un seul fichier sauvegardable.
- La version du corpus (empreinte de l'ensemble des passages) et le modèle
  d'embedding sont stockés dans l'index : la passerelle refuse un index produit
  avec un autre modèle que celui de la configuration.
- Les embeddings déjà calculés sont réutilisés (cache par empreinte de passage
  et modèle) : seule la partie modifiée du corpus est recalculée.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import struct
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import PRODUIT, VERSION
from ..moteur import Moteur
from .decouper import Passage, decouper
from .extraire import extraire_corpus

LOT_EMBEDDING = 16


def ouvrir_sqlite(chemin: str | os.PathLike, lecture_seule: bool = False) -> sqlite3.Connection:
    import sqlite_vec
    uri = f"file:{Path(chemin).as_posix()}{'?mode=ro' if lecture_seule else ''}"
    db = sqlite3.connect(uri, uri=True, check_same_thread=False)
    db.enable_load_extension(True)
    sqlite_vec.load(db)
    db.enable_load_extension(False)
    return db


def vecteur_binaire(v: list[float]) -> bytes:
    return struct.pack(f"{len(v)}f", *v)


class CacheEmbeddings:
    def __init__(self, chemin: Path):
        chemin.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(chemin)
        self.db.execute("CREATE TABLE IF NOT EXISTS cache(cle TEXT PRIMARY KEY, vecteur TEXT)")

    @staticmethod
    def cle(modele: str, texte: str) -> str:
        return hashlib.sha256(f"{modele}\n{texte}".encode("utf-8")).hexdigest()

    def lire(self, cles: list[str]) -> dict[str, list[float]]:
        res = {}
        for i in range(0, len(cles), 500):
            lot = cles[i:i + 500]
            q = f"SELECT cle, vecteur FROM cache WHERE cle IN ({','.join('?' * len(lot))})"
            res.update({k: json.loads(v) for k, v in self.db.execute(q, lot)})
        return res

    def ecrire(self, couples: dict[str, list[float]]) -> None:
        self.db.executemany("INSERT OR REPLACE INTO cache VALUES (?, ?)",
                            [(k, json.dumps(v)) for k, v in couples.items()])
        self.db.commit()


def calculer_embeddings(moteur: Moteur, modele: str, textes: list[str], cache: CacheEmbeddings | None,
                        journal=print) -> list[list[float]]:
    cles = [CacheEmbeddings.cle(modele, t) for t in textes]
    connus = cache.lire(cles) if cache else {}
    a_calculer = [i for i, k in enumerate(cles) if k not in connus]
    journal(f"Embeddings : {len(textes) - len(a_calculer)} en cache, {len(a_calculer)} à calculer ({modele}).")
    t0 = time.perf_counter()
    for n, i in enumerate(range(0, len(a_calculer), LOT_EMBEDDING)):
        lot = a_calculer[i:i + LOT_EMBEDDING]
        vecs = moteur.embed([textes[j] for j in lot])
        nouveaux = {cles[j]: v for j, v in zip(lot, vecs)}
        connus.update(nouveaux)
        if cache:
            cache.ecrire(nouveaux)
        fait = min(i + LOT_EMBEDDING, len(a_calculer))
        if n % 5 == 0 or fait == len(a_calculer):
            ecoule = time.perf_counter() - t0
            journal(f"  {fait}/{len(a_calculer)} ({ecoule:.0f} s)")
    return [connus[k] for k in cles]


def version_corpus(passages: list[Passage]) -> str:
    h = hashlib.sha256()
    for p in sorted(passages, key=lambda x: x.uid):
        h.update(p.empreinte.encode())
    return h.hexdigest()[:16]


def ecrire_json(chemin: Path, meta: dict, passages: list[Passage], vecteurs: list[list[float]]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump({"meta": meta, "passages": [{**p.dict(), "vecteur": [round(x, 6) for x in v]}
                                               for p, v in zip(passages, vecteurs)]}, f, ensure_ascii=False)
    os.replace(tmp, chemin)


def ecrire_sqlite(chemin: Path, meta: dict, passages: list[Passage], vecteurs: list[list[float]]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(".tmp")
    if tmp.exists():
        tmp.unlink()
    dim = len(vecteurs[0]) if vecteurs else 0
    db = ouvrir_sqlite(tmp)
    db.executescript(f"""
        CREATE TABLE meta(cle TEXT PRIMARY KEY, valeur TEXT);
        CREATE TABLE passages(
            id INTEGER PRIMARY KEY, uid TEXT UNIQUE, source TEXT, module TEXT, origine TEXT, referentiel TEXT,
            mesure TEXT, titre TEXT, chemin TEXT, entete TEXT, texte TEXT, version TEXT, ancre TEXT,
            niveau TEXT, confiance TEXT, priorite TEXT, etiquette TEXT, mots INTEGER, empreinte TEXT,
            statut TEXT DEFAULT 'publiee', extra TEXT);
        CREATE INDEX passages_mesure ON passages(mesure COLLATE NOCASE);
        CREATE VIRTUAL TABLE passages_fts USING fts5(
            entete, texte, mesure, content='passages', content_rowid='id',
            tokenize="unicode61 remove_diacritics 2");
        CREATE VIRTUAL TABLE passages_vec USING vec0(embedding float[{dim}] distance_metric=cosine);
    """)
    for i, (p, v) in enumerate(zip(passages, vecteurs), start=1):
        d = p.dict()
        db.execute("""INSERT INTO passages(id, uid, source, module, origine, referentiel, mesure, titre, chemin, entete,
                      texte, version, ancre, niveau, confiance, priorite, etiquette, mots, empreinte, statut, extra)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (i, d["uid"], d["source"], d["module"], d["origine"], d["referentiel"], d["mesure"], d["titre"],
                    json.dumps(d["chemin"], ensure_ascii=False), d["entete"], d["texte"], d["version"], d["ancre"],
                    d["niveau"], d["confiance"], d["priorite"], d["etiquette"], d["mots"], d["empreinte"],
                    d["extra"].get("statut", "publiee"), json.dumps(d["extra"], ensure_ascii=False)))
        db.execute("INSERT INTO passages_vec(rowid, embedding) VALUES (?, ?)", (i, vecteur_binaire(v)))
    db.execute("INSERT INTO passages_fts(passages_fts) VALUES ('rebuild')")
    db.executemany("INSERT INTO meta VALUES (?, ?)", [(k, json.dumps(v, ensure_ascii=False)) for k, v in meta.items()])
    db.commit()
    db.close()
    try:
        os.replace(tmp, chemin)
    except PermissionError as e:              # Windows : un index ouvert ne peut pas être remplacé
        raise PermissionError(f"{chemin} est ouvert par un autre processus (passerelle ?) : l'arrêter puis réindexer. "
                              f"Le nouvel index est dans {tmp}.") from e


def empreinte_fichier(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return "sha256:" + h.hexdigest()


def indexer(cfg, moteur: Moteur, *, formats=("sqlite", "json"), journal=print) -> dict:
    t0 = time.perf_counter()
    sections = extraire_corpus(cfg)
    try:                                     # corpus externe validé (sas d'import, §15)
        from ..sas.externe import sections_externes
        externes = sections_externes(cfg)
    except FileNotFoundError:
        externes = []
    d = cfg.section("decoupage")
    passages = decouper(sections + externes, d.get("mots_min", 300), d.get("mots_max", 800), d.get("chevauchement", 0.12))
    journal(f"Corpus : {len(sections)} sections internes, {len(externes)} externes → {len(passages)} passages.")
    from .extraire import AVERTISSEMENTS
    for avert in dict.fromkeys(AVERTISSEMENTS):
        journal(f"⚠ {avert}")
    m = cfg.section("moteur")
    modele = m.get("modele_embedding", "")
    if moteur.nom == "simule":
        modele = "simule"
    idx = cfg.section("index")
    cache = CacheEmbeddings(cfg.chemin(idx.get("cache_embeddings", "donnees/cache_embeddings.sqlite")))
    vecteurs = calculer_embeddings(moteur, modele, [p.texte_embedding() for p in passages], cache, journal)
    empreintes = moteur.modeles_installes() if moteur.nom == "ollama" else {}
    meta = {
        "produit": PRODUIT, "version_produit": VERSION,
        "cree_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "version_corpus": version_corpus(passages), "passages": len(passages),
        "modele_embedding": modele, "empreinte_modele_embedding": empreintes.get(modele, ""),
        "dimension": len(vecteurs[0]) if vecteurs else 0, "moteur": moteur.nom,
        "decoupage": d,
        "repartition": {o: sum(1 for p in passages if p.origine == o) for o in sorted({p.origine for p in passages})},
    }
    res = {"meta": meta, "fichiers": {}}
    if "json" in formats:
        f = cfg.chemin(idx.get("json", "donnees/index.json"))
        ecrire_json(f, meta, passages, vecteurs)
        res["fichiers"]["json"] = {"chemin": str(f), "empreinte": empreinte_fichier(f)}
    if "sqlite" in formats:
        f = cfg.chemin(idx.get("sqlite", "donnees/index.sqlite"))
        ecrire_sqlite(f, meta, passages, vecteurs)
        res["fichiers"]["sqlite"] = {"chemin": str(f), "empreinte": empreinte_fichier(f)}
    # Empreintes de l'index (§11 Intégrité), à côté de l'index
    sortie = cfg.chemin(idx.get("sqlite", "donnees/index.sqlite")).parent / "index.sha256.json"
    sortie.write_text(json.dumps({**meta, "fichiers": res["fichiers"]}, ensure_ascii=False, indent=2), encoding="utf-8")
    journal(f"Index écrit en {time.perf_counter() - t0:.0f} s — version du corpus {meta['version_corpus']}.")
    return res


def main(argv=None) -> int:
    import argparse
    from .. import config as cfgmod, moteur as motmod
    ap = argparse.ArgumentParser(description="Indexe le corpus WerbSMSI pour WerbSMSI.AI.")
    ap.add_argument("--config", help="fichier de configuration (défaut : config/werbsmsi_ai.json)")
    ap.add_argument("--simule", action="store_true", help="moteur simulé (sans modèle, pour essai)")
    ap.add_argument("--format", choices=["sqlite", "json", "tous"], default="tous")
    a = ap.parse_args(argv)
    cfg = cfgmod.charger(a.config)
    mcfg = dict(cfg.section("moteur"), **({"type": "simule"} if a.simule else {}))
    mot = motmod.creer(mcfg)
    formats = ("sqlite", "json") if a.format == "tous" else (a.format,)
    indexer(cfg, mot, formats=formats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
