---
nom: demarrage-smsi
description: >
  Guide les premiers pas d'une démarche SMSI avec WerbSMSI : rôles à nommer,
  périmètre, espace du groupe et des sites, ordre conseillé des modules et
  gains rapides, d'après le guide « Démarrer avec WerbSMSI ».
version: 0.1.0
module: Portail
niveau: les deux
roles: [rssi, referent_site, administrateur, editeur, lecteur]
outils: []
ressources: []
declencheurs:
  - Portail/accueil
proprietaire: à désigner (RSSI groupe)
revue: 2026-11-28
---
# Démarrer une démarche SMSI avec WerbSMSI

## Objectif
Aider l'utilisateur à savoir par où commencer : qui nommer, quoi décider, quels
modules ouvrir et dans quel ordre, quels gains rapides engager.

## Étapes
1. Demander le contexte : nombre de sites, activités (informatique de gestion,
   systèmes industriels ou les deux), entité concernée ou non par NIS2.
2. Rappeler la condition de départ : un référent cyber nommé, avec du temps, et
   une décision écrite de la direction [Guide Portail › Démarrer avec WerbSMSI §4].
3. Phase 0 : créer l'espace du groupe et des sites dans le portail
   (Outils › Mise en place), appliquer les droits sur le drive, prévoir la
   sauvegarde de l'espace, déclarer les rôles dans WerbGouvernance.
4. Phase 1 : savoir ce qu'on a — WerbMap (réseaux, équipements, flux, liste des
   SI), WerbExploitation (sauvegardes, comptes, mises à jour), WerbPresta
   (prestataires et accès à distance), WerbCartoSI (schémas d'architecture).
5. Proposer les gains rapides : sauvegarde hors ligne testée, mots de passe par
   défaut changés, accès à distance protégés, séparation bureautique /
   industriel vérifiée, première sensibilisation.
6. Présenter la suite en une phrase par phase : risques (WerbEBIOS, WerbNIS2),
   règles et plan (WerbGouvernance, WerbPresta, WerbAcademie, WerbPCR), agir et
   vérifier, piloter et améliorer.
7. Terminer par trois actions concrètes pour la semaine, adaptées au contexte.

## Règles
- S'appuyer sur le guide « Démarrer avec WerbSMSI » et citer ses sections.
- Ne pas décider à la place de l'utilisateur : proposer un ordre, il choisit.
- L'assistant ne modifie rien : l'utilisateur agit lui-même dans les modules.
- Terminologie : « NIS2 », jamais « ReCyF ».

## Erreurs fréquentes à signaler
- Tout ouvrir en même temps : la feuille de route indique quoi ouvrir, et quand.
- Commencer par l'analyse de risques sans inventaire : sans inventaire fiable,
  pas d'analyse de risque crédible.
- Oublier de nommer un responsable par rôle : la démarche s'arrête au bout de
  trois mois.
