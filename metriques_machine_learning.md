Voici le contenu prêt à enregistrer dans un fichier metriques_machine_learning.md :

# Rapport de référence des métriques d'évaluation en Machine Learning

## Introduction

Le choix d'une métrique est aussi important que le choix du modèle lui-même. Une même solution peut sembler excellente selon une métrique et médiocre selon une autre. Chaque métrique répond à une question métier différente : minimiser les erreurs globales, détecter un maximum de cas positifs, éviter les faux positifs, prédire des probabilités fiables, mesurer la qualité d'un regroupement, etc.

Ce document recense les principales métriques utilisées en :

- Régression
- Classification
- Clustering
- Détection d'anomalies
- Systèmes de recommandation

Pour chaque métrique sont précisés :

1. Son calcul et sa signification concrète
2. Les types de problèmes auxquels elle s'applique
3. Les situations où elle est pertinente ou au contraire trompeuse

---

# 1. Métriques de régression

La régression consiste à prédire une valeur numérique continue.

Exemples :

- Prix immobilier
- Chiffre d'affaires
- Température
- Consommation énergétique

---

## MAE (Mean Absolute Error)

### Calcul

\[
MAE = \frac{1}{n}\sum |y_i-\hat y_i|
\]

### Ce qu'elle mesure

Erreur moyenne absolue entre la valeur réelle et la prédiction.

Exemple :

| Réel | Prédit | Erreur |
|--------|--------|--------|
| 100 | 110 | 10 |
| 200 | 190 | 10 |

MAE = 10

Le modèle se trompe en moyenne de 10 unités.

### Applicable à

- Régression

### À privilégier lorsque

- Toutes les erreurs ont le même coût.
- La métrique doit être facilement explicable à un utilisateur métier.
- On souhaite limiter l'effet des valeurs aberrantes.

### À surveiller lorsque

- Les grosses erreurs doivent être fortement pénalisées.
- Les outliers sont critiques.

---

## MSE (Mean Squared Error)

### Calcul

\[
MSE=\frac1n\sum(y_i-\hat y_i)^2
\]

### Ce qu'elle mesure

Erreur quadratique moyenne.

Le carré amplifie fortement les grandes erreurs.

Erreur de 20 :

\[
20^2=400
\]

Erreur de 100 :

\[
100^2=10000
\]

### Applicable à

- Régression

### À privilégier lorsque

- Les grandes erreurs sont beaucoup plus coûteuses.
- Les algorithmes utilisent naturellement cette fonction de coût.

### À surveiller lorsque

- Les données contiennent beaucoup d'outliers.
- L'interprétation métier est importante.

---

## RMSE (Root Mean Squared Error)

### Calcul

\[
RMSE=\sqrt{MSE}
\]

### Ce qu'elle mesure

Même principe que le MSE, mais dans l'unité d'origine.

Exemple :

- RMSE = 500 €

Le modèle se trompe typiquement d'environ 500 €.

### Applicable à

- Régression

### À privilégier lorsque

- Les grandes erreurs sont critiques.
- Il faut conserver une interprétation intuitive.

### À surveiller lorsque

- Présence d'outliers extrêmes.

---

## R² (Coefficient de détermination)

### Calcul

\[
R^2=
1-\frac{\sum(y-\hat y)^2}
{\sum(y-\bar y)^2}
\]

### Ce qu'elle mesure

Part de la variance expliquée par le modèle.

### Interprétation

| R² | Interprétation |
|-----|-----|
| 0 | Pas mieux que la moyenne |
| 0,5 | 50 % de la variance expliquée |
| 0,9 | Très bonne explication |
| 1 | Prédiction parfaite |

### Applicable à

- Régression

### À privilégier lorsque

- Comparaison de modèles sur le même jeu de données.

### À surveiller lorsque

- Comparaison de jeux de données différents.
- Présence de relations non linéaires.
- Évaluation métier réelle.

---

## Adjusted R²

### Calcul

Version corrigée du R² prenant en compte le nombre de variables.

### Ce qu'elle mesure

Capacité explicative réelle en pénalisant la complexité.

### Applicable à

- Régression multiple

### À privilégier lorsque

- Comparaison de modèles ayant un nombre de variables différent.

### À surveiller lorsque

- Utilisation de modèles non linéaires modernes.

---

## MAPE (Mean Absolute Percentage Error)

### Calcul

\[
MAPE=
\frac{100}{n}
\sum
\left|
\frac{y-\hat y}{y}
\right|
\]

### Ce qu'elle mesure

Erreur moyenne exprimée en pourcentage.

### Applicable à

- Régression

### À privilégier lorsque

- Les utilisateurs raisonnent naturellement en pourcentage.

### À surveiller lorsque

- Valeurs proches de zéro.
- Valeurs nulles.

