from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


SILVER_BATCH_ID = "20261127_102852"
SILVER_DIRECTORY = Path("artifacts/silver") / SILVER_BATCH_ID
GOLD_DIRECTORY = Path("data/gold")
GOLD_ARTIFACT_DIRECTORY = Path("artifacts/gold") / SILVER_BATCH_ID
GOLD_PATH = GOLD_DIRECTORY / "gold.parquet"

FEATURE_WINDOW_HOURS = 6
PREDICTION_STEP_HOURS = 1
TARGET_HORIZON_HOURS = 24
DECLARATION_DELAY_HOURS = 1
MIN_POINTS = FEATURE_WINDOW_HOURS // 2
GOLD_CONTRACT_VERSION = "gold-contract-v1"
GOLD_PIPELINE_VERSION = "gold-pipeline-v1"

BASE_MEASURES = [
    "temperature_c",
    "pressure_bar",
    "voltage_mean_v",
    "rotation_mean_rpm",
    "pieces_produced",
    "utilization_ratio",
]

CATEGORICAL_FEATURES = [
    "machine_code",
    "model",
    "production_line",
    "location",
    "criticality",
]

STATIC_NUMERIC_FEATURES = ["max_hourly_capacity_pieces"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_silver(name: str, parse_dates: list[str] | None = None) -> pd.DataFrame:
    path = SILVER_DIRECTORY / f"{SILVER_BATCH_ID}__{name}_silver.csv"
    return pd.read_csv(path, parse_dates=parse_dates, low_memory=False)


def stable_prediction_id(machine_code: str, predicted_at: pd.Timestamp) -> str:
    raw = f"{GOLD_CONTRACT_VERSION}|{machine_code}|{predicted_at.isoformat()}"
    return "PRED-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def rolling_first(values: np.ndarray) -> float:
    observed = values[~np.isnan(values)]
    return float(observed[0]) if observed.size else np.nan


def rolling_last(values: np.ndarray) -> float:
    observed = values[~np.isnan(values)]
    return float(observed[-1]) if observed.size else np.nan


def add_rolling_features(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    result = frame.sort_values(["machine_code", "predicted_at"]).copy()
    feature_names: list[str] = []
    for measure in BASE_MEASURES:
        names = {
            "last": f"{measure}_last_6h",
            "mean": f"{measure}_mean_6h",
            "std": f"{measure}_std_6h",
            "min": f"{measure}_min_6h",
            "max": f"{measure}_max_6h",
            "trend": f"{measure}_trend_6h",
            "count": f"{measure}_n_points_6h",
            "missing": f"{measure}_missing_ratio_6h",
        }
        feature_names.extend(names.values())
        result[names["last"]] = np.nan
        result[names["mean"]] = np.nan
        result[names["std"]] = np.nan
        result[names["min"]] = np.nan
        result[names["max"]] = np.nan
        result[names["trend"]] = np.nan
        result[names["count"]] = pd.Series(0, index=result.index, dtype="Int8")
        result[names["missing"]] = np.nan
        for _, indexes in result.groupby("machine_code", sort=False).groups.items():
            indexes = list(indexes)
            past = pd.to_numeric(result.loc[indexes, measure], errors="coerce").shift(1)
            rolling = past.rolling(FEATURE_WINDOW_HOURS, min_periods=1)
            count = rolling.count()
            enough = count.ge(MIN_POINTS)
            first = rolling.apply(rolling_first, raw=True)
            last = rolling.apply(rolling_last, raw=True)
            values = {
                names["last"]: last,
                names["mean"]: rolling.mean(),
                names["std"]: rolling.std(ddof=1),
                names["min"]: rolling.min(),
                names["max"]: rolling.max(),
                names["trend"]: last - first,
            }
            for name, series in values.items():
                result.loc[indexes, name] = series.where(enough).to_numpy()
            result.loc[indexes, names["count"]] = count.astype("Int8").to_numpy()
            result.loc[indexes, names["missing"]] = (1 - count / FEATURE_WINDOW_HOURS).to_numpy()
    return result, feature_names


def add_time_features(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    result = frame.copy()
    hour = result["predicted_at"].dt.hour + result["predicted_at"].dt.minute / 60
    weekday = result["predicted_at"].dt.day_of_week
    result["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    result["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    result["weekday_sin"] = np.sin(2 * np.pi * weekday / 7)
    result["weekday_cos"] = np.cos(2 * np.pi * weekday / 7)
    return result, ["hour_sin", "hour_cos", "weekday_sin", "weekday_cos"]


def add_historical_context(
    frame: pd.DataFrame,
    incidents: pd.DataFrame,
    maintenance: pd.DataFrame,
) -> tuple[pd.DataFrame, list[str]]:
    result = frame.copy()
    context_features = [
        "incidents_known_24h",
        "incidents_known_7d",
        "max_known_incident_severity_24h",
        "hours_since_last_maintenance",
        "maintenances_known_30d",
    ]
    for column in context_features:
        result[column] = np.nan
    result["incidents_known_24h"] = 0
    result["incidents_known_7d"] = 0
    result["maintenances_known_30d"] = 0
    delay = pd.Timedelta(hours=DECLARATION_DELAY_HOURS)
    for machine, indexes in result.groupby("machine_code", sort=False).groups.items():
        indexes = list(indexes)
        predictions = result.loc[indexes, "predicted_at"].to_numpy(dtype="datetime64[ns]")
        machine_incidents = incidents.loc[incidents["machine_id"].eq(machine)].sort_values("incident_at_utc")
        incident_times = machine_incidents["incident_at_utc"].to_numpy(dtype="datetime64[ns]")
        severities = pd.to_numeric(machine_incidents["severity"], errors="coerce").to_numpy(dtype=float)
        visible_ends = predictions - np.timedelta64(DECLARATION_DELAY_HOURS, "h")
        right = np.searchsorted(incident_times, visible_ends, side="right")
        left_24 = np.searchsorted(incident_times, visible_ends - np.timedelta64(24, "h"), side="right")
        left_7d = np.searchsorted(incident_times, visible_ends - np.timedelta64(7, "D"), side="right")
        result.loc[indexes, "incidents_known_24h"] = right - left_24
        result.loc[indexes, "incidents_known_7d"] = right - left_7d
        severity_max = [np.nan if start == end else float(np.nanmax(severities[start:end])) for start, end in zip(left_24, right)]
        result.loc[indexes, "max_known_incident_severity_24h"] = severity_max

        machine_maintenance = maintenance.loc[maintenance["machine_code"].eq(machine)].sort_values("maintenance_at_utc")
        maintenance_times = machine_maintenance["maintenance_at_utc"].to_numpy(dtype="datetime64[ns]")
        maintenance_right = np.searchsorted(maintenance_times, predictions, side="left")
        maintenance_left = np.searchsorted(maintenance_times, predictions - np.timedelta64(30, "D"), side="left")
        result.loc[indexes, "maintenances_known_30d"] = maintenance_right - maintenance_left
        hours_since = np.full(len(indexes), np.nan)
        has_previous = maintenance_right > 0
        previous_times = maintenance_times[np.maximum(maintenance_right - 1, 0)] if maintenance_times.size else np.array([], dtype="datetime64[ns]")
        if maintenance_times.size:
            hours_since[has_previous] = (predictions[has_previous] - previous_times[has_previous]) / np.timedelta64(1, "h")
        result.loc[indexes, "hours_since_last_maintenance"] = hours_since
    result["incidents_known_24h"] = result["incidents_known_24h"].astype("Int16")
    result["incidents_known_7d"] = result["incidents_known_7d"].astype("Int16")
    result["maintenances_known_30d"] = result["maintenances_known_30d"].astype("Int16")
    return result, context_features


def confirmed_failure_events(incidents: pd.DataFrame, maintenance: pd.DataFrame) -> pd.DataFrame:
    linked = maintenance.loc[
        maintenance["maintenance_type"].eq("reactive")
        & maintenance["action_type"].eq("changement_suite_panne")
        & maintenance["related_incident_id"].notna(),
        ["related_incident_id", "maintenance_id", "maintenance_at_utc"],
    ].copy()
    events = incidents.merge(linked, left_on="incident_id", right_on="related_incident_id", how="inner", validate="one_to_one")
    events = events.rename(columns={"incident_at_utc": "failure_at_utc", "machine_id": "machine_code"})
    return events[["incident_id", "machine_code", "failure_at_utc", "maintenance_id", "maintenance_at_utc"]].sort_values("failure_at_utc")


def add_labels(
    frame: pd.DataFrame,
    events: pd.DataFrame,
) -> pd.DataFrame:
    result = frame.copy()
    horizon = pd.Timedelta(hours=TARGET_HORIZON_HOURS)
    consolidation = pd.Timedelta(hours=DECLARATION_DELAY_HOURS)
    result["target_window_start_exclusive"] = result["predicted_at"]
    result["target_window_end_inclusive"] = result["predicted_at"] + horizon
    result["label_available_at"] = result["target_window_end_inclusive"] + consolidation
    result["confirmed_failure_event_id"] = pd.Series(pd.NA, index=result.index, dtype="string")
    result["confirmed_failure_at_utc"] = pd.Series(pd.NaT, index=result.index, dtype="datetime64[ns, UTC]")
    result["label"] = pd.Series(pd.NA, index=result.index, dtype="Int8")
    result["label_status"] = "UNKNOWN_INCOMPLETE_HORIZON"
    coverage_end = result["predicted_at"].max()
    mature = result["label_available_at"].le(coverage_end)
    result.loc[mature, "label"] = 0
    result.loc[mature, "label_status"] = "MATURE_NEGATIVE"
    for machine, indexes in result.groupby("machine_code", sort=False).groups.items():
        indexes = list(indexes)
        predictions = result.loc[indexes, "predicted_at"].to_numpy(dtype="datetime64[ns]")
        machine_events = events.loc[events["machine_code"].eq(machine)].sort_values("failure_at_utc")
        event_times = machine_events["failure_at_utc"].to_numpy(dtype="datetime64[ns]")
        event_ids = machine_events["incident_id"].astype(str).to_numpy()
        if not event_times.size:
            continue
        positions = np.searchsorted(event_times, predictions, side="right")
        has_next = positions < event_times.size
        safe_positions = np.minimum(positions, event_times.size - 1)
        next_times = event_times[safe_positions]
        within_horizon = has_next & (next_times <= predictions + np.timedelta64(TARGET_HORIZON_HOURS, "h"))
        target_indexes = np.asarray(indexes)[within_horizon]
        result.loc[target_indexes, "confirmed_failure_event_id"] = event_ids[safe_positions[within_horizon]]
        result.loc[target_indexes, "confirmed_failure_at_utc"] = pd.to_datetime(next_times[within_horizon], utc=True)
        positive_and_mature = within_horizon & result.loc[indexes, "label_available_at"].le(coverage_end).to_numpy()
        positive_indexes = np.asarray(indexes)[positive_and_mature]
        result.loc[positive_indexes, "label"] = 1
        result.loc[positive_indexes, "label_status"] = "MATURE_POSITIVE"
    return result


def add_eligibility_and_split_markers(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    start_by_machine = result.groupby("machine_code")["predicted_at"].transform("min")
    result["feature_window_complete"] = result["predicted_at"].ge(start_by_machine + pd.Timedelta(hours=FEATURE_WINDOW_HOURS))
    result["supervised_eligible"] = result["feature_window_complete"] & result["label"].notna()
    result["split_assignment"] = pd.Categorical(
        ["UNASSIGNED"] * len(result),
        categories=["UNASSIGNED", "TRAIN", "VALIDATION", "TEST", "EXCLUDED"],
    )
    result["split_eligible"] = result["supervised_eligible"]
    result["split_exclusion_reason"] = pd.Series(pd.NA, index=result.index, dtype="string")
    result.loc[~result["feature_window_complete"], "split_exclusion_reason"] = "INSUFFICIENT_PAST_WINDOW"
    result.loc[result["feature_window_complete"] & result["label"].isna(), "split_exclusion_reason"] = "INCOMPLETE_TARGET_HORIZON"
    result["chronological_rank"] = result["predicted_at"].rank(method="dense").astype("Int32")
    result["machine_chronological_rank"] = result.groupby("machine_code").cumcount().add(1).astype("Int32")
    return result


def build_dictionary(feature_names: list[str], path: Path) -> None:
    rows: list[dict] = []
    for feature in feature_names:
        source = "telemetry"
        rule = "Derived strictly from [t-6h, t); at least 3 of 6 expected hourly points."
        if feature in CATEGORICAL_FEATURES + STATIC_NUMERIC_FEATURES:
            source, rule = "machine", "Reference value known at prediction time."
        elif feature in {"hour_sin", "hour_cos", "weekday_sin", "weekday_cos"}:
            source, rule = "predicted_at", "Deterministic cyclical encoding known at t."
        elif feature.startswith("incident") or "incident_severity" in feature:
            source, rule = "releves_incidents", "Only incidents at least 1 hour old are considered known at t."
        elif "maintenance" in feature:
            source, rule = "maintenance", "Only maintenance events strictly before t are used."
        rows.append({"column": feature, "role": "candidate_feature", "source": source, "calculation": rule, "fit_required": feature in CATEGORICAL_FEATURES, "allowed_in_model": True})
    metadata = [
        ("prediction_id", "identifier", "Gold", "Stable hash of machine, t and contract version."),
        ("predicted_at", "split_and_audit", "telemetry", "Prediction instant; prohibited as a raw model feature."),
        ("label", "target", "confirmed failures", "1 iff a confirmed failure occurs in (t,t+24h]; never a feature."),
        ("confirmed_failure_event_id", "target_audit", "incidents", "Future event identifier; prohibited as a feature."),
        ("split_assignment", "split_metadata", "Gold", "UNASSIGNED until a split strategy is chosen."),
    ]
    for column, role, source, calculation in metadata:
        rows.append({"column": column, "role": role, "source": source, "calculation": calculation, "fit_required": False, "allowed_in_model": False})
    pd.DataFrame(rows).to_csv(path, index=False, encoding="utf-8")


def write_contract(path: Path, numeric_features: list[str]) -> None:
    path.write_text(
        f"""# Contrat Gold Indusense — v1

## Question

Pour chaque machine connue et chaque heure `t`, estimer la probabilité d'un incident confirmé par une maintenance réactive pendant `(t, t + 24 h]`, afin de permettre une intervention préventive.

## Ligne et horloges

- Grain : une machine et une heure UTC.
- Fenêtre de features : `[t − 6 h, t)`, sans mesure à `t` ni future.
- Minimum : 3 points observés sur les 6 attendus pour calculer une statistique ; sinon la feature reste manquante.
- Horizon cible : 24 h.
- Retard maximal de déclaration postulé : 1 h, à confirmer par le Métier.
- Pas de prédiction : 1 h ; le chevauchement des fenêtres est accepté et devra être traité lors du split.

## Label

Un positif est l'un des 25 incidents reliés un-à-un à une maintenance `reactive / changement_suite_panne`. L'heure de panne est l'heure de l'incident. Les autres incidents ne deviennent pas des positifs.

## Features

- Mesures : dernière valeur, moyenne, écart-type, minimum, maximum, tendance, nombre de points et taux de manque sur 6 h.
- Charge : `pieces_produced` et ratio par rapport à la capacité horaire ; un ratio supérieur à 1 représente une sur-utilisation potentielle, pas une erreur automatique.
- Machine : identifiant, modèle, ligne, localisation, criticité et capacité horaire. Chaque machine est réputée unique ; l'arrivée d'une nouvelle machine impose un réentraînement.
- Contexte passé : incidents déjà déclarés et maintenances strictement antérieures à `t`.
- Temps : heure et jour encodés cycliquement.

Le commentaire libre est exclu du Gold en raison de son utilité incertaine et de son risque de contenir des données personnelles. Le Gold conserve la filiation vers le lot Silver sans recopier ce texte.

## Split et transformations apprises

Le Gold canonique n'est pas splitté : `split_assignment = UNASSIGNED`. Les colonnes d'éligibilité, rang temporel, fenêtre cible et épisode de panne permettront de choisir ultérieurement un split. `OneHotEncoder`, imputation apprise et `RobustScaler` seront ajustés sur le train uniquement. Aucun encodage, scaler, SMOTE ou label futur n'est matérialisé comme feature dans ce Parquet.

Nombre de features numériques candidates : {len(numeric_features)}.
""",
        encoding="utf-8",
    )


def generate_gold() -> Path:
    GOLD_DIRECTORY.mkdir(parents=True, exist_ok=True)
    GOLD_ARTIFACT_DIRECTORY.mkdir(parents=True, exist_ok=True)
    telemetry = load_silver("telemetry", ["measured_at_utc"])
    machines = load_silver("machine")
    incidents = load_silver("releves_incidents", ["incident_at_utc"])
    maintenance = load_silver("maintenance", ["maintenance_at_utc"])

    gold = telemetry[[
        "batch_id",
        "bronze_row_sha256",
        "machine_id",
        "measured_at_utc",
        "temperature_c",
        "pressure_bar",
        "voltage_mean_v",
        "rotation_mean_rpm",
        "pieces_produced",
        "statistical_outlier",
        "unit_scale_review_required",
    ]].rename(columns={"machine_id": "machine_code", "measured_at_utc": "predicted_at", "batch_id": "silver_batch_id"})
    machine_columns = ["machine_code", "model", "production_line", "location", "criticality", "max_hourly_capacity_pieces"]
    gold = gold.merge(machines[machine_columns], on="machine_code", how="left", validate="many_to_one")
    gold["utilization_ratio"] = pd.to_numeric(gold["pieces_produced"], errors="coerce") / pd.to_numeric(gold["max_hourly_capacity_pieces"], errors="coerce")
    gold["feature_window_start_inclusive"] = gold["predicted_at"] - pd.Timedelta(hours=FEATURE_WINDOW_HOURS)
    gold["feature_window_end_exclusive"] = gold["predicted_at"]
    gold, rolling_features = add_rolling_features(gold)
    gold, time_features = add_time_features(gold)
    gold, context_features = add_historical_context(gold, incidents, maintenance)
    events = confirmed_failure_events(incidents, maintenance)
    gold = add_labels(gold, events)
    gold = add_eligibility_and_split_markers(gold)
    gold["prediction_id"] = [stable_prediction_id(machine, timestamp) for machine, timestamp in zip(gold["machine_code"], gold["predicted_at"])]
    gold["gold_contract_version"] = GOLD_CONTRACT_VERSION
    gold["gold_pipeline_version"] = GOLD_PIPELINE_VERSION

    numeric_features = rolling_features + time_features + context_features + STATIC_NUMERIC_FEATURES
    ordered = [
        "prediction_id", "machine_code", "predicted_at", "feature_window_start_inclusive", "feature_window_end_exclusive",
        "target_window_start_exclusive", "target_window_end_inclusive", "label_available_at", "label", "label_status",
        "confirmed_failure_event_id", "confirmed_failure_at_utc", "supervised_eligible", "split_eligible", "split_assignment",
        "split_exclusion_reason", "chronological_rank", "machine_chronological_rank", "silver_batch_id", "bronze_row_sha256",
        "gold_contract_version", "gold_pipeline_version",
    ] + CATEGORICAL_FEATURES[1:] + STATIC_NUMERIC_FEATURES + numeric_features[:-1]
    ordered = list(dict.fromkeys(ordered))
    remaining = [column for column in gold.columns if column not in ordered and column not in BASE_MEASURES]
    gold = gold[ordered + remaining].sort_values(["predicted_at", "machine_code", "prediction_id"]).reset_index(drop=True)
    if gold["prediction_id"].duplicated().any():
        raise ValueError("prediction_id must be unique")
    if gold.duplicated(["machine_code", "predicted_at"]).any():
        raise ValueError("Gold grain machine_code + predicted_at must be unique")
    if not set(gold["label"].dropna().astype(int)).issubset({0, 1}):
        raise ValueError("Gold labels must be 0, 1 or null")
    if not gold["split_assignment"].astype(str).eq("UNASSIGNED").all():
        raise ValueError("Canonical Gold must remain unsplit")

    gold.to_parquet(GOLD_PATH, engine="pyarrow", index=False, compression="zstd")
    reloaded = pd.read_parquet(GOLD_PATH, engine="pyarrow")
    if reloaded.shape != gold.shape or reloaded.columns.tolist() != gold.columns.tolist():
        raise ValueError("Parquet round-trip validation failed")

    dictionary_path = GOLD_ARTIFACT_DIRECTORY / f"{SILVER_BATCH_ID}__gold_dictionary.csv"
    build_dictionary(CATEGORICAL_FEATURES + STATIC_NUMERIC_FEATURES + numeric_features, dictionary_path)
    contract_path = GOLD_ARTIFACT_DIRECTORY / f"{SILVER_BATCH_ID}__gold_contract.md"
    write_contract(contract_path, numeric_features)
    events_path = GOLD_ARTIFACT_DIRECTORY / f"{SILVER_BATCH_ID}__confirmed_failure_events.csv"
    events.to_csv(events_path, index=False, encoding="utf-8", date_format="%Y-%m-%dT%H:%M:%SZ")

    preprocessing_plan = {
        "status": "NOT_FITTED_NO_SPLIT_SELECTED",
        "numeric_features": numeric_features,
        "categorical_features": CATEGORICAL_FEATURES,
        "identifier_columns_not_features": ["prediction_id"],
        "target_and_future_columns_prohibited": ["label", "label_status", "confirmed_failure_event_id", "confirmed_failure_at_utc", "target_window_start_exclusive", "target_window_end_inclusive", "label_available_at"],
        "excluded_columns": {"comments": "free text and personal-data risk", "is_active": "constant", "max_daily_capacity": "99.98% correlated with hourly capacity", "silver_estimates": "retrospective interpolation may see the future"},
        "future_pipeline": {"numeric": ["train-only imputation", "RobustScaler fitted on train only"], "categorical": ["OneHotEncoder(handle_unknown='ignore') fitted on train only"], "machine_policy": "machine_code is a feature for the known fleet; retrain when a new machine is introduced", "smote": "not part of canonical Gold and not enabled by default"},
    }
    plan_path = GOLD_ARTIFACT_DIRECTORY / f"{SILVER_BATCH_ID}__preprocessing_plan.json"
    plan_path.write_text(json.dumps(preprocessing_plan, ensure_ascii=False, indent=2), encoding="utf-8")

    report = {
        "status": "SUCCESS",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "gold_path": str(GOLD_PATH.resolve()),
        "gold_sha256": sha256_file(GOLD_PATH),
        "rows": len(gold),
        "columns": len(gold.columns),
        "machines": int(gold["machine_code"].nunique()),
        "time_min": gold["predicted_at"].min().isoformat(),
        "time_max": gold["predicted_at"].max().isoformat(),
        "confirmed_failure_events": len(events),
        "positive_rows": int(gold["label"].eq(1).sum()),
        "negative_rows": int(gold["label"].eq(0).sum()),
        "unknown_rows": int(gold["label"].isna().sum()),
        "supervised_eligible_rows": int(gold["supervised_eligible"].sum()),
        "split_assignment": gold["split_assignment"].astype(str).value_counts().to_dict(),
        "assumptions_pending_business_confirmation": ["Maximum declaration delay is one hour.", "All timestamps are UTC.", "pieces_produced represents production load and values above nominal capacity may represent over-utilization."],
        "leakage_controls": ["All rolling features use [t-6h,t).", "Silver retrospective imputations are excluded.", "Future label metadata is prohibited as a feature.", "No encoder, scaler or learned imputer is fitted before split selection."],
        "inputs": {name: {"path": str((SILVER_DIRECTORY / f"{SILVER_BATCH_ID}__{name}_silver.csv").resolve()), "sha256": sha256_file(SILVER_DIRECTORY / f"{SILVER_BATCH_ID}__{name}_silver.csv")} for name in ["telemetry", "machine", "releves_incidents", "maintenance"]},
    }
    report_path = GOLD_ARTIFACT_DIRECTORY / f"{SILVER_BATCH_ID}__gold_quality_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    quality_markdown_path = GOLD_ARTIFACT_DIRECTORY / f"{SILVER_BATCH_ID}__gold_quality_report.md"
    quality_markdown_path.write_text(
        f"""# Rapport qualité Gold — {SILVER_BATCH_ID}

## Résultat

| Contrôle | Résultat |
| --- | ---: |
| Lignes | {len(gold):,} |
| Colonnes | {len(gold.columns)} |
| Machines uniques | {gold['machine_code'].nunique()} |
| Pannes confirmées indépendantes | {len(events)} |
| Lignes positives | {gold['label'].eq(1).sum():,} |
| Lignes négatives mûres | {gold['label'].eq(0).sum():,} |
| Labels inconnus en fin de période | {gold['label'].isna().sum():,} |
| Lignes éligibles à un futur split | {gold['supervised_eligible'].sum():,} |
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
""",
        encoding="utf-8",
    )
    split_note_path = GOLD_ARTIFACT_DIRECTORY / f"{SILVER_BATCH_ID}__split_marking_note.md"
    split_note_path.write_text(
        """# Marquage des futurs splits

Le Gold canonique ne choisit aucune partition. Les colonnes suivantes permettent de décider ultérieurement :

- `split_assignment` : `UNASSIGNED`, puis éventuellement `TRAIN`, `VALIDATION`, `TEST` ou `EXCLUDED` ;
- `split_eligible` et `split_exclusion_reason` ;
- `chronological_rank` et `machine_chronological_rank` ;
- bornes des fenêtres de features et de cible ;
- `confirmed_failure_event_id`, réservé à l'audit et au groupement des épisodes, jamais aux features.

Trois stratégies pourront être comparées sans reconstruire le Gold : ratio de lignes 70/15/15, découpage chronologique tenant compte des 25 incidents, ou stratégie métier non chronologique fondée sur l'absence de vieillissement significatif. Le choix et toute purge devront produire un manifeste séparé ; aucune de ces stratégies n'est appliquée dans cette version.
""",
        encoding="utf-8",
    )
    manifest = {
        "gold_contract_version": GOLD_CONTRACT_VERSION,
        "gold_pipeline_version": GOLD_PIPELINE_VERSION,
        "files": [
            {"path": str(path.resolve()), "sha256": sha256_file(path), "size_bytes": path.stat().st_size}
            for path in [GOLD_PATH, dictionary_path, contract_path, events_path, plan_path, report_path, quality_markdown_path, split_note_path]
        ],
    }
    manifest_path = GOLD_ARTIFACT_DIRECTORY / f"{SILVER_BATCH_ID}__gold_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return GOLD_PATH


def main() -> None:
    path = generate_gold()
    print(f"Gold generated: {path.resolve()}")


if __name__ == "__main__":
    main()
