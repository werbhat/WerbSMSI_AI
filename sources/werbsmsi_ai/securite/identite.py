# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Identité de la passerelle et certificat TLS interne (verrou 3 de l'activation, atelier/integration_portail/activation_ia.md).

Identité : une clé ECDSA P-256 propre à chaque installation. Le portail envoie un défi aléatoire ;
la passerelle le signe ; le portail vérifie avec la clé publique (JWK) que l'administrateur a
déclarée dans `werbsmsi.ia.json`. Sans cette preuve, un autre programme qui écouterait sur la même
adresse pourrait se faire passer pour l'assistant et recevoir les questions et le ticket.

- Message signé : « WERBSMSI-IA/identite/v1: » + défi (séparation de domaine : la clé ne signe rien d'autre).
- Signature au format IEEE P1363 (r ‖ s, 64 octets), celui que vérifie WebCrypto
  (`crypto.subtle.verify({name: "ECDSA", hash: "SHA-256"}, …)`), encodée en base64url.
- Empreinte de la clé : RFC 7638 (SHA-256 du JWK canonique), à comparer à l'écran lors de la déclaration.

Certificat TLS : une autorité interne (AC) propre à l'installation signe le certificat de la
passerelle (127.0.0.1, localhost, werbsmsi-ai.interne). Le certificat de l'AC est à approuver sur
les postes, sinon Edge refuse la connexion. La clé de l'AC sert une fois puis peut être rangée hors ligne.
"""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature, encode_dss_signature
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

DOMAINE = "WERBSMSI-IA/identite/v1:"
CONTRAT_API = "1"
RE_DEFI = re.compile(r"^[A-Za-z0-9_-]{22,128}$")          # ≥ 16 octets aléatoires en base64url
HOTES_TLS = ["127.0.0.1", "localhost", "werbsmsi-ai.interne"]


def b64u(octets: bytes) -> str:
    return base64.urlsafe_b64encode(octets).decode().rstrip("=")


def deb64u(texte: str) -> bytes:
    return base64.urlsafe_b64decode(texte + "=" * (-len(texte) % 4))


def _ecrire_cle(chemin: Path, cle) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_bytes(cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    try:
        chemin.chmod(0o600)
    except OSError:
        pass


def jwk(cle_publique: ec.EllipticCurvePublicKey) -> dict:
    n = cle_publique.public_numbers()
    return {"kty": "EC", "crv": "P-256", "x": b64u(n.x.to_bytes(32, "big")), "y": b64u(n.y.to_bytes(32, "big"))}


def empreinte_jwk(j: dict) -> str:
    """Empreinte RFC 7638 : SHA-256 du JWK réduit à crv, kty, x, y, trié, sans espace."""
    canon = json.dumps({k: j[k] for k in ("crv", "kty", "x", "y")}, separators=(",", ":"), sort_keys=True)
    return "sha256:" + b64u(hashlib.sha256(canon.encode()).digest())


def cle_depuis_jwk(j: dict) -> ec.EllipticCurvePublicKey:
    return ec.EllipticCurvePublicNumbers(int.from_bytes(deb64u(j["x"]), "big"), int.from_bytes(deb64u(j["y"]), "big"),
                                         ec.SECP256R1()).public_key()


class Identite:
    def __init__(self, cle: ec.EllipticCurvePrivateKey):
        self.cle = cle
        self.jwk = jwk(cle.public_key())
        self.empreinte = empreinte_jwk(self.jwk)

    @classmethod
    def charger(cls, chemin: str | Path) -> "Identite":
        cle = serialization.load_pem_private_key(Path(chemin).read_bytes(), password=None)
        if not isinstance(cle, ec.EllipticCurvePrivateKey) or cle.curve.name != "secp256r1":
            raise ValueError("clé d'identité : ECDSA P-256 attendue")
        return cls(cle)

    @classmethod
    def creer(cls, chemin: str | Path) -> "Identite":
        chemin = Path(chemin)
        if chemin.exists():
            raise FileExistsError(f"{chemin} existe déjà : une installation garde la même identité.")
        cle = ec.generate_private_key(ec.SECP256R1())
        _ecrire_cle(chemin, cle)
        return cls(cle)

    def signer_defi(self, defi: str) -> dict:
        if not RE_DEFI.match(defi or ""):
            raise ValueError("défi invalide (base64url, 22 à 128 caractères)")
        der = self.cle.sign((DOMAINE + defi).encode("ascii"), ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(der)
        return {"signature": b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big")), "algorithme": "ES256",
                "message": DOMAINE + "<defi>", "cle_publique": self.jwk, "empreinte": self.empreinte,
                "contrat_api": CONTRAT_API}

    def publique(self) -> dict:
        return {"cle_publique": self.jwk, "empreinte": self.empreinte, "contrat_api": CONTRAT_API}


def verifier_signature(j: dict, defi: str, signature_b64u: str) -> bool:
    """Vérification telle que le portail la fera (tests, outils)."""
    from cryptography.exceptions import InvalidSignature
    brut = deb64u(signature_b64u)
    if len(brut) != 64:
        return False
    der = encode_dss_signature(int.from_bytes(brut[:32], "big"), int.from_bytes(brut[32:], "big"))
    try:
        cle_depuis_jwk(j).verify(der, (DOMAINE + defi).encode("ascii"), ec.ECDSA(hashes.SHA256()))
        return True
    except InvalidSignature:
        return False


# --------------------------------------------------------------------------- certificat TLS interne

def creer_certificats(dossier: str | Path, hotes: list[str] | None = None, *, duree_jours: int = 825,
                      organisation: str = "WerbSMSI.AI") -> dict[str, Path]:
    """AC interne + certificat serveur signé par elle. Renvoie les chemins créés."""
    dossier = Path(dossier)
    hotes = hotes or HOTES_TLS
    f = {"ac_cert": dossier / "ac_werbsmsi_ai.crt", "ac_cle": dossier / "ac_werbsmsi_ai.cle.pem",
         "cert": dossier / "passerelle.crt", "cle": dossier / "passerelle.cle.pem"}
    if any(p.exists() for p in f.values()):
        raise FileExistsError(f"Certificats déjà présents dans {dossier}.")
    maintenant = datetime.now(timezone.utc)
    ac_cle = ec.generate_private_key(ec.SECP256R1())
    ac_nom = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, organisation),
                        x509.NameAttribute(NameOID.COMMON_NAME, f"{organisation} – autorité interne")])
    ac = (x509.CertificateBuilder().subject_name(ac_nom).issuer_name(ac_nom).public_key(ac_cle.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(maintenant - timedelta(minutes=5))
          .not_valid_after(maintenant + timedelta(days=3650))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False,
                                       data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True,
                                       encipher_only=False, decipher_only=False), critical=True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ac_cle.public_key()), critical=False)
          .sign(ac_cle, hashes.SHA256()))
    cle = ec.generate_private_key(ec.SECP256R1())
    noms = []
    for h in hotes:
        try:
            noms.append(x509.IPAddress(ipaddress.ip_address(h)))
        except ValueError:
            noms.append(x509.DNSName(h))
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, organisation),
                                     x509.NameAttribute(NameOID.COMMON_NAME, hotes[-1])]))
            .issuer_name(ac_nom).public_key(cle.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(maintenant - timedelta(minutes=5)).not_valid_after(maintenant + timedelta(days=duree_jours))
            .add_extension(x509.SubjectAlternativeName(noms), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ac_cle.public_key()), critical=False)
            .sign(ac_cle, hashes.SHA256()))
    dossier.mkdir(parents=True, exist_ok=True)
    f["ac_cert"].write_bytes(ac.public_bytes(serialization.Encoding.PEM))
    _ecrire_cle(f["ac_cle"], ac_cle)
    f["cert"].write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    _ecrire_cle(f["cle"], cle)
    return f


def empreinte_certificat(chemin: str | Path) -> str:
    c = x509.load_pem_x509_certificate(Path(chemin).read_bytes())
    return "sha256:" + c.fingerprint(hashes.SHA256()).hex(":").upper()
