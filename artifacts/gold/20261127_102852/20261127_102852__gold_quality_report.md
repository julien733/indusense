# Rapport qualité Gold — 20261127_102852

## Résultat

| Contrôle | Résultat |
| --- | ---: |
| Lignes | 134,280 |
| Colonnes | 87 |
| Machines uniques | 15 |
| Pannes confirmées indépendantes | 25 |
| Lignes positives | 600 |
| Lignes négatives mûres | 133,305 |
| Labels inconnus en fin de période | 375 |
| Lignes éligibles à un futur split | 133,815 |
| Lignes déjà affectées à une partition | 0 |

## Interprétation

Chaque panne produit 24 observations positives horaires. Cela ne transforme pas 25 événements en 600 pannes indépendantes : les futures évaluations devront compter les incidents uniques et les séquences d'alertes.

Le Gold reste non splitté, non encodé et non scalé. Les valeurs `TRAIN`, `VALIDATION` et `TEST` sont autorisées dans `split_assignment`, mais toutes les lignes portent encore `UNASSIGNED`.

## Contrôles contre les fuites

- Fenêtres de features strictement passées : `[t−6 h, t)`.
- Minimum de trois points pour calculer une statistique ; les six premières heures par machine sont inéligibles.
- Les interpolations rétrospectives Silver sont exclues.
- Les 25 dernières heures par machine ont un label inconnu.
- Les identifiants de panne future et le label sont interdits comme features.
- Les encodeurs, imputers appris et scalers ne seront ajustés qu'après le choix du train.

## Réserves métier

- Le retard de déclaration maximal d'une heure reste un postulat à confirmer.
- `pieces_produced` est interprété comme une charge ; un ratio supérieur à 1 indique une sur-utilisation potentielle.
- Le modèle est destiné aux 15 machines connues. Toute nouvelle machine impose un réentraînement.
- Le commentaire libre est exclu du Gold en raison de son risque de données personnelles.
