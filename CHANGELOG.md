# Changelog — WerbSMSI.AI

Toutes les évolutions notables de WerbSMSI.AI sont consignées ici.
Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/), numérotation [SemVer](https://semver.org/lang/fr/).

## [0.3.0] — 2026-11

Console de gestion dans le navigateur, et kit utilisable depuis un simple clone de WerbSMSI.

### Console de gestion
- `console.cmd` / `console.sh` + `outils/console.py` + `console.html` : console locale à quatre onglets — **État** (voyants en direct : kit, moteur, passerelle, espace, certificat, index, alertes, modèles et empreintes ; Démarrer, Redémarrer, Arrêter), **Installation** (assistant de déploiement : scénario, commandes générées, boutons ▶ Lancer, suivi des étapes), **Déclaration** (clé publique et empreinte à copier), **Journaux et contenu** (journaux de la passerelle et du moteur, vérification de l'audit, refus, questions sans réponse, skills, réindexation). `deploy.cmd` / `deploy.sh` restent des alias.
- Borné : 127.0.0.1 seulement, **port fixe 8444** et **jeton enregistré** (`donnees/console.token`, jamais dans l'URL ni dans la page) échangé contre un cookie `HttpOnly` / `SameSite=Strict` ; contrôle de l'hôte, de l'origine et d'un en-tête personnalisé ; liste fixe d'actions, paramètres validés, aucun shell, une action à la fois ; **réindexation : confirmation exigée côté serveur** ; changement de modèle hors console ; journaux en liste blanche, lignes tronquées ; arrêt après 4 h sans page. Arrêter la console n'arrête pas la passerelle. Si une console tourne déjà, `console.cmd` rouvre simplement la page.
- Page ouverte seule : mode copie (aucune requête réseau). Commandes Windows préfixées `.\` (PowerShell).
- `deploy.cmd` / `deploy.sh` + `outils/deploy_ui.py` : lanceur local de l'assistant de déploiement. Les boutons ▶ Lancer de la page exécutent les actions du kit (vérifier, installer, démarrer, arrêter, état, clé publique, réindexer) et affichent le résultat en direct ; l'étape est cochée si l'action réussit. Borné : 127.0.0.1 seulement, port aléatoire, jeton secret, contrôle de l'hôte et de l'origine, liste fixe d'actions, paramètres validés, aucun shell, une action à la fois, arrêt après 30 min d'inactivité. Page ouverte seule : mode copie. Commandes Windows préfixées `.\` (PowerShell).
- `deploiement.html` : assistant de déploiement autonome (hors ligne, aucune requête réseau, CSP stricte) — scénario (poste ou serveur de l'îlot, connecté ou isolé, Windows ou Linux), commandes générées avec les chemins saisis et bouton Copier, ouverture réseau de l'îlot (écoute, DNS, pare-feu), certificats des postes, déclaration, vérification, exploitation, retrait ; suivi des étapes mémorisé dans le navigateur. Test de cohérence avec les options des scripts.
- Corpus : le kit ne lit que le contenu **publié** de WerbSMSI (guides, référentiels, et les données NIS2 et IEC 62443 contenues dans `modules/conformite/*/application/*.html`), jamais les sources de développement ni `charte/`. Un simple clone de WerbSMSI suffit ; le corpus est identique sur le poste de développement. Une source absente est ignorée avec un avertissement. L'installateur ne cherche plus `charte/` pour reconnaître WerbSMSI.

## [0.2.0] — 2026-11

Kit exportable par le dépôt git : le dépôt ne contient ni moteur ni modèles ; des scripts les installent et mettent l'assistant en service.

### Kit d'installation
- `outils/install.py` (`install.cmd`, `install.sh`) : huit étapes rejouables — prérequis, environnement Python, moteur Ollama portable (archive officielle, SHA-256 vérifié), modèles (empreintes contrôlées avec le registre), identité et certificats, espace WerbSMSI, index, approbation de l'autorité interne sur le poste (après confirmation). `--check` : diagnostic seul. Hors ligne : `--packages`, `--engine-archive`, `--models`. Aucun téléchargement sans `--download-…`.
- `outils/service.py` (`start.cmd`, `stop.cmd`, `status.cmd` et équivalents `.sh`) : moteur et passerelle en arrière-plan, attente de `/sante`, diagnostic de ce que verra le portail (passerelle arrêtée, certificat refusé, mode dégradé et ses alertes, autorité non approuvée).
- `config/local.json` (hors dépôt) : réglages de l'installation (espace, hôte), fusionnés par-dessus la configuration figée.
- `outils/engine.py` : pilote du moteur, passé de l'atelier aux outils du kit (`atelier/outils_dev/moteur.py` le relaie).
- `docs/installation.md` : prérequis, installation connectée et hors ligne, démarrage, déclaration dans le portail, dépannage, désinstallation.
- Tests : `tests/test_installation.py` (réglage local, extraction protégée contre la sortie du dossier, empreinte du certificat, santé, lanceurs).

### Phases 3 et 4 (côté passerelle)
- `/identite` (défi signé ECDSA P-256), CORS `null`, outils exécutés par le portail (`/resultat_outil`), masquage des sites hors droits : voir `atelier/integration_portail/`.

## [0.1.0] — 2026-11

Première version : phases 0 à 2 de la feuille de route (`atelier/roadmap_IA.md`). Aucune page WerbSMSI n'est modifiée.

### Phase 0 — Cadrage
- `docs/cadrage.md` : décisions prises, questions avant achat, grille de notation pondérée (option 1 proposée), principes de sécurité à valider, ébauche EBIOS RM de l'assistant, catalogue des skills P1, configuration isolée et import USB, propositions sur les 23 points ouverts, écarts par rapport à la feuille de route.
- Jeu d'évaluation : 50 questions (`evaluation/questions.json`) et 30 scénarios d'attaque (`evaluation/attaques.json`).

### Phase 1 — Preuve de concept
- Extraction du corpus interne en lecture seule : guides des modules publiés et du portail, pages WerbReferentiels, 152 mesures et 20 objectifs NIS2 (texte intégral), 100 exigences IEC 62443-3-3, catégories EX de WerbCartoSI, charte.
- Découpage 300–800 mots sur la structure, chevauchement 12 %, une mesure = un passage, doublons supprimés ; en-têtes de contexte avant embedding.
- Index `index.json` (phase 1) et `index.sqlite` (sqlite-vec + FTS5) ; version du corpus et modèle d'embedding dans l'index ; cache des embeddings.
- `outils/demander.py` : question en ligne de commande, sources et temps ; `--sans-rag` pour comparer.
- Moteur Ollama 0.40.17 portable confiné dans `moteur/` (modèles, profil, écoute 127.0.0.1:11435) ; `atelier/outils_dev/moteur.py`.
- `evaluation/evaluer.py` : précision de la recherche, citations, mots attendus, refus, temps ; attaques ; comparaison à une référence.

### Phase 2 — Passerelle et harness
- Passerelle FastAPI : `/sante`, `/version`, `/question` (SSE ou JSON), en-têtes de sécurité, HTTPS si certificat, refus d'écoute réseau sans TLS.
- Authentification par le ticket du socle (HMAC-SHA256, groupe, expiration, compte actif, droits relus dans `werbsmsi.comptes.json`), comparaison à temps constant.
- Harness : liste blanche d'outils définie dans le code, validation stricte des paramètres, droits de l'utilisateur (site restreint), limites (appels, délai, taille), écriture refusée, résultats balisés comme données, journal d'audit chaîné par empreintes.
- Schémas des 7 outils de la phase 4 au format MCP, inactifs, empreinte exposée.
- Recherche hybride : identifiants de mesure, mots-clés, vecteurs, fusion RRF, filtrage par droits ; reranker llama-server (désactivé par défaut).
- Prompt : préfixe stable (cache KV), budget de contexte, passages neutralisés, reformulation contrainte par schéma JSON.
- Filtrage en sortie, y compris en flux : liens, images, HTML, adresses d'exfiltration.
- Limite de questions par minute et par utilisateur.
- Contrôles de démarrage : empreintes des modèles, modèle de l'index, intégrité du journal, empreinte des schémas d'outils.
- Registre des modèles avec retour arrière (`outils/modeles.py`).
- Registre des skills : en-tête, empreinte, statut, rôles, outils déclarés (jamais d'écriture) ; première skill `demarrage-smsi` (brouillon).
- Sas d'import : `outils/preparer_kit.py` (clés Ed25519, manifeste signé), `outils/sas.py` (quarantaine, contrôles, extraction en processus isolé, validation humaine, fiches de source, niveaux de confiance, obsolescence, retrait, intégrité).
- Traces par étape (`donnees/traces/`), `outils/journal.py`.
- Organisation : `atelier/` (feuille de route, intégration portail, outils de dev, documentation et ses scripts), jamais déployé ; infographie d'architecture et de sécurité (A3).
- Déploiement : `deploiement/Dockerfile`, `docker-compose.yml` (moteur sur réseau interne, passerelle seule exposée), notes d'hébergement.

### Préparation de l'IA optionnelle (verrou 3, sans toucher au portail)
- Politique « IA optionnelle » adoptée : WerbSMSI complet sans WerbSMSI.AI ; activation par trois verrous (capacité, déclaration dans l'espace, présence et identité) — `docs/cadrage.md` §1, `atelier/integration_portail/activation_ia.md`.
- Identité de la passerelle : clé ECDSA P-256 par installation, `POST /identite` (défi signé, format P1363 lu par WebCrypto, séparation de domaine), clé publique JWK et empreinte RFC 7638 dans `/version`, version du contrat d'API.
- Certificat TLS interne : autorité propre à l'installation et certificat HTTPS (127.0.0.1, localhost, werbsmsi-ai.interne) ; `outils/identite.py initialiser | voir | verifier`.
- CORS : origine `null` autorisée par défaut (portail en `file://`) ; les autres origines restent refusées.
- Essai réel dans Edge depuis une page `file://` : TLS, CORS, vérification WebCrypto de la signature, refus d'une autre clé, CSP.

### Phase 3 — Intégration dans WerbSMSI (appliquée le 2026-11-28)
- Passerelle : `POST /retour`, `GET /suggestions`, arrêt de la génération, proposition de skill (mode B), mention IA et contrat d'API dans `fin`, rappel de citation après la question, `outils/manques.py`, référence d'évaluation ; skills P1 en brouillon (`autoevaluation-nis2`, `declaration-si`, `priorisation-maj`).
- WerbSMSI : portail 1.25.0 (panneau, administration, charte §1 et §5.12) ; socle 1.15.0 (`WerbSocle.ia`) publié dans 16 modules ; préparation et outils dans `atelier/integration_portail/` et `atelier/outils_dev/` (`kit_essai.py`, `deployer_3b.py`).

### Développement
- 53 tests automatiques (`tests/`), moteur simulé : aucun modèle requis.
- Dépendances figées dans `requirements.txt` (versions publiées avant le 14/11/2026).
