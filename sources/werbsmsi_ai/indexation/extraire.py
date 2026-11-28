# -*- coding: utf-8 -*-
# WerbSMSI.AI – Développé par @WerbHat
"""Extraction du corpus interne (roadmap §9.1) en sections structurées.

Lecture seule des dépôts WerbSMSI : aucun fichier n'est modifié. Chaque section
porte ses métadonnées (source, module, référentiel, identifiant de mesure,
version, ancre, niveau d'accès) et le chemin de titres qui servira d'en-tête de
contexte (roadmap §14.2 n° 4).

À ne pas indexer : les données de l'organisation (inventaires, SI, analyses de
risques réelles) — seuls les guides, référentiels et la charte le sont (§9.1).
"""
from __future__ import annotations

import glob
import html
import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path


@dataclass
class Section:
    source: str                      # chemin relatif à Env WerbSMSI (ou à corpus/externe)
    module: str
    titre_doc: str
    chemin: list[str]                # titres englobants, du plus large au plus précis
    texte: str
    origine: str = "guide"           # guide | referentiel | mesure | charte | fiche | externe
    referentiel: str = ""
    mesure: str = ""                 # identifiant de mesure (« 1.1-EI/EE », « SR 1.1 », « EX-CARTO »)
    version: str = ""
    ancre: str = ""
    niveau: str = "tous"             # niveau d'accès : tous | groupe | site:<CODE> | role:<role>
    confiance: str = "interne"       # officielle | interne | tiers (§15.4)
    priorite: str = "P1"
    unite: bool = False              # True : ne jamais fusionner (une mesure = un passage, §9.3)
    etiquette: str = ""              # forme de citation : [NIS2 1.1-EI/EE], [Guide WerbMap › …]
    extra: dict = field(default_factory=dict)

    def dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------- Markdown

_RE_TITRE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_RE_COMMENTAIRE = re.compile(r"<!--.*?-->", re.S)
_RE_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_RE_LIEN = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_RE_BALISE = re.compile(r"</?[a-zA-Z][^>]*>")


