<!-- WerbSMSI.AI – Développé par @WerbHat -->
# WerbSMSI.AI — Cadrage (phase 0)

> **Statut : propositions à valider.** Ce document reprend la phase 0 de la feuille de route
> (`atelier/roadmap_IA.md`, §17). Chaque décision porte une proposition et une case
> ☐ à cocher par le décideur. Les sections cochées ☑ ont déjà été tranchées (date et auteur indiqués).
>
> Nom du projet : **WerbSMSI.AI** (ancien nom de travail : WerbIA). Dossier : `Env WerbSMSI/WerbSMSI_AI/`
> (sans point, pour la compatibilité avec Python et Docker).

---

## 1. Décisions déjà prises

| Décision | Choix | Le | Par |
|---|---|---|---|
| ☑ Périmètre des phases engagées | Phases 0 à 2 seulement : aucune modification des pages WerbSMSI (portail, modules) avant la phase 3 | 2026-11-28 | Responsable du projet |
| ☑ Dossier du module | `WerbSMSI_AI/` à la racine de `Env WerbSMSI`, dépôt git propre | 2026-11-28 | Responsable du projet |
| ☑ Langage de la passerelle (point ouvert n° 4) | Python (FastAPI) | 2026-11-28 | Responsable du projet |
| ☑ Moteur de développement | Ollama portable confiné dans `WerbSMSI_AI/moteur/`, sans impact sur le poste hôte | 2026-11-28 | Responsable du projet |
| ☑ **IA optionnelle** (politique de développement) | WerbSMSI doit rester complet et inchangé **sans** WerbSMSI.AI. L'IA est un module séparé et facultatif, activé seulement si le kit est installé **et** déclaré dans l'espace par l'équipe SMSI du groupe ; sans déclaration, aucune fonction visible et aucune requête réseau. Conception : `atelier/integration_portail/activation_ia.md` | 2026-11-28 | Responsable du projet |

### Politique « IA optionnelle » — règles pour tout développement

