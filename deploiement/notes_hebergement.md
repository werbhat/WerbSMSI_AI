<!-- WerbSMSI.AI – Développé par @WerbHat -->
# Notes d'hébergement

> À compléter en phase 1 sur le matériel retenu (voir [docs/cadrage.md](../docs/cadrage.md) §2).

## Poste de développement (état actuel)

| Élément | Valeur |
|---|---|
| Machine | Poste Windows 11, processeur Intel, Intel Iris Xe (pas de GPU dédié), 32 Go |
| Moteur | Ollama 0.40.17 portable, sans bibliothèques CUDA, confiné dans `moteur/` |
| Écoute | `127.0.0.1:11435` (port distinct du port par défaut 11434) |
| Isolation | modèles dans `moteur/modeles`, profil dans `moteur/home` (USERPROFILE redirigé), aucun service ni installation Windows |
| Modèles | `qwen2.5:3b` (chat, développement seulement), `bge-m3` (embedding, dimension 1024) |
| Mesures | ≈ 15 tokens/s en génération ; lecture du prompt ≈ 100–175 tokens/s ; indexation complète ≈ 16 min (726 passages) |

Démarrer / arrêter : `python outils/moteur.py demarrer | arreter | etat`.

## Système IA cible

1. Socle : annexe E de la feuille de route (Linux, Docker, pare-feu sans sortie, USB enrôlées).
2. Charger les images depuis le kit : `docker load -i ollama-0.40.17.tar`, `docker load -i passerelle-0.1.0.tar`.
3. Copier `deploiement/docker-compose.yml`, créer `config/`, `donnees/`, `corpus/`, `espace/`, `modeles/`.
   Identité et certificats : `docker compose run --rm passerelle python outils/identite.py initialiser`
   (clé d'identité, autorité interne, certificat HTTPS dans `donnees/`) ; approuver `ac_werbsmsi_ai.crt` sur les postes
   et ranger la clé de l'autorité hors ligne.
4. Installer les modèles du kit dans `modeles/`, vérifier leurs empreintes avec `config/modeles.json`.
5. Dans `config/werbsmsi_ai.json` : `moteur.url = "http://moteur:11434"`, `passerelle.hote = "0.0.0.0"`,
   `passerelle.espace = "/espace"` ; `origines_autorisees = ["null"]` (portail ouvert en file://).
   et `moteur.hotes_autorises = ["moteur"]` : le moteur n'est pas sur 127.0.0.1 mais sur le réseau Docker
   interne ; tout autre hôte est refusé par la passerelle.
6. `docker compose up -d`, puis `GET https://<hôte>:8443/sante` et `/version` (empreintes, version du corpus).
7. Indexer : `docker compose run --rm passerelle python outils/indexer.py`.
8. Jeu d'évaluation sur le matériel réel : `python evaluation/evaluer.py` (cible : ≥ 80 % de réponses correctes et sourcées, premier mot < 5 s).

## Bac à sable d'extraction (à mettre en place)

Les PDF et documents bureautiques importés seront extraits dans un conteneur dédié, sans réseau
(`--network none`), sans privilèges (`--cap-drop ALL`, `--read-only`, utilisateur non root),
limité en temps et en mémoire, avec un seul fichier monté en lecture. D'ici là, ces formats
restent en quarantaine (contrôle « extraction en attente du bac à sable conteneur »).
