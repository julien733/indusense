# Rapport qualité Silver — lot 20261127_102852

## Résultat

- Statut : **SUCCESS**
- Version du contrat : `silver-contract-v1`
- Version du pipeline : `silver-pipeline-v1`
- Erreurs de conversion : **0**
- Lignes de télémétrie atypiques conservées après revue métier postulée : **5591**
- Lignes demandant une revue d'échelle : **227**

## Rapprochement Bronze → Silver

| Jeu | Bronze reçu | Silver retenu | Copies strictes | Pseudo-doublons | Quarantaine |
| --- | ---: | ---: | ---: | ---: | ---: |
| `telemetry` | 135626 | 134280 | 0 | 1346 | 0 |
| `releves_incidents` | 1245 | 1245 | 0 | 0 | 0 |
| `machine` | 15 | 15 | 0 | 0 | 0 |
| `maintenance` | 115 | 115 | 0 | 0 | 0 |

## Imputations distinctes

Les valeurs observées ne sont jamais remplacées. L'estimation linéaire ne concerne que les lacunes internes de quatre heures au plus et ne traverse pas une maintenance connue. Aucune constante n'est utilisée.

| Mesure | Cellules estimées |
| --- | ---: |
| Température | 52 |
| Pression | 56 |
| Rotation | 68 |

## Réserves à présenter au Métier

1. Le dédoublonnage `machine_id + seconde` est une hypothèse de bégaiement IoT.
2. Tous les temps sans offset ont été postulés UTC.
3. Les unités sont déduites des suffixes sources ; toute rupture d'ordre de grandeur est seulement signalée.
4. Les atypiques IQR/MAD sont conservés et réputés valides après revue métier pour ce lot.
5. La durée d'imputation de quatre heures est une hypothèse conservatrice issue de la cadence horaire observée.

Les détails ligne à ligne se trouvent dans les registres CSV et les empreintes des fichiers dans le manifeste.
