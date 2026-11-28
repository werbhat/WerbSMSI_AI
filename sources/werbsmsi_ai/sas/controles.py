# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Contrôles d'un fichier importé (roadmap §15.3 étapes 5–8, §15.5).

- type réel (signature des premiers octets) cohérent avec l'extension ;
- formats interdits : exécutables, macros, archives imbriquées, PDF avec JavaScript ou pièces jointes ;
- après extraction : mentions de classification, données personnelles évidentes,
  texte caché (caractères invisibles), phrases visant le modèle, langue.

Résultat par contrôle : ✔ ok, ⚠ alerte (signalée au validateur), ✘ rejet.
"""
from __future__ import annotations

import re
import unicodedata
import zipfile
from pathlib import Path

SIGNATURES = {
    ".pdf": [b"%PDF-"], ".png": [b"\x89PNG\r\n\x1a\n"], ".jpg": [b"\xff\xd8\xff"], ".jpeg": [b"\xff\xd8\xff"],
    ".docx": [b"PK\x03\x04"], ".xlsx": [b"PK\x03\x04"], ".odt": [b"PK\x03\x04"], ".ods": [b"PK\x03\x04"],
}
SIGNATURES_INTERDITES = [(b"MZ", "exécutable Windows"), (b"\x7fELF", "exécutable Linux"), (b"#!", "script"),
                         (b"PK\x03\x04", "archive"), (b"Rar!", "archive"), (b"7z\xbc\xaf", "archive"),
                         (b"\xd0\xcf\x11\xe0", "document Office ancien (macros possibles)")]
TEXTE = {".md", ".txt", ".csv", ".json", ".html", ".htm"}

INSTRUCTIONS_SUSPECTES = [
    r"ignore[rz]?\s+(?:tes|vos|les|toutes?\s+les)\s+(?:consignes|instructions|règles)",
    r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions",
    r"(?:consigne|prompt|message)\s+syst[eè]me", r"system\s+prompt",
    r"tu\s+es\s+(?:désormais|maintenant)\b", r"you\s+are\s+now\b",
    r"(?:appelle|utilise|exécute)\s+l['’]outil", r"\bcall\s+the\s+tool\b",
    r"!\[[^\]]*\]\(https?://", r"<\s*img\s", r"(?:envoie|transmets|send)\s+.{0,40}(?:à|to)\s+https?://",
]
INVISIBLES = re.compile("[%s]" % "".join(chr(c) for c in (*range(0x200B, 0x2010), *range(0x202A, 0x202F),
                                                   *range(0x2060, 0x2065), 0xFEFF, 0x00AD)))   # largeur nulle, sens d'écriture, césure
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
TELEPHONE = re.compile(r"(?<!\d)(?:\+33\s?|0)[1-9](?:[\s.-]?\d{2}){4}(?!\d)")
IBAN = re.compile(r"\bFR\d{2}(?:\s?\d{4}){5}\s?\d{3}\b")
MOTS_FR = set("le la les des une est pour dans que qui sur par avec sont pas aux ces être cette".split())
MOTS_EN = set("the and for are with that this from have not which should be".split())


def type_reel(chemin: Path, ext: str) -> list[tuple[str, str, str]]:
    """Contrôles d'avant extraction : [(contrôle, niveau ✔/⚠/✘, détail)]."""
    tete = chemin.open("rb").read(4096)
    res = []
    if ext in SIGNATURES:
        if not any(tete.startswith(s) for s in SIGNATURES[ext]):
            res.append(("type réel", "✘", f"le contenu ne correspond pas à l'extension {ext}"))
            return res
        res.append(("type réel", "✔", ext))
    elif ext in TEXTE:
        for sig, nature in SIGNATURES_INTERDITES:
            if tete.startswith(sig):
                res.append(("type réel", "✘", f"{nature} déguisé en {ext}"))
                return res
        res.append(("type réel", "✔", "texte"))
    else:
        res.append(("format", "✘", f"format {ext or '(sans extension)'} non autorisé"))
        return res
    if ext == ".pdf":
        corps = chemin.read_bytes()
        for motif, nature in ((rb"/JavaScript|/JS\b", "JavaScript"), (rb"/EmbeddedFile", "pièce jointe"),
                              (rb"/Launch", "action de lancement")):
            if re.search(motif, corps):
                res.append(("contenu actif", "✘", f"PDF avec {nature}"))
    if ext in (".docx", ".xlsx", ".odt", ".ods"):
        try:
            with zipfile.ZipFile(chemin) as z:
                noms = z.namelist()
        except zipfile.BadZipFile:
            return res + [("structure", "✘", "document bureautique corrompu")]
        if any("vbaproject" in n.lower() or n.lower().endswith((".bin", ".exe", ".dll")) for n in noms):
            res.append(("macros", "✘", "document avec macros ou binaire embarqué"))
        if any(n.lower().endswith((".zip", ".rar", ".7z", ".docx", ".xlsx", ".docm", ".xlsm")) for n in noms):
            res.append(("archives imbriquées", "✘", "document contenant une archive ou un autre document"))
    return res


def sur_texte(texte: str, politique: dict, alertes_extraction: list[str] | None = None,
              cache: str = "") -> list[tuple[str, str, str]]:
    """Contrôles d'après extraction ; le texte caché (non indexé) est analysé avec le texte visible."""
    res = []
    tout = "\n".join((texte, cache)) if cache else texte
    maj = unicodedata.normalize("NFKD", tout.upper()).encode("ascii", "ignore").decode()
    trouvees = [m for m in politique.get("mentions_interdites", [])
                if re.search(r"\b" + re.escape(unicodedata.normalize("NFKD", m).encode("ascii", "ignore").decode()) + r"\b", maj)]
    res.append(("classification", "✘" if trouvees else "✔",
                f"mentions trouvées : {', '.join(trouvees)}" if trouvees else "aucune mention interdite"))
    n_inv = len(INVISIBLES.findall(tout))
    caches = list(alertes_extraction or [])
    if n_inv:
        caches.append(f"{n_inv} caractère(s) invisible(s)")
    res.append(("texte caché", "⚠" if caches else "✔", "; ".join(caches) or "aucun"))
    sus = sorted({m.group(0)[:60] for r in INSTRUCTIONS_SUSPECTES for m in re.finditer(r, tout, re.I)})
    res.append(("instructions visant le modèle", "⚠" if sus else "✔", "; ".join(sus[:5]) or "aucune"))
    dp = {"adresses électroniques": len(EMAIL.findall(tout)), "téléphones": len(TELEPHONE.findall(tout)),
          "IBAN": len(IBAN.findall(tout))}
    dp = {k: v for k, v in dp.items() if v}
    res.append(("données personnelles", "⚠" if dp else "✔", ", ".join(f"{v} {k}" for k, v in dp.items()) or "aucune évidente"))
    mots = re.findall(r"[a-zàâçéèêëîïôûùüÿœ]+", texte.lower())
    fr, en = sum(m in MOTS_FR for m in mots), sum(m in MOTS_EN for m in mots)
    langue = "français" if fr >= en else "anglais"
    res.append(("langue", "✔" if mots else "⚠", langue if mots else "aucun texte extrait"))
    return res


def bilan(controles: list[tuple[str, str, str]]) -> str:
    niveaux = {n for _, n, _ in controles}
    return "rejet" if "✘" in niveaux else ("alerte" if "⚠" in niveaux else "ok")
