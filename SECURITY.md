# Sécurité — WerbSMSI.AI

> Version **0.1.0** — Développé par **@WerbHat**

## Modèle de sécurité

WerbSMSI.AI est un service local : un moteur LLM sur `127.0.0.1`, une passerelle HTTP (le
*harness*) qui seule lui parle, un index du corpus WerbSMSI. Le modèle est considéré comme
**non fiable** : toute règle est appliquée par du code déterministe, en dehors du modèle.

| Menace | Mesure |
|---|---|
| Fuite de données vers l'extérieur | Moteur en boucle locale (hôte refusé sinon) ; aucun lien, image ni HTML en sortie, filtrés aussi en flux ; aucun outil d'écriture ni d'envoi ; réseau Docker interne ; pare-feu sans sortie sur le système cible |
| Accès aux données d'un autre site | Ticket du socle vérifié, droits relus dans le fichier de comptes à chaque question ; passages filtrés par niveau d'accès ; paramètre `site` des outils restreint aux sites de l'utilisateur |
| Usurpation d'identité | Signature HMAC-SHA256 du ticket (comparaison à temps constant), groupe, expiration et compte actif contrôlés ; refus journalisés |
| Injection de prompt directe | Consigne versionnée, refus de divulgation ; la sécurité ne dépend pas de la consigne |
| Injection indirecte (corpus, documents, résultats d'outils) | Contenus encadrés et neutralisés comme données (aucune balise ne peut être fermée) ; détection des phrases visant le modèle et du texte caché à l'import ; aucune source ne déclenche un outil |
| Appel d'outil abusif | Liste blanche dans le code, outils inactifs avant la phase 4, validation stricte des paramètres (paramètre inconnu rejeté), limites d'appels, de délai et de taille, écriture refusée, journal d'audit |
| Skill piégée ou altérée | Texte seul ; empreinte SHA-256 du registre vérifiée à chaque chargement ; statut, rôles et niveau contrôlés ; outils déclarés qui restreignent la liste blanche ; outil d'écriture refusé à la publication |
| Document importé malveillant | Manifeste signé Ed25519 par un opérateur enrôlé, empreintes, rapport de station blanche obligatoire, type réel, formats interdits, extraction en processus isolé (`python -I`, délai), validation humaine, quarantaine |
| Modèle altéré | Empreintes des modèles du registre comparées au moteur au démarrage : service dégradé en cas d'écart |
| Altération du journal | Journal d'audit chaîné (SHA-256 de la ligne précédente), vérifié au démarrage et par `outils/journal.py verifier` |
| Fausse passerelle (programme écoutant à la même adresse) | `POST /identite` : défi signé ECDSA P-256 vérifié par le portail avec la clé déclarée par l'administrateur du groupe ; certificat HTTPS d'une autorité interne |
| Saturation | Questions par minute et par utilisateur, longueur maximale, taille de l'historique |
| Fuite de traces | Traces locales sans le texte des questions (empreinte seulement) tant que le journal des questions est désactivé |

## Limites connues

- Le ticket du socle est signé avec une clé lue dans le fichier de comptes : une personne qui lit ce fichier peut fabriquer un ticket (même limite que la charte, §5.11, P3). Protéger l'espace en lecture.
- Les PDF et documents bureautiques ne sont pas encore extraits : ils restent en quarantaine jusqu'au bac à sable conteneur.
- Le filtrage en sortie ne contrôle pas encore les identifiants hors périmètre (SI, actifs, sites) : il viendra avec les outils de la phase 4.
- Un petit modèle peut se tromper ou omettre les citations : les réponses restent à vérifier (mention affichée par le portail en phase 3).
- L'origine CORS `null` (portail en `file://`) est partagée par toute page locale ou bac à sable : elle ne donne accès qu'à `/sante`, `/version` et `/identite` (aucune donnée) ; `/question` exige un ticket valide.
- La clé d'identité et la clé de l'autorité interne sont en clair dans `donnees/` (droits du fichier restreints) : protéger le système IA ; ranger la clé de l'autorité hors ligne après l'installation.

## Composants tiers

| Composant | Version | Licence | Rôle |
|---|---|---|---|
| Ollama | 0.40.17 | MIT | moteur LLM (développement, système cible) |
| FastAPI / Starlette / Uvicorn | 0.162.7 / 1.10.0 / 0.54.0 | MIT / BSD-3 / BSD-3 | passerelle HTTP |
| Pydantic | 2.14.3 | MIT | validation des requêtes |
| httpx | 0.28.1 | BSD-3 | client du moteur |
| sqlite-vec | 0.1.9 | MIT / Apache-2.0 | recherche vectorielle |
| cryptography | 50.0.2 | Apache-2.0 / BSD | signature Ed25519 des lots |
| bge-m3 | — | MIT | modèle d'embedding |
| qwen2.5:3b | — | Qwen Research License | modèle de chat de développement (non retenu pour la production) |

## Signaler une vulnérabilité

Écrire au responsable du projet WerbSMSI (@WerbHat), sans publier le détail avant correction.
