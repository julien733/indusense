# Fiche de cadrage Silver — Batch 20261127_102852

## Statut

Document de préparation à compléter avec l'équipe métier. Les constats techniques proviennent d'un échantillon de trois lignes et de l'analyse complète des quatre fichiers Bronze. Les règles physiques et sémantiques restent **à valider par JL** ; aucun seuil universel n'est appliqué.

| Élément | Valeur |
| --- | --- |
| BatchID | `20261127_102852` |
| Responsable de validation | JL |
| Sources Bronze examinées | `releves_incidents` (1 245 lignes), `telemetry` (135 626), `machine` (15), `maintenance` (115) |
| Doublons exacts | 0 dans chacun des quatre jeux |
| Lignes atypiques statistiques | incidents : 49 (3,94 %) ; télémétrie : 2 080 (1,53 %) ; machines : 0 ; maintenance : 4 (3,48 %) |
| Protection des données personnelles | `operator_name` et `operator_badge` sont hashés dans Bronze ; aucune valeur claire n'est disponible pour Silver |

## Échantillon et constats complets

| Jeu | Observation d'échantillon | Constat sur l'ensemble | Conséquence Silver provisoire |
| --- | --- | --- | --- |
| `telemetry` | Plusieurs lectures `MACH-01` au même horodatage avec des mesures différentes | 2 686 lignes relèvent d'une paire `machine_id` + `timestamp` dupliquée, jusqu'à 3 lectures par paire | Hypothèse appliquée : bégaiement IoT ; conserver la première ligne du lot et inscrire les autres au registre. Confirmation métier encore requise. |
| `releves_incidents` | Un incident associe date, heure, machine, sévérité et indicateurs de type | `incident_id` est unique sur 1 245 lignes | Clé candidate technique : `incident_id`, à confirmer comme identifiant source durable. |
| `machine` | Une ligne par code machine avec capacité et criticité | `machine_code` est unique sur 15 lignes | Clé candidate technique : `machine_code`, à confirmer comme identifiant stable. |
| `maintenance` | Intervention datée, type, composant, durée et incident lié éventuel | `maintenance_id` est unique sur 115 lignes ; `machine_code` + `maintenance_at` ne duplique aucune ligne | Clé candidate technique : `maintenance_id`. Conserver `machine_code` comme clé de rattachement. |

## Fiche à valider avec l'équipe métier

| À préciser | Questions pour JL | Constat actuel | Décision Silver attendue |
| :-- | :-- | :-- | :-- |
| Grain | Une ligne de télémétrie représente-t-elle une lecture par capteur, par machine ou une agrégation ? Une ligne incident représente-t-elle le signal, l'événement ou son enregistrement ? | La télémétrie contient plusieurs valeurs au même couple machine/horodatage. | Pour v1, `machine_id + timestamp` est la clé après conservation de la première ligne ; hypothèse à confirmer. |
| Identifiants | `machine_code` / `machine_id` sont-ils stables ? Existe-t-il un `sensor_id`, un identifiant de lecture ou de source ? | Les identifiants techniques sont uniques sauf la clé candidate de télémétrie. | Éviter toute fusion de capteurs ou lectures distincts. |
| Temps | Les timestamps expriment-ils l'heure de mesure ou d'ingestion ? Quel fuseau applique `timestamp` sans suffixe ? | `maintenance_at` porte `+00`; `telemetry.timestamp` et `releves_incidents.date` + `time` n'indiquent pas de fuseau. | Pour v1, tous les temps sont postulés UTC ; conserver le texte brut et tracer l'hypothèse. |
| Grandeurs | Température en °C confirmée ? Pression absolue ou relative ? Tension moyenne et RPM selon quelle fenêtre ? `pieces_produced` est-il un compteur ou une quantité sur période ? | Les suffixes suggèrent °C, bar, V et RPM ; ce sont des indices techniques, pas des confirmations. | Nommer les unités explicitement et empêcher les conversions non validées. |
| Cadence et état | Quelle cadence nominale ? Que signifie plusieurs lectures par même heure ? Quels états arrêt, maintenance, changement capteur ? | Télémétrie de 2025-06-01 à 2026-06-08, 8 952 timestamps distincts. | Distinguer absence normale, arrêt et défaut de collecte. |
| Plages métier | Quelles valeurs sont physiquement impossibles, lesquelles sont rares mais plausibles, et selon quel régime machine ? | Les anomalies statistiques ne prouvent pas une erreur métier. | Ajouter uniquement des règles confirmées ; préserver les événements rares plausibles. |
| Provenance | Quel système source, version de schéma, horodatage de génération et identifiant de fichier/API ? | Le BatchID et le hash de ligne existent ; les métadonnées métier de source sont absentes. | Ajouter les colonnes de traçabilité Silver nécessaires au rejeu. |

