---
nom: declaration-si
description: >
  Guide la déclaration complète et cohérente d'un système d'information (SI) d'un site : fiche SI
  dans WerbMap (VLAN, D/I/C, RACI, priorités) et schémas d'architecture dans WerbCartoSI.
version: 0.1.0
module: WerbMap
niveau: site
roles: [rssi, referent_site, administrateur, editeur]
outils: [lister_si]
ressources: []
declencheurs:
  - WerbMap/liste-si
  - WerbCartoSI/registre
proprietaire: à désigner (responsable OT ou informatique)
revue: 2026-11-28
---
# Déclarer un système d'information

## Objectif
Obtenir une fiche SI complète dans WerbMap et au moins un schéma d'architecture approuvé dans
WerbCartoSI, pour répondre à la question d'un auditeur : quels SI, qui en répond, avec quoi ils communiquent.

## Étapes
1. Faire préciser le SI : nom, fonction (le service rendu), périmètre. Un SI est un ensemble d'actifs
   qui rend un service [Guide Portail › Démarrer avec WerbSMSI §2].
2. Si l'outil `lister_si` est disponible, vérifier que le SI n'existe pas déjà ; sinon, le demander.
3. Dans WerbMap, *Inventaires › Liste des SI* › **➕ Fiche SI** : nom, fonction, périmètre, VLAN du SI
   (choisis dans la Table IP VLAN).
4. Faire coter la disponibilité, l'intégrité et la confidentialité sur l'échelle de gravité d'EBIOS RM
   (1 Mineure à 4 Critique), avec le métier et non seulement l'informatique.
5. Remplir le RACI des tâches de gestion : un seul A et au moins un R par tâche.
6. Vérifier que les actifs du SI sont inventoriés avec leur TAG : les flux, les sauvegardes et les
   risques s'y rattachent par le TAG.
7. Dans WerbCartoSI, enregistrer le schéma qui montre ce SI (cartographie, zones et conduits), avec son
   propriétaire, sa date de revue et les exigences couvertes (par exemple EX-CARTO)
   [Guide WerbCartoSI › Tenir le registre des schémas d'architecture §3].
8. Récapituler ce qui manque encore (cotation, RACI, schéma) et proposer l'ordre de saisie.

## Règles
- L'assistant ne crée rien : l'utilisateur saisit dans WerbMap et WerbCartoSI.
- Les données reçues d'autres modules (risques EBIOS, sauvegardes, remédiations, schémas) ne se
  saisissent pas dans la fiche : elles arrivent par l'espace.
- Ne jamais demander de mot de passe : WerbSMSI n'en stocke aucun.

## Erreurs fréquentes à signaler
- Un SI sans propriétaire ni RACI : personne n'en répond.
- Une cotation D/I/C faite par l'informatique seule.
- Un schéma qui existe mais n'est ni approuvé ni revu : il ne prouve rien.
