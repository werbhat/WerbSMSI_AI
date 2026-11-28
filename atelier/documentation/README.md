<!-- WerbSMSI.AI – Développé par @WerbHat -->
# Documentation de WerbSMSI.AI

Supports finis, produits par les scripts de l'atelier de construction (non publié) : ne pas les
modifier à la main.

| Support | Pour qui | Contenu | État |
|---|---|---|---|
| [Infographie « les briques, la sécurité et leur interaction »](infographie_architecture/Infographie_architecture_WerbSMSI_AI.pdf) (A3 paysage ; [image](infographie_architecture/Infographie_architecture_WerbSMSI_AI.png)) | Tous : direction, RSSI, équipe technique, auditeur | Construction de l'index, entrée d'une source par clé USB, parcours d'une question avec en regard le script de sécurité de chaque étape, contrôles de démarrage, triade dangereuse, emplacement des fichiers, évaluation, menaces et scripts qui les bloquent | ✔ v0.1.0 |
| [Affiche « WerbSMSI.AI arrive »](infographie_promotion/Affiche_WerbSMSI_AI.pdf) (A3 portrait ; [image](infographie_promotion/Affiche_WerbSMSI_AI.png)) | Utilisateurs, direction, communication interne | Promotion de l'arrivée de l'assistant : quatre promesses (local, sourcé, droits respectés, optionnel), ce qu'il sait faire, chiffres clés, principe de sécurité, mise en service en trois temps | ✔ v0.2.0 |

## Plan de la documentation complète

| Support prévu | Pour qui | Contenu |
|---|---|---|
| Guide d'architecture | Équipe technique | Chaque brique (script par script), ses entrées et sorties, la configuration figée, les formats (index, manifeste, registres, traces) |
| Guide de sécurité | RSSI, auditeur | Modèle de menace, mesures du harness (§12.4) avec le code qui les applique, résultats des tests d'attaque, limites connues, correspondance ANSSI IA générative / OWASP LLM Top 10 |
| Guide d'exploitation | Administrateur du système IA | Installation (annexes A à F), démarrage, indexation, sauvegarde, supervision, changement et retour arrière de modèle, lecture des journaux |
| Procédure d'import par clé USB | Opérateurs, validateurs | Pas à pas zone connectée → station blanche → sas → validation, avec captures des commandes et cas de rejet |
| Guide de rédaction des skills et fiches | RSSI, experts métier | Format, règles de rédaction, cycle de vie, tests |
| Rapport d'évaluation | Direction, comité | Résultats du jeu d'évaluation et des attaques, par modèle et par matériel |
| Présentation au comité | Direction | Décisions de phase 0 à prendre (d'après `docs/cadrage.md`) |
