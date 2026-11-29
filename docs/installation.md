<!-- WerbSMSI.AI – Développé par @WerbHat -->
# Installer et démarrer WerbSMSI.AI

> WerbSMSI fonctionne **complet sans ce kit**. Installer WerbSMSI.AI ajoute l'assistant IA au portail ;
> le retirer rend le portail exactement tel qu'il est sans IA (politique « IA optionnelle », [cadrage §1](cadrage.md)).

Le dépôt WerbSMSI_AI ne contient **ni le moteur, ni les modèles** (plusieurs gigaoctets). L'installateur
les récupère depuis leur origine officielle, ou depuis un support préparé ailleurs pour un poste sans
Internet. Tout ce qu'il installe reste **dans le dossier du kit** : pas de service Windows, pas
d'installation système, pas de droits d'administrateur. Supprimer le dossier efface tout.

---

> **Console de gestion** : double-cliquer sur `console.cmd` (Linux : `./console.sh`) ouvre [console.html](../console.html) dans le navigateur,
> à une adresse locale fixe (`http://127.0.0.1:8444/`, mise en favori possible). Quatre onglets :
> **État** (moteur, passerelle, espace, certificat, index, modèles ; boutons Démarrer, Redémarrer, Arrêter),
> **Installation** (scénario, commandes prêtes à lancer ou à copier, suivi des étapes), **Déclaration** (clé publique et empreinte à copier pour le portail),
> **Journaux et contenu** (journaux, audit, refus, questions sans réponse, skills, réindexation avec confirmation).
> Ouverte directement, sans `console.cmd`, la page ne fait que préparer les commandes à copier (sous PowerShell, elles commencent par `.\`).
>
> La console est la seule exception à « une page sans action » : elle n'écoute que sur 127.0.0.1, exige un jeton secret (`donnees/console.token`,
> échangé contre un cookie `HttpOnly`), n'exécute qu'une **liste fixe** d'actions (jamais une commande libre) et se ferme seule après 4 heures sans page ouverte.
> **L'arrêter n'arrête pas l'assistant** (la passerelle tourne en arrière-plan). Le changement de modèle reste en ligne de commande (`outils/modeles.py`),
> après évaluation. `deploy.cmd` reste un alias de `console.cmd`.

## 1. En bref

```text
git clone …/WerbSMSI.git                         ┐ les deux dépôts côte à côte,
git clone …/WerbSMSI_AI.git                      ┘ dans le même dossier parent

cd WerbSMSI_AI
install.cmd --download-engine --download-models      (Windows ; Linux : ./install.sh …)
start.cmd
```

Puis, dans le portail : *⚙️ Administration › Assistant IA* → coller la clé publique affichée par
l'installateur → **Tester la passerelle** → **Enregistrer la déclaration**.

| Lanceur (racine du kit) | Rôle |
|---|---|
| `install.cmd` / `install.sh` | Installation et mise en service, rejouable : ce qui est en place est seulement vérifié |
| `start.cmd` / `start.sh` | Démarre le moteur et la passerelle (arrière-plan), attend qu'elle soit prête |
| `stop.cmd` / `stop.sh` | Arrête la passerelle et le moteur |
| `status.cmd` / `status.sh` | Ce que verra le portail, et pourquoi |

Double-cliquer sur un `.cmd` laisse la fenêtre ouverte à la fin, pour lire le résultat (`--no-pause` pour l'éviter).

---

## 2. Prérequis

| Élément | Minimum | Conseillé | Remarque |
|---|---|---|---|
| Système | Windows 10/11 64 bits, ou Linux 64 bits | — | Linux en serveur : voir aussi `deploiement/` (conteneurs) |
| Python | 3.11, 64 bits | 3.13 | [python.org](https://www.python.org/downloads/) ; cocher « Add python.exe to PATH » |
| Mémoire | 8 Go | 16 Go et plus | modèle de développement qwen2.5:3b ; un modèle de production en demande davantage ([cadrage](cadrage.md)) |
| Disque | 6 Go libres | 20 Go | moteur ≈ 1 Go, modèles de développement ≈ 3 Go, index ≈ 30 Mo |
| Processeur graphique | aucun | — | fonctionne sur processeur seul (réponses plus lentes) |
| Ports locaux | 8443 et 11435 libres | — | passerelle HTTPS et moteur (127.0.0.1 seulement) |
| Navigateur | Microsoft Edge | — | celui du portail WerbSMSI |
| WerbSMSI | cloné **à côté** du kit | — | l'index est construit à partir de ses guides et référentiels (lecture seule). Un simple clone suffit : seul le contenu publié est lu (guides, référentiels, données NIS2 et IEC 62443 des modules), jamais les sources de développement |
| Espace WerbSMSI | dossier contenant `werbsmsi.comptes.json` | — | la passerelle y relit les comptes et les droits à chaque question |

L'installateur contrôle ces points lui-même (étape 1) et dit ce qui manque.

> **Dossier synchronisé** (SynologyDrive, OneDrive…) : exclure `moteur/` et `donnees/` de la synchronisation,
> sans quoi plusieurs gigaoctets partent vers le serveur de fichiers.

---

## 3. Ce que fait l'installateur

`install.cmd` enchaîne huit étapes. Chacune est **rejouable** ; en cas d'arrêt, corriger le point
signalé ✖ et relancer : les étapes faites ne sont pas refaites.

| Étape | Ce qui est fait | Où |
|---|---|---|
| 1. Prérequis | Python, mémoire, disque, ports, présence de WerbSMSI | — |
| 2. Environnement | environnement Python isolé, dépendances figées (`requirements.txt`) | `.venv/` |
| 3. Moteur | Ollama portable (archive officielle, empreinte SHA-256 vérifiée) | `moteur/ollama-<version>/` |
| 4. Modèles | modèles actifs du registre (`config/modeles.json`), **empreintes contrôlées** | `moteur/modeles/` |
| 5. Identité | clé d'identité de la passerelle, autorité interne, certificat HTTPS | `donnees/identite/`, `donnees/certificats/` |
| 6. Espace | dossier de l'espace WerbSMSI (question posée, ou `--space`) | `config/local.json` |
| 7. Index | index de la documentation (≈ 15 min sur processeur la première fois) | `donnees/index.sqlite` |
| 8. Certificat | approbation de l'autorité interne **sur ce poste**, après confirmation | magasin de certificats de l'utilisateur |

À la fin, il affiche la **clé publique et l'empreinte** à déclarer dans le portail.

### Options

| Option | Usage |
|---|---|
| `--check` | diagnostic seul : ne modifie rien |
| `--space <dossier>` | dossier de l'espace (sinon : question, avec les espaces de démonstration détectés) |
| `--download-engine` | télécharge Ollama (version qualifiée 0.40.17) depuis son dépôt officiel GitHub |
| `--engine-archive <fichier>` | archive Ollama déjà téléchargée (poste sans Internet) |
| `--download-models` | télécharge les modèles actifs depuis le registre officiel d'Ollama |
| `--models <dossier>` | copie les modèles d'un autre moteur (`blobs/` et `manifests/`) |
| `--packages <dossier>` | dépendances Python hors ligne |
| `--skip-index` | reporte la construction de l'index (`python outils/indexer.py` plus tard) |
| `--trust-certificate` | approuve l'autorité interne sans poser la question |
| `--non-interactive` | aucune question (scripts) |

Sans option `--download-…`, **l'installateur ne télécharge rien**.

### Réglages de l'installation : `config/local.json`

`config/werbsmsi_ai.json` est la configuration **figée** du produit (versionnée). Les réglages propres
à un poste ou à un serveur vont dans `config/local.json`, écrit par l'installateur, **jamais versionné**,
appliqué par-dessus. Exemple, serveur de l'îlot joint par les postes :

```json
{ "passerelle": { "espace": "\\\\serveur\\SMSI_GROUPE", "hote": "0.0.0.0" } }
```

---

## 4. Démarrer, arrêter, surveiller

```text
start.cmd                                   moteur + passerelle en arrière-plan ; attend /sante ; dit ce qui manque
status.cmd                                  moteur, passerelle, espace, certificat : ce que verra le portail
stop.cmd                                    tout arrêter (le portail affiche « Indisponible » et fonctionne normalement)

python outils/service.py foreground         passerelle au premier plan, journal à l'écran (Ctrl+C)
python outils/service.py restart            après un changement de configuration
python outils/service.py stop --keep-engine arrête la passerelle, laisse le moteur tourner
```

Journal de la passerelle : `donnees/journaux/passerelle.log`. Journal du moteur : `moteur/serve.log`.

**Démarrage automatique** (facultatif, Windows) : créer une tâche planifiée « À l'ouverture de session »
qui lance `start.cmd --no-pause` (pas d'attente d'une touche à la fin). Rien n'est installé d'office.

**Après une mise à jour de WerbSMSI** (nouveaux guides, référentiels) : `python outils/indexer.py`, puis
`python outils/service.py restart`.

---

## 5. Poste ou îlot sans Internet

Préparer sur un poste connecté, **avec la même version de Python** que la cible :

```text
pip download -r requirements.txt -d paquets              dépendances Python
(archive officielle) ollama-windows-amd64.zip             https://github.com/ollama/ollama/releases/tag/v0.40.17
moteur/modeles/                                           dossier de modèles d'un kit installé et vérifié
```

Faire passer le tout par le **sas d'import** (`outils/preparer_kit.py logiciels …`, station blanche, puis
`outils/sas.py` : voir le README, « Sources externes »), puis sur la cible :

```text
install.cmd --packages <dossier>\paquets --engine-archive <dossier>\ollama-windows-amd64.zip --models <dossier>\modeles
```

L'installateur contrôle l'empreinte de chaque modèle avec le registre : un modèle modifié est refusé.

---

## 6. Déclarer l'assistant dans le portail

Une fois par groupe, par un administrateur du groupe (guide du portail *L'assistant IA (optionnel)*) :

1. Lire la clé publique et l'empreinte : fin de l'installateur, ou `python outils/identite.py voir`.
2. *⚙️ Administration › Assistant IA* : coller la clé, vérifier que l'**empreinte calculée par le portail
   est identique**, choisir l'adresse (`https://127.0.0.1:8443` sur le poste même, `https://werbsmsi-ai.interne:8443`
   pour un serveur de l'îlot).
3. **Tester la passerelle**, puis **Enregistrer la déclaration** (`werbsmsi.ia.json` à la racine de l'espace).

Chaque **poste** qui utilise l'assistant doit approuver l'autorité interne (`ac_werbsmsi_ai.crt`) :
étape 8 de l'installateur sur le poste du système IA ; sur les autres postes,
`certutil -user -addstore Root ac_werbsmsi_ai.crt` (ou diffusion par stratégie de groupe).
**Seul le fichier `.crt`** se diffuse ; la clé de l'autorité (`ac_werbsmsi_ai.cle.pem`) se range hors ligne
après l'installation, et la clé d'identité (`donnees/identite/`) ne quitte jamais le système IA.

---

## 7. Dépannage : ce qu'affiche le portail

`status.cmd` donne la cause ; le tableau ci-dessous dit quoi faire.

| Le portail affiche | Cause probable | Que faire |
|---|---|---|
| (aucun bouton) | assistant non déclaré, désactivé, ou réservé à d'autres sites | normal sans IA ; sinon *Administration › Assistant IA* |
| 🤖 Indisponible — passerelle injoignable | passerelle arrêtée | `start.cmd` |
| 🤖 Indisponible — passerelle injoignable (alors que `status.cmd` dit « prête ») | autorité interne non approuvée sur **ce** poste : Edge refuse le HTTPS | `install.cmd` (étape 8) ou `certutil -user -addstore Root …`, puis fermer et rouvrir Edge |
| 🤖 Indisponible — état dégradé | passerelle démarrée mais refuse de répondre : espace non configuré, moteur arrêté, modèle ou index non conforme, journal altéré | `status.cmd` liste les alertes ; souvent `install.cmd` suffit |
| Panneau : « Session expirée : reconnectez-vous au portail » alors que tout est vert | La passerelle lit **un autre espace** que celui ouvert dans le portail (autre groupe, autre clé : elle ne peut pas valider le ticket) | Console › État : l'espace affiché doit être celui du portail ; sinon `install.cmd --space "<bon dossier>"` puis redémarrer (la session expire aussi après quelques heures : se reconnecter) |
| 🤖 Identité refusée | la clé déclarée n'est pas celle de cette passerelle (kit réinstallé, mauvais serveur) | comparer `python outils/identite.py voir` à la déclaration, et redéclarer si le kit a été réinstallé |
| Réponses très lentes | processeur seul, premier appel (chargement du modèle) | normal au premier appel ; voir les choix de matériel du [cadrage](cadrage.md) |

| Message de l'installateur | Que faire |
|---|---|
| `port 8443 déjà utilisé` | normal si WerbSMSI.AI tourne déjà (`status.cmd`) ; sinon libérer le port |
| `empreinte … ≠ registre` | le modèle téléchargé n'est pas celui qualifié ; ne l'inscrire qu'après évaluation (`evaluation/evaluer.py`, puis `outils/modeles.py inscrire`) |
| `dépôt WerbSMSI absent` | cloner WerbSMSI dans le même dossier parent que WerbSMSI_AI |
| `installation des dépendances en échec` | réseau ou proxy ; hors ligne : `--packages` (§5) |

---

## 8. Désinstaller

1. `stop.cmd`.
2. Dans le portail, décocher *Assistant activé* et enregistrer : le portail redevient tel qu'il est sans IA.
3. Retirer l'autorité interne des postes (PowerShell, magasin de l'utilisateur) :
   `Get-ChildItem Cert:\CurrentUser\Root | Where-Object Subject -like "*O=WerbSMSI.AI*" | Remove-Item`.
4. Supprimer le dossier `WerbSMSI_AI`.