## Dictionnaire de colonnes et règles proposées

**Légende :** `À confirmer` signifie que la règle ne doit pas encore rejeter, corriger ou convertir une donnée. Toutes les règles ont pour responsable de validation **JL**.

### `telemetry`

| Colonne | Rôle observé | Unité / format observé | Clé / null | Plage physiquement impossible confirmée | Règle Silver proposée | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| `machine_id` | Référence machine | Texte `MACH-xx` | Partie de clé candidate ; 0 null | À confirmer | Conserver brut ; rapprocher de `machine.machine_code` après confirmation. | JL |
| `timestamp` | Horodatage de lecture présumé | `YYYY-MM-DD HH:MM:SS`, sans fuseau | Partie de clé candidate non unique ; 0 null | À confirmer | Conserver brut et ne pas convertir en UTC avant confirmation du fuseau. | JL |
| `temperature_c` | Température présumée | Numérique, suffixe `_c` | 894 vides (0,66 %) | Non confirmée | Conserver ; signaler les vides ; aucune règle de rejet. | JL |
| `pressure_bar` | Pression présumée | Numérique, suffixe `_bar` | 995 vides (0,73 %) | Non confirmée | Conserver ; préciser absolue/relative avant conversion. | JL |
| `voltage_mean_v` | Tension moyenne présumée | Numérique, suffixe `_v` | 0 null | Non confirmée | Conserver ; confirmer fenêtre de moyenne. | JL |
| `rotation_mean_rpm` | Vitesse de rotation moyenne présumée | Numérique, suffixe `_rpm` | 958 vides (0,71 %) | Non confirmée | Conserver ; confirmer fenêtre de moyenne et état machine. | JL |
| `pieces_produced` | Production associée à la lecture | Entier | 0 null | Non confirmée | Déterminer compteur cumulatif vs quantité par intervalle avant agrégation. | JL |

### `releves_incidents`

| Colonne | Rôle observé | Unité / format observé | Clé / null | Plage physiquement impossible confirmée | Règle Silver proposée | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| `incident_id` | Identifiant d'incident | Texte `INC-xxxxxx` | Clé candidate unique ; 0 null | Sans objet | Conserver comme clé technique sous réserve de stabilité source. | JL |
| `date` | Date d'incident présumée | `YYYY-MM-DD` | 0 null | À confirmer | Conserver avec `time` ; créer un instant seulement après confirmation du fuseau. | JL |
| `time` | Heure d'incident présumée | `HH:MM` | 0 null | À confirmer | Conserver séparément jusqu'à la décision sur le temps. | JL |
| `operator_name` | Opérateur déclaré | SHA-256 salé Bronze | 0 null | Sans objet | Conserver seulement le hash ; aucune tentative de réidentification. | JL |
| `machine_id` | Machine concernée | Texte `MACH-xx` | Référence de rattachement ; 0 null | À confirmer | Rapprocher de la référence machine après validation de stabilité. | JL |
| `severity` | Sévérité d'incident | Entier observé de 2 à 5 | 0 null | Non confirmée | Valider l'échelle et ses modalités avant contrôle de domaine. | JL |
| `operator_badge` | Badge opérateur | SHA-256 salé Bronze | 0 null | Sans objet | Conserver seulement le hash. | JL |
| `comment` | Commentaire libre | Texte | 0 null | Sans objet | Conserver brut ; définir ultérieurement une politique de PII dans le texte libre. | JL |
| `shift` | Équipe ou créneau | Texte, 3 modalités | 0 null | À confirmer | Valider les modalités et le lien avec l'heure. | JL |
| `type_surchauffe` | Indicateur de type incident | Binaire observé 0/1 | 0 null | À confirmer | Valider la signification de 1 et la multi-sélection. | JL |
| `type_baisse_pression` | Indicateur de type incident | Binaire observé 0/1 | 0 null | À confirmer | Valider la signification de 1 et la multi-sélection. | JL |
| `type_vibration` | Indicateur de type incident | Binaire observé 0/1 | 0 null | À confirmer | Valider la signification de 1 et la multi-sélection. | JL |
| `type_bruit_mecanique` | Indicateur de type incident | Binaire observé 0/1 | 0 null | À confirmer | Valider la signification de 1 et la multi-sélection. | JL |
| `type_surconsommation` | Indicateur de type incident | Binaire observé 0/1 | 0 null | À confirmer | Valider la signification de 1 et la multi-sélection. | JL |
| `type_blocage_mecanique` | Indicateur de type incident | Binaire observé 0/1 | 0 null | À confirmer | Valider la signification de 1 et la multi-sélection. | JL |
| `type_alarme_capteur` | Indicateur de type incident | Binaire observé 0/1 | 0 null | À confirmer | Valider la signification de 1 et la multi-sélection. | JL |
| `type_arret_urgence` | Indicateur de type incident | Binaire observé 0/1 | 0 null | À confirmer | Valider la signification de 1 et la multi-sélection. | JL |
| `type_defaut_qualite` | Indicateur de type incident | Binaire observé 0/1 | 0 null | À confirmer | Valider la signification de 1 et la multi-sélection. | JL |