def nettoyer_markdown(t: str) -> str:
    t = _RE_COMMENTAIRE.sub("", t)
    t = _RE_IMAGE.sub(lambda m: f"(image : {m.group(1)})" if m.group(1) else "", t)
    t = _RE_LIEN.sub(r"\1", t)          # aucun lien externe ne passe dans le corpus (§12.3)
    t = _RE_BALISE.sub("", t)
    t = html.unescape(t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def slug(t: str) -> str:
    t = re.sub(r"[^\w\s-]", "", t.lower(), flags=re.U)
    return re.sub(r"[\s_]+", "-", t).strip("-")[:80]


_RE_ENTETE_YAML = re.compile(r"^\s*---\s*\n(.*?)\n---\s*\n", re.S)


def entete_yaml(texte: str) -> tuple[dict, str]:
    """En-tête « --- clé: valeur --- » d'une fiche (module, ecran, niveau, mots_cles) et texte sans en-tête."""
    t = _RE_COMMENTAIRE.sub("", texte)
    m = _RE_ENTETE_YAML.match(t)
    if not m:
        return {}, texte
    res = {}
    for ligne in m.group(1).splitlines():
        km = re.match(r"^([A-Za-z_]\w*)\s*:\s*(.*)$", ligne.strip())
        if km:
            v = km.group(2).strip()
            res[km.group(1)] = [x.strip() for x in v[1:-1].split(",") if x.strip()] if v.startswith("[") else v
    return res, t[m.end():]


def decouper_markdown(texte: str) -> tuple[str, list[tuple[list[str], str]]]:
    """Renvoie (titre du document, [(chemin de titres, contenu)]) en suivant la structure."""
    texte = _RE_COMMENTAIRE.sub("", texte)
    lignes = texte.splitlines()
    titre_doc, pile, courant, res, dans_code = "", [], [], [], False

    def vider():
        contenu = nettoyer_markdown("\n".join(courant))
        if contenu and contenu.strip("-—* \n"):
            res.append(([t for _, t in pile], contenu))

    for ligne in lignes:
        if ligne.strip().startswith("```"):
            dans_code = not dans_code
        m = None if dans_code else _RE_TITRE.match(ligne)
        if m:
            vider()
            courant = []
            niveau, titre = len(m.group(1)), nettoyer_markdown(m.group(2)).strip("* ")
            if niveau == 1 and not titre_doc:
                titre_doc = titre
                pile = []
                continue
            while pile and pile[-1][0] >= niveau:
                pile.pop()
            pile.append((niveau, titre))
        else:
            courant.append(ligne)
    vider()
    return titre_doc, res


def _version_module(dossier: Path) -> str:
    for p in (dossier / "module.json", dossier.parent / "module.json"):
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8")).get("version", "")
            except (OSError, json.JSONDecodeError):
                return ""
    return ""


def _module_depuis_chemin(rel: Path) -> tuple[str, Path | None]:
    parties = rel.parts
    if len(parties) >= 4 and parties[0] == "WerbSMSI" and parties[1] == "modules":
        return parties[3], Path(*parties[:4])
    return "", None


def extraire_markdown(racine_env: Path, motif: str, *, origine: str = "guide", module: str = "",
                      priorite: str = "P1", confiance: str = "interne") -> list[Section]:
    sections: list[Section] = []
    for f in sorted(glob.glob(str(racine_env / motif), recursive=True)):
        p = Path(f)
        if p.name.upper().startswith(("README", "LISEZMOI")) or p.name.startswith("_"):
            continue                                   # modèles et notes de travail : jamais indexés
        rel = p.relative_to(racine_env)
        mod, dossier_mod = _module_depuis_chemin(rel)
        mod = module or mod or "WerbSMSI"
        version = _version_module(racine_env / dossier_mod) if dossier_mod else ""
        entete, brut = entete_yaml(p.read_text(encoding="utf-8", errors="replace"))
        if origine == "fiche" and isinstance(entete.get("module"), str) and entete["module"]:
            mod = entete["module"]
        titre_doc, morceaux = decouper_markdown(brut)
        titre_doc = titre_doc or p.stem.replace("_", " ")
        for chemin, contenu in morceaux:
            ref = rel.parts[-2] if origine == "referentiel" else ""
            court = chemin[-1] if chemin else titre_doc
            sections.append(Section(
                source=rel.as_posix(), module=mod, titre_doc=titre_doc, chemin=chemin, texte=contenu,
                origine=origine, referentiel=ref, version=version, priorite=priorite, confiance=confiance,
                ancre=f"guide:{mod}/{p.name}#{slug(court)}",
                etiquette=_etiquette_guide(origine, mod, titre_doc, chemin)))
    return sections


def couper(texte: str, n: int = 50) -> str:
    """Coupe au dernier mot entier (avant un tiret long ou deux-points si possible), sans laisser de mot tronqué."""
    texte = re.split(r"\s[—–:]\s", texte, maxsplit=1)[0].strip()
    if len(texte) <= n:
        return texte
    return texte[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _etiquette_guide(origine: str, module: str, titre_doc: str, chemin: list[str]) -> str:
    sous = chemin[0] if chemin else ""
    num = re.match(r"^(\d+(?:\.\d+)*)[.)]?\s", sous)
    precision = f" §{num.group(1)}" if num else (f" › {couper(sous)}" if sous else "")
    nom = {"charte": "Charte WerbSMSI", "referentiel": f"WerbReferentiels › {couper(titre_doc)}"}.get(
        origine, f"Guide {module} › {couper(titre_doc)}")
    return f"[{nom}{precision}]"


# --------------------------------------------------------------------------- NIS2 (152 mesures)

def _objets_js(texte: str) -> dict:
    """Lit les constantes `const X = Object.freeze(<JSON>);` d'un fichier JS généré."""
    res = {}
    for m in re.finditer(r"^const (\w+) = Object\.freeze\((.*?)\);\s*$", texte, re.M | re.S):
        try:
            res[m.group(1)] = json.loads(m.group(2))
        except json.JSONDecodeError:
            continue
    return res


AVERTISSEMENTS: list[str] = []          # sources absentes ou lues en secours (affichées par l'indexeur)


def _lire_source(racine_env: Path, fichier: str, secours: str = "") -> tuple[str, str] | None:
    """Texte de `fichier`, sinon du fichier de secours (module publié dans WerbSMSI), sinon None avec avertissement."""
    for rel, note in ((fichier, ""), (secours, " (lue dans le module publié)")):
        if rel and (racine_env / rel).is_file():
            if note:
                AVERTISSEMENTS.append(f"{fichier} absent : {rel}{note}")
            return (racine_env / rel).read_text(encoding="utf-8"), rel
    AVERTISSEMENTS.append(f"source absente, ignorée : {fichier}")
    return None


def extraire_nis2(racine_env: Path, fichier: str, priorite: str = "P1", secours: str = "") -> list[Section]:
    lu = _lire_source(racine_env, fichier, secours)
    if lu is None:
        return []
    o = _objets_js(lu[0])
    ref, regles, themes = o.get("NIS2_REFERENTIEL", {}), o.get("NIS2_REGLES", []), o.get("NIS2_THEMES", [])
    version = ref.get("version", "")
    objectifs = {r["n"]: r for r in regles}
    rel = Path(fichier).as_posix()
    sections = []
    for r in regles:          # un passage par objectif de sécurité (règle)
        texte = r.get("description", "").strip()
        if texte:
            arts = ", ".join(r.get("articles") or [])
            portee = "réservé aux entités essentielles (EE)" if r.get("ee") else "entités importantes et essentielles"
            sections.append(Section(
                source=rel, module="WerbNIS2", titre_doc=ref.get("titre", "Référentiel NIS2"),
                chemin=[f"Objectif {r['n']} – {r['titre']}"],
                texte=f"Pilier : {r.get('pilier', '')}. Portée : {portee}. Articles : {arts}.\n\n{texte}",
                origine="mesure", referentiel="NIS2", mesure=f"Objectif {r['n']}", version=version,
                confiance="officielle", priorite=priorite, unite=True, ancre=f"nis2:objectif-{r['n']}",
                etiquette=f"[NIS2 objectif {r['n']}]"))
    for t in themes:          # un passage par moyen acceptable de conformité (152)
        obj = objectifs.get(t.get("regle"), {})
        for pt in t.get("points", []):
            cible = "EI et EE" if pt.get("ei") and pt.get("ee") else ("EE seulement" if pt.get("ee") else "EI seulement")
            sections.append(Section(
                source=rel, module="WerbNIS2", titre_doc=ref.get("titre", "Référentiel NIS2"),
                chemin=[f"Objectif {obj.get('n', '?')} – {obj.get('titre', '')}", f"Rubrique {t['code']} – {t['titre']}",
                        f"Mesure {pt['id']}"],
                texte=f"Mesure {pt['id']} (attendu : {cible}).\n\n{pt.get('texte', '').strip()}",
                origine="mesure", referentiel="NIS2", mesure=pt["id"], version=version, confiance="officielle",
                priorite=priorite, unite=True, ancre=f"nis2:{pt['id']}", etiquette=f"[NIS2 {pt['id']}]"))
    return sections


# --------------------------------------------------------------------------- IEC 62443-3-3

def extraire_iec62443(racine_env: Path, fichier: str, priorite: str = "P1", secours: str = "") -> list[Section]:
    lu = _lire_source(racine_env, fichier, secours)
    if lu is None:
        return []
    if lu[1].endswith(".html"):             # module publié : données dans `window.SEED={…}`
        m = re.search(r"window\.SEED\s*=\s*", lu[0])
        d = json.JSONDecoder().raw_decode(lu[0][m.end():])[0] if m else {}
    else:
        d = json.loads(lu[0])
    fr = d.get("fr", {})
    rel = Path(fichier).as_posix()
    res = []
    for e in d.get("referentiel", []):
        morceaux = [e.get("texte", "").strip()]
        if e.get("preuves"):
            morceaux.append(f"Preuves attendues : {e['preuves']}")
        if e.get("slmin"):
            morceaux.append(f"Niveau de sécurité minimal (SL) : {e['slmin']}.")
        if e.get("cr42"):
            morceaux.append(f"Exigence composant correspondante (62443-4-2) : {e['cr42']}.")
        res.append(Section(
            source=rel, module="WerbIEC62443", titre_doc="IEC 62443-3-3 – exigences de sécurité du système",
            chemin=[fr.get(str(e.get("fr")), f"FR{e.get('fr')}"), f"{e['id']} – {e.get('titre', '')}"],
            texte="\n\n".join(m for m in morceaux if m), origine="mesure", referentiel="IEC 62443-3-3",
            mesure=e["id"], confiance="interne", priorite=priorite, unite=True, ancre=f"iec62443:{e['id']}",
            etiquette=f"[IEC 62443-3-3 {e['id']}]",
            extra={"note": "reformulation WerbIEC62443, pas le texte de la norme"}))
    return res


# --------------------------------------------------------------------------- Exigences WerbCartoSI (EX-…)

def extraire_exigences_cartosi(racine_env: Path, fichier: str, priorite: str = "P1") -> list[Section]:
    lu = _lire_source(racine_env, fichier)
    if lu is None:
        return []
    d = json.loads(lu[0])
    ref = (d.get("referentiels") or {}).get("werbcartosi-ex") or {}
    rel = Path(fichier).as_posix()
    res = []
    for e in ref.get("exigences", []):
        res.append(Section(
            source=rel, module="WerbCartoSI", titre_doc=ref.get("nom", "Catégories d'exigence"),
            chemin=[f"{e['id']} – {e.get('libelle', '')}"],
            texte=f"Objectif : {e.get('objectif', '')}\n\nRepères : {e.get('reperes', '')}",
            origine="mesure", referentiel="WerbCartoSI", mesure=e["id"], priorite=priorite, unite=True,
            ancre=f"cartosi:{e['id']}", etiquette=f"[WerbCartoSI {e['id']}]"))
    return res


# --------------------------------------------------------------------------- Corpus complet

def extraire_corpus(cfg) -> list[Section]:
    corpus = cfg.section("corpus")
    racine_env = cfg.chemin(corpus.get("racine_env", ".."))
    sections: list[Section] = []
    for s in corpus.get("sources", []):
        t, prio = s["type"], s.get("priorite", "P1")
        if t == "markdown":
            sections += extraire_markdown(racine_env, s["motif"], origine=s.get("origine", "guide"),
                                          module=s.get("module", ""), priorite=prio)
        elif t == "nis2":
            sections += extraire_nis2(racine_env, s["fichier"], prio, s.get("secours", ""))
        elif t == "iec62443":
            sections += extraire_iec62443(racine_env, s["fichier"], prio, s.get("secours", ""))
        elif t == "exigences_cartosi":
            sections += extraire_exigences_cartosi(racine_env, s["fichier"], prio)
        else:
            raise ValueError(f"Type de source inconnu : {t}")
    # Fiches « comment faire » (§9.2), rédigées dans ce dépôt
    fiches = cfg.chemin(corpus.get("fiches", "corpus/fiches"))
    if fiches.is_dir():
        for sec in extraire_markdown(fiches, "*.md", origine="fiche", module="WerbSMSI.AI", priorite="P1"):
            sec.source = f"WerbSMSI_AI/corpus/fiches/{sec.source}"
            sec.etiquette = sec.etiquette.replace("[Guide WerbSMSI.AI ›", "[Fiche ›")
            sections.append(sec)
    return sections
