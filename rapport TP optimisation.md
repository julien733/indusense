# Intro sur l'IA, histoire du ML à l'IAGen
ML : pas de règles fournies, elles sont déduites des inputs/outputs
DL : réseaux, ML avec extraction automatique des features
IAGen : invention de contenus

## Différents cas d'usage
ML : prédiction, rcommandation, anomalies (fraude)
DL : diag médical, traitement d'image (reconnaissance, voiture autonome)
IAGen : audio video texte code

## Principe du ML
entrainement : Data + algo -> modèle
exploitation : Modèle+data -> prédictions

## Classification des algo : 
* supervisé ou non : apprend à trouver un résultat attendu, ou cherche des structures dans les data
* classification (distinction de catégories), régression (prédire une valeur), clustering (regroupement), réduction de dimension (simplification), détection d'anomalies (exceptions), séries temporelles (évolution dans le temps)

# Recherche vs. sujet : supervisé, classification

## Supervisé/non -> supervisé
+ supervisé car on a des cibles, fiables
- Non supervisé irait pour classifier des comportements sans pouvoir les associer à une cible
Copilot suggère les 2 : LightGBM + Isolation forest pour identifier les cas qui sortent de l'ordinaire.

## Classification vs. Détection d'anomalies -> Classification :
Calssification, car la panne n'est pas juste une anomalie, elle se construit/prépare

## Classification vs. Régression -> Classification :
+ Classification car l'objectif est "une panne dans les 24h" et non le temps restant avant une panne.
- Régression car peu de pannes documentées

## Régression logistique -> non : 
+ cible claire
- combinaison de paramètres peu évidente

## Random forest
+ bien pour classifier
+ peu de réglages

## Gradiant boosting
+ bien pour classifier

# Entrainements

## Baseline avec régression logistique
* pourquoi : simple, rapide
* contrôle du gold (ordre, chevauchements, split, suppression targets, numérisation,  imputations des NaN, balance des classes)
* choix d'une métrique principale PR-AUC, adaptée à une classe positive mioritaire. Précision et rappels seuls sont insuffisants. ex : détection systématique = beaucoup de FP = précision basse, rappel au top, maintenance continue ...
* entrainement usr le train

## Essais du Random forest
00_b5_trame_maintenance_random_forest.ipynb

# Optimisation
## outils
* Grid Search : cibles réparties, peu performant avec de nombreux param
* Randomized Search : bien pour l'exploration
* Optuna : recherche autour des paramètres plus performants, risque de passer à côté de classes de combinaisons intéressantes

## utilisation d'Optuna sur Random Forest
01_b5_optuna_random_forest.ipynb
Ajout du dashboard Optuna : importance des hyper-paramètres (n_estimators, max_samples, min_samples_split, max_depth, min_samples_leaf, class_weight)
Optimisation du PR-AUC, 60 essais, PR-AUC amélioré de 0.6271 à 0.6356 (en test).



# TODO
MLFlow
classement d'importance des features
ajout d'illustrations au rapport + explication des choix
faire fonctionner codecarbon
vérifier que le tri est temporel (pas de regroupement machine)
mettre en avant la comparaison avec le modèle naïf
sortir la métrique ROC-AUC (doit être > 0,5 = mieux qu'un algo aléatoire)
justifier le choix d'algo et de métriques

# Next
Grid+Optuna avec plages de paramètres optimisées : bof, manque de ressources
Essai d'un Gradient boosting ?
Revoir l'horizon ?
Optimiser les FP <<

## Comparaison B5 suivie dans MLflow

Le notebook `01_b5_optuna_random_forest.ipynb` compare les quatre références suivantes sur le même Gold : un modèle naïf, une régression logistique, une Random Forest et XGBoost.

Les observations sont triées par `window_start` globalement, et non par machine. Une marge de 24 h est retirée avant validation et test : une cible qui regarde 24 h dans le futur ne peut pas recouvrir le split suivant.

La **PR-AUC validation** est la métrique de sélection car les pannes sont rares. La ROC-AUC contrôle que le classement est meilleur que le hasard ; précision, rappel, F1, Brier et matrice de confusion complètent l'analyse. Le seuil minimise le coût p?dagogique `1 × faux positif + 100 × faux négatif`.

Les runs MLflow journalisent les paramètres, métriques, matrices de confusion et figures. Le meilleur rappel est affiché comme diagnostic, mais le registre sélectionne le meilleur modèle par PR-AUC validation. L'importance des variables de la Random Forest est descriptive : elle ne prouve pas une causalité.

### Illustrations à insérer après exécution

Les matrices de confusion et le tableau comparatif sont disponibles dans les artefacts MLflow. Le notebook exporte aussi l'illustration suivante :

![Importance des variables de la Random Forest](reports/figures/b5_random_forest_feature_importance.png)