### `machine`

| Colonne | Rôle observé | Unité / format observé | Clé / null | Plage physiquement impossible confirmée | Règle Silver proposée | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| `machine_code` | Identifiant machine | Texte `MACH-xx` | Clé candidate unique ; 0 null | Sans objet | Conserver comme clé de référence sous réserve de stabilité. | JL |
| `commissioning_date` | Date de mise en service présumée | `YYYY-MM-DD` | 0 null | À confirmer | Conserver en date ; vérifier cohérence avec l'historique. | JL |
| `max_daily_capacity` | Capacité quotidienne maximale | Entier, unité non explicitée | 0 null | Non confirmée | Confirmer l'unité et la définition de « jour ». | JL |
| `max_hourly_capacity_pieces` | Capacité horaire maximale | Entier, pièces présumées | 0 null | Non confirmée | Confirmer unité et période effective. | JL |
| `model` | Modèle machine | Texte, 4 modalités | 0 null | Sans objet | Conserver comme attribut de référence. | JL |
| `production_line` | Ligne de production | Texte, 3 modalités | 0 null | Sans objet | Conserver ; confirmer référentiel des lignes. | JL |
| `location` | Localisation | Texte, 3 modalités | 0 null | Sans objet | Conserver ; confirmer référentiel des ateliers. | JL |
| `criticality` | Criticité | `LOW`, `MEDIUM`, `HIGH` | 0 null | À confirmer | Valider les modalités et l'ordre métier. | JL |
| `is_active` | Indicateur d'activité | Booléen stocké `1` | 0 null | À confirmer | Convertir vers booléen seulement après validation de la convention. | JL |
| `created_at` | Métadonnée de création SQL | Datetime générée lors du chargement | 0 null | Sans objet | Ne pas interpréter comme création métier sans preuve de provenance. | JL |
| `updated_at` | Métadonnée de mise à jour SQL | Datetime générée lors du chargement | 0 null | Sans objet | Ne pas interpréter comme mise à jour métier sans preuve de provenance. | JL |

### `maintenance`

| Colonne | Rôle observé | Unité / format observé | Clé / null | Plage physiquement impossible confirmée | Règle Silver proposée | Validation |
| --- | --- | --- | --- | --- | --- | --- |
| `maintenance_id` | Identifiant d'intervention | Entier | Clé candidate unique ; 0 null | Sans objet | Conserver comme clé technique sous réserve de stabilité source. | JL |
| `machine_code` | Machine concernée | Texte `MACH-xx` | Référence machine ; 0 null | À confirmer | Rapprocher de `machine.machine_code`. | JL |
| `maintenance_at` | Horodatage d'intervention | Datetime avec `+00` | 0 null | À confirmer | Conserver en UTC ; confirmer qu'il s'agit de l'heure de mesure et non d'ingestion. | JL |
| `maintenance_type` | Type de maintenance | `proactive` / `reactive` | 0 null | À confirmer | Valider les modalités ; conserver sans recodage. | JL |
| `action_type` | Nature d'action | 2 modalités observées | 0 null | À confirmer | Conserver ; valider le référentiel. | JL |
| `component` | Composant concerné | Texte, 10 modalités | 0 null | Sans objet | Conserver ; aligner ultérieurement sur un référentiel composant. | JL |
| `description` | Description libre | Texte | 0 null | Sans objet | Conserver ; évaluer le risque de PII et le besoin de normalisation. | JL |
| `related_incident_id` | Incident associé | Texte `INC-xxxxxx` | 90 nulls (78,26 %) | À confirmer : null = pas d'incident lié ? | Préserver le null ; joindre aux incidents seulement après validation. | JL |
| `duration_hours` | Durée d'intervention | Numérique, heures présumées | 0 null | Non confirmée | Confirmer la durée effective et les bornes métier par type d'intervention. | JL |
| `created_at` | Métadonnée de création SQL | Datetime générée lors du chargement | 0 null | Sans objet | Ne pas utiliser comme date métier. | JL |
| `updated_at` | Métadonnée de mise à jour SQL | Datetime générée lors du chargement | 0 null | Sans objet | Ne pas utiliser comme date métier. | JL |

