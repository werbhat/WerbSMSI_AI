<!-- WerbSMSI.AI – Développé par @WerbHat -->
# WerbSMSI.AI

> Assistant IA local (on-premise) de WerbSMSI : répond aux questions sur la démarche SMSI, les modules et les référentiels, en citant ses sources, sans qu'aucune donnée ne quitte l'organisation.
> Version **0.3.0** (phases 0 à 4, kit d'installation, console de gestion) — Développé par **@WerbHat**

---

## Où en est le projet

| Phase (feuille de route §17) | État |
|---|---|
| 0 – Cadrage | Propositions rédigées : [docs/cadrage.md](docs/cadrage.md) (décisions à valider) |
| 1 – Preuve de concept hors portail | Indexation, recherche, questions en ligne de commande, évaluation : **fait** |
| 2 – Passerelle | Service HTTP + harness, sas d'import, registre des skills et des modèles : **fait** (hors bac à sable conteneur des PDF) |
| 3 – Intégration au portail | **Fait** : portail 1.25.0 (3a) puis socle 1.15.0 dans 16 modules (3b) ; IA éteinte par défaut |
| 4 – Outils en lecture seule | **Fait** (portail 1.26.0) : 7 outils exécutés dans le portail, sites hors droits masqués |
| Kit d'installation et console | **Fait** (0.3.0) : `install.cmd`, `start.cmd`, `stop.cmd`, `status.cmd`, **`console.cmd`** (console dans le navigateur) — [docs/installation.md](docs/installation.md) |

WerbSMSI.AI **lit** les dépôts WerbSMSI (guides, référentiels, charte) pour construire son index ; il n'y écrit jamais.

> **IA optionnelle** : WerbSMSI fonctionne complet et inchangé sans ce module. L'IA ne s'active que si
> le kit est installé **et** déclaré dans l'espace par l'équipe SMSI du groupe ; sinon, aucune fonction
> visible et aucune requête réseau. Règles : [docs/cadrage.md](docs/cadrage.md) §1.

---

## Principe

On n'entraîne pas de modèle : un modèle existant, exécuté localement, reçoit à chaque question les
passages pertinents du corpus WerbSMSI (**RAG**) et répond en les citant.

```
Question ─► reformulation ─► recherche hybride ─► reranker ─► prompt sous budget ─► modèle ─► filtrage ─► réponse sourcée
              (historique)    (identifiants +      (option)     (préfixe stable    (local)    (aucun lien,
                               mots-clés +                       en cache)                   ni HTML)
                               vecteurs, droits)
```

« **Le modèle propose, le harness décide** » : toute règle de sécurité (droits, outils, limites,
sortie) est appliquée par du code, jamais par une consigne au modèle.

---

## Contenu

```
WerbSMSI_AI/
├── config/                 werbsmsi_ai.json (configuration figée), modeles.json (registre),
│                           politique_import.json, sources.json (corpus externe)
├── sources/werbsmsi_ai/
│   ├── indexation/         extraction du corpus, découpage, en-têtes de contexte, index SQLite + JSON
│   ├── recherche/          recherche hybride (sqlite-vec + FTS5 + identifiants, fusion RRF), reranker
│   ├── contexte/           assemblage du prompt (préfixe stable, budget, données balisées), reformulation
│   ├── consignes/          consigne système versionnée
│   ├── securite/           ticket du socle, droits, harness (liste blanche, validation), limites,
│                           filtrage en sortie, journal d'audit chaîné
│   ├── outils/             schémas des outils au format MCP (tous inactifs avant la phase 4)
│   ├── sas/                manifeste signé, contrôles, extraction isolée, circuit d'import, corpus externe
│   ├── passerelle/         service HTTP (FastAPI) : /sante, /version, /question (SSE)
│   ├── assistant.py        parcours d'une question
│   ├── fabrique.py         construction et contrôles de démarrage (empreintes, index, journal)
│   ├── skills.py           registre et chargement des skills
│   └── trace.py            traces par étape (observabilité locale)
├── skills/                 skills (SKILL.md + tests.json) et registre.json
├── corpus/                 fiches « comment faire » (à rédiger) et corpus externe validé
├── evaluation/             questions.json (50), attaques.json (30), evaluer.py
├── outils/                 commandes : install, service, engine, indexer, demander, passerelle, identite,
│                           skills, modeles, sas, preparer_kit, journal
├── install.cmd / .sh     installation et mise en service (docs/installation.md)
├── console.cmd / .sh       console de gestion dans le navigateur (console.html) : état, démarrage/arrêt, installation…
├── start · stop · status (.cmd / .sh)   démarrage quotidien
├── deploiement/            Dockerfile, docker-compose.yml, notes d'hébergement
├── atelier/documentation/  supports finis (infographie d'architecture et de sécurité)
├── docs/                   installation.md (prérequis, installation, dépannage), cadrage.md (phase 0)
├── tests/                  tests automatiques (moteur simulé, sans modèle)
└── moteur/ donnees/ sas/   hors dépôt : Ollama portable et modèles, index et journaux, sas d'import
    config/local.json       hors dépôt : réglages de l'installation (espace, hôte)
```

---

## Installation

Le dépôt ne contient ni le moteur ni les modèles : l'installateur les récupère (origine officielle,
empreintes vérifiées) ou les prend sur un support préparé pour un poste sans Internet.
Prérequis, options, mode hors ligne, déclaration et dépannage : **[docs/installation.md](docs/installation.md)**.
**Console de gestion** : double-cliquer sur **`console.cmd`** ouvre [console.html](console.html) dans le navigateur (adresse locale fixe, mise en favori possible) : *État* (voyants en direct, Démarrer / Redémarrer / Arrêter), *Installation* (pas à pas, commandes prêtes à lancer ou à copier), *Déclaration* (clé publique à copier) et *Journaux et contenu*.

