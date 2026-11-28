# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Extracteur de texte exécuté dans un processus séparé (bac à sable de phase 2).

Lancé par le sas avec `python -I extracteur.py <entrée> <sortie.json>` : mode
isolé (aucun module du dossier courant, aucune variable PYTHON*), bibliothèque
standard seulement, délai limité par l'appelant. Il ne lit que le fichier
d'entrée et n'écrit que le fichier de sortie.

Formats pris en charge en phase 2 : .md .txt .csv .json .html .htm. Les PDF et
documents bureautiques demandent des analyseurs tiers (surface d'attaque
connue) : ils seront extraits dans un conteneur sans réseau ni privilèges
(deploiement/bac_a_sable), et restent en quarantaine d'ici là.
"""
import csv
import html
import html.parser
import io
import json
import re
import sys

TAILLE_MAX = 50 * 1024 * 1024


class Html(html.parser.HTMLParser):
    CACHE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0|color\s*:\s*(#fff\b|#ffffff|white)", re.I)
    IGNORES = {"script", "style", "noscript", "template"}
    BLOCS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.morceaux, self.pile, self.cache, self.alertes, self.caches = [], [], 0, set(), []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "iframe", "object", "embed", "form"):
            self.alertes.add(f"balise active <{tag}>")
        if any(k.startswith("on") for k in a):
            self.alertes.add("gestionnaire d'événement")
        cache = tag in self.IGNORES or "hidden" in a or bool(self.CACHE.search(a.get("style") or ""))
        self.pile.append((tag, cache))
        if cache:
            self.cache += 1
        if tag in self.BLOCS:
            self.morceaux.append("\n")
        m = re.match(r"h([1-6])$", tag)
        if m and not self.cache:
            self.morceaux.append("#" * int(m.group(1)) + " ")

    def handle_endtag(self, tag):
        while self.pile:
            t, c = self.pile.pop()
            if c:
                self.cache -= 1
            if t == tag:
                break
        if tag in self.BLOCS:
            self.morceaux.append("\n")

    def handle_data(self, data):
        if self.cache:
            if data.strip() and not (self.pile and self.pile[-1][0] in self.IGNORES):
                self.alertes.add("texte caché (style ou attribut hidden)")
                self.caches.append(data.strip())       # non indexé, mais analysé par les contrôles
            return
        self.morceaux.append(data)


def lire_texte(octets: bytes) -> str:
    if b"\x00" in octets[:65536]:
        raise ValueError("octets nuls : fichier binaire déguisé")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return octets.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("encodage illisible")


def extraire(chemin: str) -> dict:
    with open(chemin, "rb") as f:
        octets = f.read(TAILLE_MAX + 1)
    if len(octets) > TAILLE_MAX:
        raise ValueError("fichier trop volumineux")
    ext = chemin.rsplit(".", 1)[-1].lower() if "." in chemin else ""
    alertes, cache = [], ""
    if ext in ("md", "txt"):
        texte = lire_texte(octets)
    elif ext in ("html", "htm"):
        p = Html()
        p.feed(lire_texte(octets))
        texte = html.unescape("".join(p.morceaux))
        alertes, cache = sorted(p.alertes), "\n".join(p.caches)
    elif ext == "csv":
        lignes = list(csv.reader(io.StringIO(lire_texte(octets))))
        texte = "\n".join(" | ".join(c.strip() for c in l) for l in lignes[:20000])
    elif ext == "json":
        texte = json.dumps(json.loads(lire_texte(octets)), ensure_ascii=False, indent=1)
    else:
        raise ValueError(f"extraction .{ext} non disponible en phase 2 (bac à sable conteneur à mettre en place)")
    texte = re.sub(r"[ \t]+\n", "\n", texte)
    texte = re.sub(r"\n{3,}", "\n\n", texte).strip()
    return {"texte": texte, "alertes": alertes, "cache": cache}


if __name__ == "__main__":
    try:
        res = extraire(sys.argv[1])
        res["ok"] = True
    except Exception as e:  # noqa: BLE001 - tout échec devient un rejet motivé
        res = {"ok": False, "erreur": f"{type(e).__name__} : {e}"[:500]}
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False)
