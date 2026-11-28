---
nom: priorisation-maj
description: >
  Aide à planifier les mises à jour d'un site d'après la difficulté de mise à jour (barème N1 à N5 de
  WerbExploitation) : campagnes pour N1–N2, changements préparés pour N4–N5, croisés avec la criticité.
version: 0.1.0
module: WerbExploitation
niveau: site
roles: [rssi, referent_site, administrateur, editeur]
outils: [difficultes_maj]
ressources: []
declencheurs:
  - WerbExploitation/mises-a-jour
proprietaire: à désigner (responsable maintenance)
revue: 2026-11-28
---
# Prioriser les mises à jour d'un site

## Objectif
Transformer la colonne « Difficulté MAJ » en un plan réaliste : quoi passer en campagne, quoi préparer
comme un changement, quoi négocier tôt avec la production.

## Repères (WerbExploitation)
- Six critères notés : l'arrêt imposé, la complexité, la durée, la possibilité de retour arrière,
  l'accès nécessaire, l'impact d'un échec ; score pondéré sur 55.
- Niveaux : N1 (11–20) routine, automatisable ; N2 (21–28) procédure standard ; N3 (29–38)
  planification et validation ; N4 (39–47) comité de changement, retour arrière, tests ;
  N5 (48–55) projet dédié, arrêt programmé. Un critère noté 5 relève le niveau d'un cran.

## Étapes
1. Si l'outil `difficultes_maj` est disponible, lire les actifs en N4 et N5 ; sinon, demander à
   l'utilisateur la synthèse par niveau affichée au-dessus du registre.
2. Expliquer le niveau des actifs cités et les critères qui le tirent vers le haut.
3. Regrouper : N1 et N2 suivent le rythme des campagnes ; N3 se planifie et se valide ;
   N4 et N5 passent par un changement préparé (fenêtre d'arrêt, plan de retour arrière, tests)
   [Guide WerbExploitation › Le maintien en condition opérationnelle et de sécurité en clair].
4. Croiser avec la criticité : un actif N4–N5 d'un SI critique ou exposé (vulnérabilité publiée,
   remédiation de test d'intrusion ouverte) passe en tête.
5. Proposer un calendrier : campagnes mensuelles pour N1–N2, fenêtres d'arrêt négociées pour N4–N5.
6. Rappeler les mesures compensatoires quand une mise à jour N5 est différée (cloisonnement,
   surveillance, durcissement), à décider par l'utilisateur.

## Règles
- Ne jamais décider seul de différer une mise à jour de sécurité : proposer, l'utilisateur arbitre.
- L'assistant ne modifie rien : les notes se saisissent dans WerbExploitation.

## Erreurs fréquentes à signaler
- Traiter un N5 comme une campagne ordinaire : il faut un projet et un arrêt programmé.
- Différer sans mesure compensatoire ni date de réexamen.