---

## SMAPE (Symmetric MAPE)

### Calcul

Version symétrique du MAPE.

### Ce qu'elle mesure

Réduit certains biais du MAPE.

### Applicable à

- Prévision de séries temporelles
- Régression

### À privilégier lorsque

- Les valeurs peuvent être faibles.

### À surveiller lorsque

- Comparaison avec des études utilisant exclusivement le MAPE.

---

# 2. Métriques de classification

La classification consiste à prédire une catégorie.

Exemples :

- Spam / non spam
- Malade / sain
- Fraude / non fraude

---

## Matrice de confusion

Base de nombreuses métriques.

| | Réel positif | Réel négatif |
|---|---|---|
| Prédit positif | TP | FP |
| Prédit négatif | FN | TN |

Où :

- TP : True Positive
- FP : False Positive
- FN : False Negative
- TN : True Negative

---

## Accuracy

### Calcul

\[
Accuracy =
\frac{TP+TN}
{TP+TN+FP+FN}
\]

### Ce qu'elle mesure

Pourcentage total de bonnes prédictions.

### Applicable à

- Classification

### À privilégier lorsque

- Classes équilibrées.

### À surveiller lorsque

- Classes déséquilibrées.

---

## Precision

### Calcul

\[
Precision=
\frac{TP}{TP+FP}
\]

### Ce qu'elle mesure

Parmi les prédictions positives, combien sont correctes.

### Applicable à

- Classification

### À privilégier lorsque

- Les faux positifs sont coûteux.

### À surveiller lorsque

- Les faux négatifs sont plus graves.

---

## Recall (Sensitivity)

### Calcul

\[
Recall=
\frac{TP}{TP+FN}
\]

### Ce qu'elle mesure

Part des positifs réellement détectés.

### Applicable à

- Classification

### À privilégier lorsque

- Les faux négatifs sont critiques.

### À surveiller lorsque

- Les faux positifs ont un coût important.

---

## Specificity

### Calcul

\[
Specificity=
\frac{TN}{TN+FP}
\]

### Ce qu'elle mesure

Capacité à reconnaître les négatifs.

### Applicable à

- Classification binaire

### À privilégier lorsque

- Les faux positifs doivent être minimisés.

### À surveiller lorsque

- Le principal enjeu est la détection des positifs.

---

## F1-score

### Calcul

\[
F1=
2\times
\frac
{Precision\times Recall}
{Precision+Recall}
\]

### Ce qu'elle mesure

Compromis entre précision et rappel.

### Applicable à

- Classification

### À privilégier lorsque

- Les classes sont déséquilibrées.
- Faux positifs et faux négatifs ont un poids similaire.

### À surveiller lorsque

- Les coûts des deux types d'erreur sont très différents.

---

## Fβ-score

### Calcul

Version généralisée du F1.

- F1 : équilibre
- F2 : privilégie le rappel
- F0.5 : privilégie la précision

### Applicable à

- Classification

### À privilégier lorsque

- Le coût métier d'un type d'erreur est connu.

---

## ROC-AUC

### Calcul

Surface sous la courbe ROC.

### Ce qu'elle mesure

Capacité globale à séparer les classes.

### Applicable à

- Classification binaire
- Classification multiclasse (adaptations)

### À privilégier lorsque

- Comparaison globale de modèles.
- Évaluation indépendante du seuil.

### À surveiller lorsque

- Les classes sont fortement déséquilibrées.

---

## PR-AUC

### Calcul

Surface sous la courbe Precision-Recall.

### Ce qu'elle mesure

Capacité à récupérer les positifs tout en limitant les faux positifs.

### Applicable à

- Classification déséquilibrée

### À privilégier lorsque

- Le taux de positifs est très faible.

### À surveiller lorsque

- Les classes sont équilibrées.

---

## Log Loss (Cross Entropy)

### Calcul

Basée sur les probabilités prédites.

### Ce qu'elle mesure

Qualité de calibration des probabilités.

### Applicable à

- Classification probabiliste

### À privilégier lorsque

- Une probabilité fiable est nécessaire pour la décision.

### À surveiller lorsque

- Une simple classification finale suffit.

---

## Matthews Correlation Coefficient (MCC)

### Calcul

Valeur comprise entre :

- -1 : totalement faux
- 0 : aléatoire
- 1 : parfait

### Ce qu'elle mesure

Corrélation entre prédiction et réalité.

### Applicable à

- Classification binaire

### À privilégier lorsque

- Les classes sont déséquilibrées.
- Une métrique robuste est recherchée.

### À surveiller lorsque

- L'interprétation métier doit être simple.

---

# 3. Métriques de clustering

Le clustering cherche à regrouper automatiquement des objets similaires.

---

## Silhouette Score