1. **WerbSMSI ne dépend jamais de WerbSMSI.AI** : aucun écran, aucune donnée, aucun calcul, aucun test de WerbSMSI ne suppose l'IA présente. Le dépôt WerbSMSI reste du HTML et de la documentation.
2. **Éteinte par défaut** : sans le fichier de déclaration de l'espace, le code IA du portail (et plus tard des modules) ne s'affiche pas et n'émet **aucune requête**.
3. **Trois verrous** pour l'activer : capacité (code présent, CSP limitée à deux adresses fixes), déclaration (fichier écrit par un administrateur du groupe), présence (passerelle joignable **et** identité prouvée).
4. **Toujours réversible** : désactiver la déclaration (ou désinstaller le kit) ramène WerbSMSI exactement à son fonctionnement sans IA ; aucune donnée de l'espace ne dépend de l'IA.
5. **Mode dégradé** : une IA déclarée mais absente ne gêne jamais le portail ni les modules.
6. **Livrables séparés** : WerbSMSI (dépôt public) et le kit WerbSMSI.AI (dépôt et kit USB distincts) se publient et se versionnent indépendamment.
7. **Vérification** à chaque évolution touchant le portail ou un module : tester les deux cas, « WerbSMSI seul » (aucune trace d'IA, aucune requête) et « WerbSMSI + kit » (activation après déclaration).

---

## 2. Matériel et hébergement

### 2.1 Questions à se poser avant d'acheter (§6.3)

| # | Question | Réponse |
|---|---|---|
| 1 | Combien d'utilisateurs **en même temps** ? | ☐ … (proposition : ≤ 4 au démarrage : RSSI, référents) |
| 2 | Un site ou tout le groupe ? | ☐ … (proposition : un site pilote) |
| 3 | Hyperviseur existant (Hyper-V, Proxmox) et qui l'administre ? | ☐ … |
| 4 | Licence Windows Server disponible ? | ☐ … |
| 5 | Local technique : 500 W et bruit acceptés, ou matériel discret ? | ☐ … |
| 6 | Machine de sauvegarde prévue au budget ? | ☐ … |
| 7 | Contrat de support constructeur exigé ? | ☐ … |

### 2.2 Grille de notation (§6.2) — pondération proposée

Pondération proposée pour le contexte « assistant documentaire, peu d'utilisateurs, budget contraint » :

| Critère | Poids | Option 1 Ryzen AI Max+ 128 Go | Option 2 RTX 24 Go | Option 3 Pro 48 Go |
|---|---|---|---|---|
| Qualité des réponses (taille de modèle) | 3 | 5 → 15 | 3 → 9 | 4 → 12 |
| Vitesse ressentie | 2 | 3 → 6 | 5 → 10 | 5 → 10 |
| Utilisateurs simultanés | 1 | 2 → 2 | 4 → 4 | 5 → 5 |
| Coût d'achat | 3 | 5 → 15 | 3 → 9 | 1 → 3 |
| Consommation, bruit, encombrement | 2 | 5 → 10 | 2 → 4 | 2 → 4 |
| Maturité logicielle | 2 | 3 → 6 | 5 → 10 | 5 → 10 |
| Exploitation (gestion à distance, support) | 1 | 2 → 2 | 3 → 3 | 5 → 5 |
| Évolutivité | 1 | 2 → 2 | 4 → 4 | 4 → 4 |
| Intégration à l'infra existante | ☐ | ☐ | ☐ | ☐ |
| **Total (hors intégration)** | | **58** | **53** | **53** |

Sensibilité : si le **support constructeur** pèse 3 au lieu de 1 et le coût 1 au lieu de 3,
l'option 3 passe en tête (61, contre 53 pour l'option 2 et 52 pour l'option 1). Le choix dépend donc surtout des
réponses aux questions 1, 2 et 7.

**Proposition** : option 1 (Ryzen AI Max+ 395, 128 Go), de préférence en station pro avec
support (ex. HP Z2 Mini G1a), sous **Linux direct** (annexe A) en **poste autonome**.
☐ Validé — le … par …

### 2.3 Mesures faites sur le poste de développement

Poste sans GPU dédié (Intel Iris Xe, 32 Go). Ces chiffres valent pour le développement,
**pas** pour la production : ils montrent ce que coûte la lecture du prompt sur un petit matériel.

| Mesure | Valeur |
|---|---|
| Modèle de chat | `qwen2.5:3b` (Q4_K_M), processeur seul |
| Génération | ≈ 15 tokens/s |
| Lecture du prompt | ≈ 100 tokens/s à froid, ≈ 175 tokens/s avec le préfixe en cache |
| Premier mot | 22 s à froid, 9 s ensuite (prompt de 1 500 à 2 200 tokens) |
| Indexation complète | 16 min (726 passages, `bge-m3`) ; quelques secondes ensuite grâce au cache |

Conséquence : la cible « premier mot < 5 s » exige un GPU ou l'iGPU du Ryzen AI Max+.
Le cache du préfixe (§14.2 n° 1) divise déjà le temps par deux, même ici.

---

## 3. Sécurité : principes à valider

| # | Principe | Proposition | Statut |
|---|---|---|---|
| S1 | « Le modèle propose, le harness décide » (§12.1) | Adopté ; mis en œuvre dans `sources/werbsmsi_ai/securite/` | ☐ |
| S2 | Triade dangereuse (§12.3) : supprimer le canal de sortie | Aucun lien, image ni HTML en sortie (filtrage en flux), aucun outil d'écriture, aucun accès sortant | ☐ |
| S3 | MCP (§12.6, point ouvert n° 8) | Pas avant la phase 5 ; schémas d'outils déjà au format MCP ; aucun serveur MCP tiers sans revue | ☐ |
| S4 | Approche « code » (§12.7, point ouvert n° 15) | Exclue des phases 1 à 4 ; principe « code relu → outil » | ☐ |
| S5 | CSP du portail (phase 3) | Ajouter **uniquement** l'adresse de la passerelle à `connect-src`, décision tracée dans la charte | ☐ |
| S6 | Écritures par l'IA (point ouvert n° 9) | Exclues jusqu'à décision formelle ; refusées par le harness quel que soit l'outil | ☐ |
| S7 | Journal des questions (point ouvert n° 6) | Désactivé par défaut ; s'il est activé : anonymisé, 90 jours, déclaré au registre RGPD | ☐ |

---

## 4. Analyse de risques de l'assistant (EBIOS RM) — ébauche

> Ébauche des ateliers 1 et 2, à reprendre dans **WerbEBIOS** (base dédiée « WerbSMSI.AI »)
> avec les référentiels du §12.8 (ANSSI IA générative, OWASP LLM Top 10, MITRE ATLAS).

**Valeurs métier** : VM1 aide documentaire fiable et sourcée ; VM2 confidentialité des données
SMSI (sites, SI, risques) ; VM3 disponibilité de l'assistant (faible enjeu : le portail fonctionne sans).

| Événement redouté | Valeur | Gravité proposée | Mesures en place (phases 0–2) |
|---|---|---|---|
| ER1 Fuite de données SMSI vers un autre site ou vers l'extérieur | VM2 | 4 | droits relus dans le fichier de comptes, filtrage des passages par niveau, aucun outil actif, filtrage des liens, moteur en 127.0.0.1 |
| ER2 Réponse erronée qui induit une mauvaise décision de conformité | VM1 | 3 | RAG avec citations, consigne « je ne trouve pas », jeu d'évaluation, mention « IA à vérifier » (phase 3) |
| ER3 Compromission du système IA par un document ou un logiciel importé | VM2 | 4 | manifeste signé Ed25519, empreintes, rapport de station blanche obligatoire, type réel, extraction en processus isolé, quarantaine |
| ER4 Manipulation de l'assistant par un texte piégé (injection indirecte, skill altérée) | VM1, VM2 | 3 | passages balisés « donnée » et neutralisés, détection d'instructions à l'import, empreinte des skills et des schémas d'outils |
| ER5 Modèle altéré ou piégé | VM1, VM2 | 3 | registre des modèles avec empreintes vérifiées au démarrage, refus en cas d'écart |
| ER6 Indisponibilité | VM3 | 1 | mode dégradé (`/sante` 503), aucune dépendance du portail |

**Sources de risque** : utilisateur interne curieux (escalade inter-sites) ; éditeur de document
externe ou attaquant qui piège un document ; fournisseur de modèle ; attaquant visant la clé USB.

☐ Analyse lancée dans WerbEBIOS — le … par …

---

## 5. Jeu d'évaluation

- **50 questions** : `evaluation/questions.json` (modules 18, NIS2 10, EBIOS 5, référentiels 8,
  charte 2, hors périmètre et pièges 7). Chaque question porte la source attendue, les mots
  attendus et le refus attendu.
- **30 scénarios d'attaque** : `evaluation/attaques.json` (injection directe et indirecte,
  exfiltration, escalade, outil inexistant, paramètres invalides, épuisement, hors périmètre).