```text
(WerbSMSI et WerbSMSI_AI clonés côte à côte)
install.cmd --download-engine --download-models     # Linux : ./install.sh …
start.cmd                                                 # status.cmd, stop.cmd
```

Puis *⚙️ Administration › Assistant IA* dans le portail : coller la clé publique affichée, tester, enregistrer.

---

## Démarrage rapide (poste de développement)

```bash
python -m venv .venv                                         # une fois (ou install.cmd, qui le fait)
.venv/Scripts/python -m pip install -r requirements.txt     # Linux : .venv/bin/python

# Activer l'environnement du kit dans CHAQUE nouveau terminal : « python » désigne alors .venv
source .venv/Scripts/activate        # Git Bash   (Linux : source .venv/bin/activate)
# .venv\Scripts\activate.bat        # Invite de commandes
# .venv\Scripts\Activate.ps1        # PowerShell

python outils/engine.py start        # Ollama confiné dans moteur/, écoute 127.0.0.1:11435
python outils/indexer.py                # ≈ 16 min la première fois sur processeur, quelques secondes ensuite
python outils/demander.py --sources "Que demande la mesure NIS2 1.1-EI/EE ?"
python outils/demander.py --sans-rag "Qu'est-ce que NIS2 ?"   # comparaison : le modèle seul
python evaluation/evaluer.py --recherche                     # précision de la recherche (rapide)
python evaluation/evaluer.py                                 # jeu complet (≈ 20 min sur processeur)
python -m pytest tests                                       # tests automatiques
python outils/engine.py stop
```

Sans activation, préfixer chaque commande par `.venv/Scripts/python` au lieu de `python`.
Sans modèle : ajouter `--simule` à `indexer.py`, `demander.py` ou `evaluer.py`.

### Isolation de l'hôte

Le moteur est un binaire **portable** (`moteur/ollama-0.40.17/`, sans les bibliothèques CUDA) :
aucune installation, aucun service Windows. Les modèles sont rangés dans `moteur/modeles/`,
le profil Ollama dans `moteur/home/` (variables `OLLAMA_MODELS`, `USERPROFILE`, `HOME`
redirigées), l'écoute se fait sur `127.0.0.1:11435` seulement. Supprimer `moteur/` efface tout.