## Tableau des règles Silver à valider

| ID | Jeu / colonnes | Règle proposée | Statut | Conséquence si confirmée | Responsable |
| --- | --- | --- | --- | --- | --- |
| S-01 | `telemetry.machine_id`, `timestamp` | Considérer les répétitions comme des bégaiements IoT, conserver la première ligne dans l'ordre Bronze et tracer toutes les lignes écartées. | Hypothèse appliquée, à confirmer | Rend la clé candidate unique tout en maintenant une piste d'audit complète. | JL |
| S-02 | `telemetry.timestamp`, `releves_incidents.date`, `time` | Interpréter les temps sans offset comme UTC tout en conservant leur texte source. | Hypothèse appliquée | Harmonise les temps sans masquer l'incertitude initiale. | JL |
| S-03 | `maintenance.maintenance_at` | Conserver et normaliser l'offset `+00` en UTC. | Appliqué | Horodatage homogène avec les autres tables. | JL |
| S-04 | Mesures télémétrie | Conserver les atypiques IQR/MAD ; les marquer comme valides après revue métier postulée. | Appliqué | Aucun signal rare n'est supprimé ou remplacé. | JL |
| S-05 | `temperature_c`, `pressure_bar`, `voltage_mean_v`, `rotation_mean_rpm`, `pieces_produced` | Postuler °C, bar, V, tr/min et pièces ; signaler toute rupture d'un facteur 10 sans convertir automatiquement. | Hypothèse appliquée | Unités homogènes et ruptures d'échelle auditables. | JL |
| S-06 | `operator_name`, `operator_badge` | Conserver exclusivement les hash Bronze dans Silver. | Confirmé par traitement Bronze | Protection des données personnelles et jointure pseudonymisée stable. | JL |
| S-07 | `related_incident_id` | Interpréter les 90 nulls comme « pas d'incident lié » uniquement après validation. | À valider | Détermine la règle de jointure vers incidents. | JL |
| S-08 | `machine.created_at`, `updated_at`, `maintenance.created_at`, `updated_at` | Classer comme métadonnées techniques de chargement, pas comme événements métier. | À valider | Empêche une chronologie métier erronée. | JL |
| S-09 | Toutes les sources | Ajouter BatchID, chemin Bronze et `row_sha256` à la traçabilité Silver. | Proposé | Permet le rejeu et le retour à la ligne Bronze. | JL |

## Décisions attendues de JL

1. Confirmer le grain et la clé cible de `telemetry`.
2. Confirmer le fuseau de `telemetry.timestamp` et des incidents date/heure.
3. Confirmer unités, régimes opérationnels et plages physiquement impossibles des mesures.
4. Confirmer le sens des nulls de `related_incident_id` et des mesures télémetrie absentes.
5. Valider ou corriger les référentiels de sévérité, criticité, équipes et types d'événement.

## Décisions de travail appliquées au pipeline Silver v1

Ces décisions sont traçables dans le journal des transformations et restent des hypothèses de projet lorsqu'aucune preuve source n'est disponible.

| ID | Décision appliquée | Statut |
| --- | --- | --- |
| D-01 | Les répétitions de télémétrie pour un même `machine_id` et une même seconde sont considérées comme des bégaiements de sondes IoT. La première ligne dans l'ordre Bronze du lot est conservée ; chaque ligne écartée est inscrite dans le registre des pseudo-doublons. | Hypothèse à confirmer par le Métier |
| D-02 | Tous les horodatages, y compris ceux sans offset, sont interprétés comme UTC. Les textes sources restent conservés. | Hypothèse de projet |
| D-03 | Les suffixes sources décrivent les unités : °C, bar, V, tr/min et pièces. Un changement d'un facteur 10 ou 0,1 par rapport à l'observation précédente déclenche une revue d'échelle sans conversion automatique. | Hypothèse de projet avec contrôle |
| D-04 | Les valeurs atypiques IQR/MAD sont conservées. On postule qu'elles ont été soumises aux experts métier et déclarées valides. | Validation métier postulée pour ce lot |
| D-05 | Les valeurs observées ne sont jamais remplacées par l'imputation. Une estimation linéaire distincte peut être produite pour une lacune interne de 4 heures au plus, hors fenêtre de maintenance. | Hypothèse de projet |
| D-06 | Aucune imputation par constante n'est autorisée. | Confirmé |

La règle générique « suppression d'une erreur isolée confirmée, stratégie de remplacement documentée si plus de 5 à 10 % des valeurs sont confirmées erronées » est conservée comme politique future. Elle ne s'applique pas à ce lot puisque les atypiques y sont réputées valides après revue métier.