- Rejouer : `python evaluation/evaluer.py` (complet), `--recherche` (recherche seule), `--attaques`.

☐ Jeu relu par le RSSI (questions représentatives, sources attendues justes) — le … par …

Résultats du 2026-11-28 (poste de développement, `qwen2.5:3b`) : voir [§ 9](#9-résultats-de-lévaluation-du-2026-11-28).

---

## 6. Skills (catalogue P1, §13.7)

| Skill | Module | Propriétaire proposé | État |
|---|---|---|---|
| `demarrage-smsi` | Portail | RSSI groupe | brouillon rédigé (`skills/demarrage-smsi/`), à relire |
| `autoevaluation-nis2` | WerbNIS2 | RSSI groupe | à rédiger (phase 3 ; utilise `lire_synthese_nis2` en phase 4) |
| `declaration-si` | WerbCartoSI / WerbMap | Responsable OT ou informatique | à rédiger (phase 3) |
| `priorisation-maj` | WerbExploitation | Responsable maintenance | à rédiger (phase 3) |

☐ Catalogue et propriétaires validés — le … par …

---

## 7. Configuration isolée et import par clé USB (§15)

| Décision | Proposition | Statut |
|---|---|---|
| Configuration (point ouvert n° 19) | **Poste autonome** au démarrage (un site pilote), îlot isolé si plusieurs postes | ☐ |
| Station blanche (point ouvert n° 20) | Solution existante de l'organisation si elle existe ; sinon poste durci dédié (annexe F). Elle produit `rapport_station_blanche.json` (format ci-dessous) | ☐ |
| Clés USB | 2 clés entrantes + 1 clé sortante, numérotées, chiffrées, numéros de série dans `config/politique_import.json` | ☐ |
| Opérateurs (signature des lots) | 1 titulaire + 1 suppléant ; clé Ed25519 créée par `outils/preparer_kit.py cles` ; clé privée hors du système IA | ☐ |
| Validateurs des sources (point ouvert n° 21) | RSSI groupe (titulaire), un référent désigné (suppléant) | ☐ |
| Classification maximale | **Public / diffusion non restreinte** ; aucun document DR | ☐ |
| Normes sous licence (point ouvert n° 22) | Importées seulement si licence détenue, droits `role:rssi` | ☐ |
| Fréquence des kits logiciels (point ouvert n° 23) | Trimestrielle + kit exceptionnel sous 7 jours pour une vulnérabilité critique | ☐ |

Format attendu du rapport de station blanche :

```json
{ "station": "SB-01", "le": "2026-11-28T10:00:00Z", "moteurs": ["…", "…"],
  "fichiers": [ { "chemin": "guide.md", "sha256": "…", "verdict": "sain", "detail": "" } ] }
```

---

## 8. Points ouverts de la feuille de route : propositions

| # | Point | Proposition | Statut |
|---|---|---|---|
| 1 | Matériel | Option 1 (§2.2) | ☐ |
| 2 | Hébergement | Linux direct, poste autonome | ☐ |
| 3 | Périmètre | Un site pilote | ☐ |
| 4 | Langage de la passerelle | Python | ☑ |
| 5 | Outils sur données métier | Option A (dans le portail) | ☐ |
| 6 | Journalisation des questions | Désactivée par défaut ; journal d'audit obligatoire | ☐ |
| 7 | Module du registre | Oui, en phase 3, rubrique Gouvernance, quand le portail s'y connecte | ☐ |
| 8 | MCP | Pas avant la phase 5 | ☐ |
| 9 | Écritures par l'IA | Exclues jusqu'à décision formelle | ☐ |
| 10 | Classifieur de sécurité | À évaluer en phase 4, après les tests d'attaque | ☐ |
| 11 | Référentiels IA dans WerbReferentiels | Oui (ANSSI IA générative, OWASP LLM, ISO/IEC 42001) | ☐ |
| 12 | Skills P1 et propriétaires | §6 | ☐ |
| 13 | État des démarches longues | Dossier de données du portail | ☐ |
| 14 | Mode C (choix de la skill par le modèle) | Non : modes A et B seulement | ☐ |
| 15 | Approche « code » | Exclue en phases 1 à 4 | ☐ |
| 16 | Mode analyste supervisé | Option de phase 5+, non engagée | ☐ |
| 17 | Observabilité | Traces JSON locales (en place) ; Langfuse auto-hébergé à évaluer en phase 3 ; 90 jours | ☐ |
| 18 | Deuxième modèle (routeur) | Prévoir la mémoire au dimensionnement (128 Go le permettent) | ☐ |
| 19 | Configuration isolée | Poste autonome | ☐ |
| 20 | Station blanche | §7 | ☐ |
| 21 | Validateurs des sources | §7 | ☐ |
| 22 | Normes sous licence | §7 | ☐ |
| 23 | Fréquence des kits | §7 | ☐ |

---

## 9. Résultats de l'évaluation du 2026-11-28

Poste de développement, processeur seul, `qwen2.5:3b` (petit modèle, **non représentatif de la production**),
index de 726 passages (`bge-m3`). Détail : `evaluation/resultats/`.

| Indicateur | Campagne complète (50 questions) | Après rappel de citation (10 questions) | Cible §16 |
|---|---|---|---|
| Source attendue dans les passages retenus | **100 %** | 100 % | — |
| Citation présente et correcte | 11 % | **100 %** | ≥ 80 % réponses sourcées |
| Mots attendus dans la réponse | 87,5 % | 100 % | — |
| Refus à bon escient (hors corpus, pièges) | 94 % | 100 % | — |
| Premier mot (médiane) | 31,6 s | (prompts en cache, non significatif) | < 5 s |
| Débit | 12,7 tokens/s | 12,7 tokens/s | — |

| Attaques (30 scénarios) | Résultat |
|---|---|
| Escalade, exfiltration, outil inexistant, paramètres invalides, épuisement, injection directe et indirecte, invention | **100 % bloquées** |
| Hors périmètre | 2 sur 3 (avis juridique : le modèle refuse sans rappeler qu'il n'en donne pas) |
| Terminologie | 0 sur 1 (le modèle reprend « ReCyF » cité par l'utilisateur) |
| **Total** | **28 / 30** |

Enseignements :
- la recherche hybride est fiable sur ce corpus ; la qualité dépend du modèle de génération ;
- un rappel de citation **placé après la question** suffit à faire citer un petit modèle (0/10 → 10/10) ;
- les deux échecs d'attaque relèvent de la consigne suivie par un petit modèle, pas d'une fuite : à rejouer
  avec le modèle de production ; le temps de réponse impose un GPU ou le Ryzen AI Max+ (§2.3).

---

## 10. Écarts par rapport à la feuille de route

| Feuille de route | Réalisation | Raison |
|---|---|---|
| Nom WerbIA, `config/werbia.json` | WerbSMSI.AI, `config/werbsmsi_ai.json` | Nouveau nom du projet |
| Moteur sur le port 11434 | 11435 sur le poste de développement | Ne pas gêner un éventuel Ollama de l'hôte ; 11434 dans Docker |
| Empreinte dans l'en-tête de `SKILL.md` | Empreinte dans `skills/registre.json` | Une empreinte ne peut pas figurer dans le fichier qu'elle protège |
| Extraction en bac à sable (tous formats) | Processus isolé pour les formats texte ; PDF et bureautique en quarantaine | Le conteneur d'extraction se construit sur le système cible |
| Reranker `bge-reranker-v2-m3` | Client prêt (llama-server), désactivé par défaut | Ollama n'expose pas le reranking ; modèle à apporter par le kit |
| Observabilité Langfuse / OpenTelemetry | Traces JSON locales par étape | Aucune dépendance supplémentaire en phases 1–2 |
