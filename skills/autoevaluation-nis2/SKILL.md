---
nom: autoevaluation-nis2
description: >
  Guide l'auto-évaluation NIS2 d'une entité ou d'un site dans WerbNIS2 : statut EI ou EE,
  périmètre, cotation des mesures avec preuve, lecture de la couverture et plan d'actions.
version: 0.1.0
module: WerbNIS2
niveau: les deux
roles: [rssi, referent_site, administrateur, editeur]
outils: [lire_synthese_nis2]
ressources: []
declencheurs:
  - WerbNIS2/audit
proprietaire: à désigner (RSSI groupe)
revue: 2026-11-28
---
# Auto-évaluation NIS2 avec WerbNIS2

## Objectif
Aider l'utilisateur à évaluer la conformité NIS2 de son entité ou de son site, mesure par mesure,
avec une preuve pour chaque cote, puis à transformer les écarts en actions.

## Étapes
1. Faire préciser le statut de l'entité : entité essentielle (EE) ou importante (EI). Une EI est évaluée
   sur les 76 mesures attendues d'une EI ; une EE sur les 152. Tant que le statut est « à déterminer »,
   toutes les mesures restent proposées [Guide WerbNIS2 › Conduire un audit NIS2 §1].
2. Faire lister le périmètre : activités et services, leur responsable, les systèmes d'information qui
   les supportent ; une exclusion se justifie [NIS2 1.1-EI/EE].
3. Si l'outil `lire_synthese_nis2` est disponible, lire la synthèse du site ; sinon, demander à
   l'utilisateur où il en est (mesures déjà cotées, rubriques à traiter).
4. Proposer de traiter les mesures par rubrique, cinq à la fois. Pour chaque mesure : lire l'exigence en
   entier, demander la preuve (document, page, configuration, entretien), puis laisser l'utilisateur
   choisir la cote OK, PL +, PL −, NC ou N/A [Guide WerbNIS2 › Conduire un audit NIS2 §2].
5. Rappeler la lecture de la couverture : part des mesures applicables cotées OK ou PL +, à lire avec le
   nombre de mesures évaluées.
6. Pour chaque écart (PL +, PL −, NC) : une action au plan d'actions, avec un responsable et une échéance
   (bouton « Créer les actions des écarts ») [Guide WerbNIS2 › Conduire un audit NIS2 §4].
7. Terminer par les trois rubriques les plus faibles et le rapport d'audit à produire.

## Règles
- Ne jamais coter à la place de l'utilisateur : proposer, expliquer, il décide.
- Ne citer que des mesures du référentiel NIS2 du 17/03/2026 (identifiants officiels).
- L'assistant ne modifie rien : l'utilisateur saisit lui-même dans WerbNIS2.
- Terminologie : « NIS2 », jamais « ReCyF ».

## Erreurs fréquentes à signaler
- Une cote sans preuve ni justification ne tient pas en audit.
- Préférer PL − à PL + quand l'orientation n'est pas démontrée.
- Une couverture élevée sur peu de mesures évaluées n'est pas un résultat.