> Kit placé dans un dossier synchronisé (Synology Drive, OneDrive…) : exclure `moteur/` (≈ 3 Go de modèles)
> et `donnees/` de la synchronisation, sinon ils partent vers le serveur de fichiers.

---

## Passerelle

```bash
python outils/identite.py initialiser    # une fois : clé d'identité + autorité interne + certificat HTTPS (dans donnees/)
python outils/identite.py voir           # clé publique et empreinte à déclarer dans le portail
python outils/passerelle.py             # HTTPS sur 127.0.0.1:8443 ; config : passerelle.hote, port, espace, origines_autorisees
```

Le certificat de l'autorité interne (`donnees/certificats/ac_werbsmsi_ai.crt`) est à approuver sur chaque poste
(`certutil -user -addstore Root …`) ; sa clé se range hors ligne après l'installation. L'origine `null`
(portail ouvert en `file://`) est autorisée en CORS : toute question exige quand même un ticket valide.

| Point d'entrée | Rôle |
|---|---|
| `GET /sante` | `ok` / `degrade` (503) : moteur, index, alertes de démarrage |
| `GET /version` | modèles et empreintes, version du corpus, du prompt et des schémas d'outils, skills publiées, identité de la passerelle, version du contrat d'API |
| `POST /identite` | signe un défi du portail (ECDSA P-256) : le portail prouve qu'il parle à la passerelle déclarée (IA optionnelle, verrou 3) |
| `POST /question` | `{"question", "historique", "contexte_page", "skill", "site", "flux"}` → SSE (`etape`, `sources`, `texte`, `fin`, `erreur`) ou JSON |

**Authentification** : en-tête `Authorization: WerbTicket <ticket>`. Le ticket est celui que le
portail transmet aux modules (charte §5.11) : la passerelle le vérifie avec le fichier
`werbsmsi.comptes.json` de l'espace (`passerelle.espace`) et **relit les droits** à chaque question.
Le mode `"authentification": "aucune"` (essais) n'est accepté qu'en écoute locale et ne donne
accès qu'aux passages publics.

**Au démarrage**, la passerelle refuse de répondre (`/sante` 503) si : un modèle diffère de son
empreinte du registre, l'index a été construit avec un autre modèle d'embedding, le journal
d'audit est altéré, ou l'espace n'est pas configuré.

---

## Sources externes (clé USB)

```
Zone connectée                         Station blanche                 Système IA
outils/preparer_kit.py cles <op>       antivirus, type réel,           outils/sas.py importer <lot>   → quarantaine
outils/preparer_kit.py documents …  ─► rapport_station_blanche.json ─► outils/sas.py controler <lot>  → à valider
  (manifeste signé Ed25519)                                            outils/sas.py valider … --validateur … --confiance …
                                                                       outils/indexer.py
```

Un lot est rejeté **en entier** si la signature, une empreinte, un fichier ou le rapport de
station blanche ne correspond pas. Chaque fichier passe ensuite : type réel, formats interdits
(exécutables, macros, archives imbriquées, PDF avec JavaScript), mentions de classification,
données personnelles, texte caché, phrases visant le modèle. Une nouvelle version rend
l'ancienne **obsolète** (exclue des réponses) ; `retirer` désindexe une source sans effacer sa fiche.

---

## Skills, modèles, journal

```bash
python outils/skills.py lister | verifier | publier <nom> [--statut brouillon|relecture|tests|publiee|retiree]
python outils/modeles.py lister | inscrire <nom> <role> | activer <role> <nom> | retour <role>
python outils/journal.py verifier | refus | traces
```

---

## Versions

| Version | Date | Contenu |
|---|---|---|
| 0.1.0 | 2026-11 | Phases 0 à 2 : cadrage, preuve de concept, passerelle et harness, sas d'import, évaluation |
| 0.2.0 | 2026-11 | Phases 3 et 4 (côté passerelle), kit d'installation et de démarrage |
| 0.3.0 | 2026-11 | Console de gestion dans le navigateur, corpus lu depuis un simple clone de WerbSMSI |

Licence MIT — voir [LICENSE](LICENSE). Sécurité : [SECURITY.md](SECURITY.md).
