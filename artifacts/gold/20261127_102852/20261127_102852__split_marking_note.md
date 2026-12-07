# Marquage des futurs splits

Le Gold canonique ne choisit aucune partition. Les colonnes suivantes permettent de décider ultérieurement :

- `split_assignment` : `UNASSIGNED`, puis éventuellement `TRAIN`, `VALIDATION`, `TEST` ou `EXCLUDED` ;
- `split_eligible` et `split_exclusion_reason` ;
- `chronological_rank` et `machine_chronological_rank` ;
- bornes des fenêtres de features et de cible ;
- `confirmed_failure_event_id`, réservé à l'audit et au groupement des épisodes, jamais aux features.

Trois stratégies pourront être comparées sans reconstruire le Gold : ratio de lignes 70/15/15, découpage chronologique tenant compte des 25 incidents, ou stratégie métier non chronologique fondée sur l'absence de vieillissement significatif. Le choix et toute purge devront produire un manifeste séparé ; aucune de ces stratégies n'est appliquée dans cette version.