### Calcul

Compare :

- la distance intra-cluster
- la distance au cluster voisin

Valeur :

\[
[-1,1]
\]

### Ce qu'elle mesure

Qualité de séparation des groupes.

### Applicable à

- Clustering

### À privilégier lorsque

- Aucun label réel n'existe.
- Comparaison du nombre de clusters.

### À surveiller lorsque

- Les clusters ont des formes complexes.

---

## Davies-Bouldin Index

### Ce qu'elle mesure

Compacité et séparation des clusters.

### Applicable à

- Clustering

### À privilégier lorsque

- Recherche automatique du nombre de groupes.

### À surveiller lorsque

- Les clusters sont très irréguliers.

Plus faible = meilleur.

---

## Calinski-Harabasz Index

### Ce qu'elle mesure

Rapport entre variance inter-clusters et variance intra-cluster.

### Applicable à

- Clustering

### À privilégier lorsque

- Comparaison de segmentations.

### À surveiller lorsque

- Clusters non convexes.

Plus élevé = meilleur.

---

## Adjusted Rand Index (ARI)

### Ce qu'elle mesure

Similarité entre un clustering obtenu et une vérité terrain.

### Applicable à

- Clustering avec labels de référence

### À privilégier lorsque

- Des labels réels existent.

### À surveiller lorsque

- Aucune vérité terrain n'est disponible.

---

## Normalized Mutual Information (NMI)

### Ce qu'elle mesure

Information commune entre clusters et labels réels.

### Applicable à

- Clustering avec labels connus

### À privilégier lorsque

- Comparaison de plusieurs algorithmes de clustering.

### À surveiller lorsque

- L'interprétation métier est prioritaire.

---

# 4. Détection d'anomalies

## Recall

### Ce qu'il mesure

Pourcentage d'anomalies effectivement détectées.

### À privilégier lorsque

- Une anomalie manquée est critique.

---

## Precision

### Ce qu'elle mesure

Proportion de vraies anomalies parmi les alertes.

### À privilégier lorsque

- Les ressources d'analyse sont limitées.

---

## PR-AUC

### Ce qu'elle mesure

Compromis global entre détection et faux positifs.

### À privilégier lorsque

- Les anomalies sont rares.

---

# 5. Systèmes de recommandation

## Precision@K

### Ce qu'elle mesure

Part d'éléments pertinents parmi les K premiers résultats.

### Applicable à

- Recommandation
- Recherche d'information

### À privilégier lorsque

- Les utilisateurs consultent principalement les premiers résultats.

---

## Recall@K

### Ce qu'elle mesure

Part des éléments pertinents retrouvés dans les K premiers résultats.

### À privilégier lorsque

- La couverture est importante.

---

## MAP (Mean Average Precision)

### Ce qu'elle mesure

Qualité globale du classement.

### Applicable à

- Recherche
- Recommandation

### À privilégier lorsque

- L'ordre des résultats est important.

---

## NDCG (Normalized Discounted Cumulative Gain)

### Ce qu'elle mesure

Qualité d'un classement en tenant compte de la position.

### Applicable à

- Moteurs de recherche
- Recommandation

### À privilégier lorsque

- Les premiers résultats ont une importance majeure.

---

# Synthèse rapide

| Famille | Métrique à privilégier | Quand l'utiliser |
|----------|----------|----------|
| Régression | MAE | Interprétation simple |
| Régression | RMSE | Grosses erreurs coûteuses |
| Régression | R² | Comparaison de modèles |
| Classification équilibrée | Accuracy | Classes équilibrées |
| Classification déséquilibrée | F1 | Compromis précision/rappel |
| Classification très déséquilibrée | PR-AUC | Fraude, anomalies |
| Classification probabiliste | Log Loss | Qualité des probabilités |
| Classification déséquilibrée | MCC | Évaluation robuste |
| Clustering | Silhouette | Choix du nombre de clusters |
| Clustering avec labels | ARI | Comparaison à une vérité terrain |
| Recommandation | Precision@K | Qualité des premiers résultats |
| Recommandation | NDCG | Qualité du classement |
| Détection d'anomalies | PR-AUC | Événements rares |

# Recommandations pratiques

- Régression : utiliser MAE + RMSE + R².
- Classification équilibrée : utiliser Accuracy + F1 + ROC-AUC.
- Classification déséquilibrée : utiliser Precision + Recall + F1 + PR-AUC.
- Clustering : combiner Silhouette, Davies-Bouldin et validation métier.
- Recommandation : privilégier Precision@K, Recall@K et NDCG.
- Santé, fraude, sécurité : définir en priorité le coût métier des faux positifs et des faux négatifs avant de choisir la métrique.


Il suffit de copier ce contenu dans un fichier nommé metriques_machine_learning.md.