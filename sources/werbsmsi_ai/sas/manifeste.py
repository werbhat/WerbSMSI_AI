# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Manifeste signé d'un lot transféré par clé USB (roadmap §15.3, annexe F).

`manifeste.json` liste chaque fichier (chemin, taille, SHA-256, provenance) ;
`manifeste.sig` contient la signature Ed25519 (hexadécimal) des octets exacts de
`manifeste.json`, faite en zone connectée avec la clé privée de l'opérateur.
Le système IA ne détient que les clés PUBLIQUES des opérateurs enrôlés
(config/politique_import.json › operateurs).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

FORMAT = "WERBSMSI-AI-LOT"


def sha256_fichier(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def generer_cles(prive: Path, mot_de_passe: bytes | None = None) -> str:
    """Crée la clé privée (PEM, chiffrée si mot de passe) et renvoie la clé publique (hexadécimal)."""
    cle = Ed25519PrivateKey.generate()
    chiffrement = (serialization.BestAvailableEncryption(mot_de_passe) if mot_de_passe
                   else serialization.NoEncryption())
    prive.parent.mkdir(parents=True, exist_ok=True)
    prive.write_bytes(cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, chiffrement))
    return cle.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def charger_cle_privee(prive: Path, mot_de_passe: bytes | None = None) -> Ed25519PrivateKey:
    return serialization.load_pem_private_key(prive.read_bytes(), password=mot_de_passe)


def construire(dossier_fichiers: Path, *, lot: str, type_lot: str, operateur: str, metadonnees: dict | None = None) -> dict:
    metadonnees = metadonnees or {}
    fichiers = []
    for f in sorted(p for p in dossier_fichiers.rglob("*") if p.is_file()):
        rel = f.relative_to(dossier_fichiers).as_posix()
        fichiers.append({"chemin": rel, "taille": f.stat().st_size, "sha256": sha256_fichier(f), **metadonnees.get(rel, {})})
    return {"format": FORMAT, "schema": 1, "lot": lot, "type": type_lot, "operateur": operateur,
            "cree_le": datetime.now(timezone.utc).isoformat(timespec="seconds"), "fichiers": fichiers}


def signer(manifeste: dict, cle: Ed25519PrivateKey, dossier_lot: Path) -> None:
    octets = (json.dumps(manifeste, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (dossier_lot / "manifeste.json").write_bytes(octets)
    (dossier_lot / "manifeste.sig").write_text(cle.sign(octets).hex() + "\n", encoding="ascii")


def verifier_signature(dossier_lot: Path, operateurs: list[dict]) -> tuple[dict, str]:
    """(manifeste, nom de l'opérateur) si la signature est celle d'un opérateur enrôlé ; sinon ValueError."""
    f, s = dossier_lot / "manifeste.json", dossier_lot / "manifeste.sig"
    if not f.is_file() or not s.is_file():
        raise ValueError("manifeste.json ou manifeste.sig absent")
    octets = f.read_bytes()
    try:
        sig = bytes.fromhex(s.read_text(encoding="ascii").strip())
    except ValueError as e:
        raise ValueError("signature illisible") from e
    for op in operateurs:
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(op["cle_publique"])).verify(sig, octets)
        except (InvalidSignature, ValueError, KeyError):
            continue
        m = json.loads(octets)
        if m.get("format") != FORMAT:
            raise ValueError("format de manifeste inconnu")
        return m, op.get("nom", "?")
    raise ValueError("signature invalide ou opérateur non enrôlé")
