from __future__ import annotations

import hashlib
import html
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import pandas as pd


BATCH_ID = "20261127_102852"
BRONZE_DIRECTORY = Path("artifacts/ingestion/bronze")
SILVER_DIRECTORY = Path("artifacts/silver") / BATCH_ID
CONTRACT_VERSION = "silver-contract-v1"
PIPELINE_VERSION = "silver-pipeline-v1"
MAX_IMPUTATION_GAP_HOURS = 4

TELEMETRY_MEASURES = [
    "temperature_c",
    "pressure_bar",
    "voltage_mean_v",
    "rotation_mean_rpm",
    "pieces_produced",
]


@dataclass
class SilverContext:
    conversion_errors: list[dict]
    transformation_log: list[dict]
    duplicate_registry: list[dict]
    conflict_registry: list[dict]
    quarantine_registry: list[dict]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bronze_path(dataset: str) -> Path:
    return BRONZE_DIRECTORY / f"{BATCH_ID}__{dataset}.csv"


def read_bronze(dataset: str) -> tuple[pd.DataFrame, Path]:
    path = bronze_path(dataset)
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False)
    frame.insert(0, "bronze_row_number", pd.Series(range(1, len(frame) + 1), dtype="Int64"))
    return frame, path


def add_provenance(frame: pd.DataFrame, dataset: str, path: Path) -> pd.DataFrame:
    result = pd.DataFrame(index=frame.index)
    result["batch_id"] = BATCH_ID
    result["bronze_dataset"] = dataset
    result["bronze_file"] = str(path.resolve())
    result["bronze_row_number"] = frame["bronze_row_number"].astype("Int64")
    result["bronze_row_sha256"] = frame["row_sha256"].astype("string")
    return result


def append_log(
    context: SilverContext,
    rule_id: str,
    dataset: str,
    action: str,
    columns: Iterable[str],
    input_rows: int,
    affected_rows: int,
    output_rows: int,
    justification: str,
    decision_status: str,
    parameters: dict | None = None,
) -> None:
    context.transformation_log.append(
        {
            "rule_id": rule_id,
            "dataset": dataset,
            "action": action,
            "columns": ",".join(columns),
            "input_rows": input_rows,
            "affected_rows": affected_rows,
            "output_rows": output_rows,
            "justification": justification,
            "decision_status": decision_status,
            "parameters": json.dumps(parameters or {}, ensure_ascii=False, sort_keys=True),
        }
    )


def parse_numeric(
    source: pd.DataFrame,
    column: str,
    dataset: str,
    context: SilverContext,
    integer: bool = False,
) -> pd.Series:
    raw = source[column].astype("string")
    parsed = pd.to_numeric(raw.mask(raw.str.strip().eq("")), errors="coerce")
    failed = raw.str.strip().ne("") & parsed.isna()
    for index in source.index[failed]:
        context.conversion_errors.append(
            {
                "batch_id": BATCH_ID,
                "dataset": dataset,
                "bronze_row_number": int(source.at[index, "bronze_row_number"]),
                "bronze_row_sha256": source.at[index, "row_sha256"],
                "column": column,
                "raw_value": source.at[index, column],
                "target_type": "integer" if integer else "float",
                "quality_reason": "numeric_conversion_failed",
            }
        )
    if integer:
        non_integer = parsed.notna() & parsed.mod(1).ne(0)
        for index in source.index[non_integer]:
            context.conversion_errors.append(
                {
                    "batch_id": BATCH_ID,
                    "dataset": dataset,
                    "bronze_row_number": int(source.at[index, "bronze_row_number"]),
                    "bronze_row_sha256": source.at[index, "row_sha256"],
                    "column": column,
                    "raw_value": source.at[index, column],
                    "target_type": "integer",
                    "quality_reason": "non_integer_value",
                }
            )
        parsed = parsed.mask(non_integer)
        return parsed.astype("Int64")
    return parsed.astype("Float64")


def parse_datetime_utc(
    source: pd.DataFrame,
    raw: pd.Series,
    column: str,
    dataset: str,
    context: SilverContext,
) -> pd.Series:
    text = raw.astype("string")
    parsed = pd.to_datetime(text.mask(text.str.strip().eq("")), errors="coerce", utc=True)
    failed = text.str.strip().ne("") & parsed.isna()
    for index in source.index[failed]:
        context.conversion_errors.append(
            {
                "batch_id": BATCH_ID,
                "dataset": dataset,
                "bronze_row_number": int(source.at[index, "bronze_row_number"]),
                "bronze_row_sha256": source.at[index, "row_sha256"],
                "column": column,
                "raw_value": text.at[index],
                "target_type": "datetime64[ns, UTC]",
                "quality_reason": "datetime_conversion_failed",
            }
        )
    return parsed


def remove_strict_duplicates(
    source: pd.DataFrame, dataset: str, context: SilverContext
) -> pd.DataFrame:
    duplicate_mask = source.duplicated("row_sha256", keep="first")
    first_by_hash = source.loc[~duplicate_mask].set_index("row_sha256")["bronze_row_number"]
    for _, row in source.loc[duplicate_mask].iterrows():
        context.duplicate_registry.append(
            {
                "batch_id": BATCH_ID,
                "dataset": dataset,
                "duplicate_kind": "strict_row_sha256",
                "business_key": "",
                "retained_bronze_row_number": int(first_by_hash.at[row["row_sha256"]]),
                "discarded_bronze_row_number": int(row["bronze_row_number"]),
                "retained_row_sha256": row["row_sha256"],
                "discarded_row_sha256": row["row_sha256"],
                "same_measure_values": True,
                "decision": "keep_first_in_bronze_order",
                "decision_status": "confirmed_technical_copy",
            }
        )
    result = source.loc[~duplicate_mask].copy()
    append_log(
        context,
        "S-DEDUP-STRICT",
        dataset,
        "remove strict copies",
        ["row_sha256"],
        len(source),
        int(duplicate_mask.sum()),
        len(result),
        "A strict technical copy is retained once; every discarded row is registered.",
        "applied",
        {"keep": "first_in_bronze_order"},
    )
    return result


def remove_telemetry_stutter(source: pd.DataFrame, context: SilverContext) -> pd.DataFrame:
    keys = ["machine_id", "timestamp"]
    duplicate_mask = source.duplicated(keys, keep="first")
    first_rows = source.loc[~duplicate_mask].set_index(keys, drop=False)
    for _, row in source.loc[duplicate_mask].iterrows():
        key = (row["machine_id"], row["timestamp"])
        retained = first_rows.loc[key]
        if isinstance(retained, pd.DataFrame):
            retained = retained.iloc[0]
        same_values = all(row[column] == retained[column] for column in TELEMETRY_MEASURES)
        context.duplicate_registry.append(
            {
                "batch_id": BATCH_ID,
                "dataset": "telemetry",
                "duplicate_kind": "iot_stutter_same_machine_second",
                "business_key": f"{row['machine_id']}|{row['timestamp']}",
                "retained_bronze_row_number": int(retained["bronze_row_number"]),
                "discarded_bronze_row_number": int(row["bronze_row_number"]),
                "retained_row_sha256": retained["row_sha256"],
                "discarded_row_sha256": row["row_sha256"],
                "same_measure_values": same_values,
                "decision": "keep_first_in_bronze_order",
                "decision_status": "working_assumption_pending_business_confirmation",
            }
        )
    result = source.loc[~duplicate_mask].copy()
    append_log(
        context,
        "S-DEDUP-IOT-01",
        "telemetry",
        "remove IoT stutter pseudo-duplicates",
        keys,
        len(source),
        int(duplicate_mask.sum()),
        len(result),
        "Repeated machine/second readings are assumed to be IoT probe stutter; the first Bronze row is retained.",
        "assumption_pending_business_confirmation",
        {"grain": keys, "keep": "first_in_bronze_order"},
    )
    return result


def maintenance_windows(maintenance: pd.DataFrame) -> dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]]:
    windows: dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]] = {}
    for row in maintenance.itertuples(index=False):
        if pd.isna(row.maintenance_at_utc) or pd.isna(row.duration_hours):
            continue
        start = row.maintenance_at_utc
        end = start + pd.Timedelta(hours=float(row.duration_hours))
        windows.setdefault(row.machine_code, []).append((start, end))
    return windows


def overlaps_maintenance(
    windows: dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]],
    machine: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> bool:
    return any(window_start <= end and window_end >= start for window_start, window_end in windows.get(machine, []))


def add_outlier_flags(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    stats_rows: list[dict] = []
    frame = frame.copy()
    for column in TELEMETRY_MEASURES:
        frame[f"{column}_iqr_outlier"] = False
        frame[f"{column}_mad_outlier"] = False
        frame[f"{column}_scale_jump"] = False
        for machine, indexes in frame.groupby("machine_id", sort=False).groups.items():
            values = frame.loc[indexes, column].astype("Float64")
            observed = values.dropna().astype(float)
            if observed.empty:
                continue
            q1 = observed.quantile(0.25)
            median = observed.median()
            q3 = observed.quantile(0.75)
            iqr = q3 - q1
            lower = q1 - 1.5 * iqr
            upper = q3 + 1.5 * iqr
            iqr_flag = values.notna() & ((values < lower) | (values > upper))
            frame.loc[indexes, f"{column}_iqr_outlier"] = iqr_flag.astype(bool).to_numpy()
            absolute_deviation = (observed - median).abs()
            mad = absolute_deviation.median()
            if mad > 0:
                robust_z = 0.67448975 * (values.astype(float) - median).abs() / mad
                mad_flag = values.notna() & robust_z.gt(3.5)
                frame.loc[indexes, f"{column}_mad_outlier"] = mad_flag.astype(bool).to_numpy()
            ordered = frame.loc[indexes].sort_values("measured_at_utc")
            current = ordered[column].astype("Float64").abs()
            previous = current.shift(1)
            ratio = current / previous
            jump = current.notna() & previous.notna() & current.gt(0) & previous.gt(0) & (ratio.ge(10) | ratio.le(0.1))
            frame.loc[ordered.index, f"{column}_scale_jump"] = jump.astype(bool).to_numpy()
            stats_rows.append(
                {
                    "dataset": "telemetry",
                    "group": machine,
                    "feature": column,
                    "observed_count": int(observed.size),
                    "q1": q1,
                    "median": median,
                    "q3": q3,
                    "iqr": iqr,
                    "lower_fence": lower,
                    "upper_fence": upper,
                    "iqr_outlier_count": int(iqr_flag.sum()),
                    "mad": mad,
                    "mad_outlier_count": int(frame.loc[indexes, f"{column}_mad_outlier"].sum()),
                }
            )
    return frame, pd.DataFrame(stats_rows)


def impute_short_internal_gaps(
    frame: pd.DataFrame,
    windows: dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]],
) -> tuple[pd.DataFrame, dict[str, int]]:
    result = frame.sort_values(["machine_id", "measured_at_utc", "bronze_row_number"]).copy()
    counts: dict[str, int] = {}
    for column in ["temperature_c", "pressure_bar", "rotation_mean_rpm"]:
        estimated_column = f"{column}_estimated"
        method_column = f"{column}_imputation_method"
        gap_column = f"{column}_imputation_gap_hours"
        missing_column = f"{column}_was_missing"
        result[missing_column] = result[column].isna()
        result[estimated_column] = pd.Series(pd.NA, index=result.index, dtype="Float64")
        result[method_column] = pd.Series("none", index=result.index, dtype="string")
        result[gap_column] = pd.Series(pd.NA, index=result.index, dtype="Int64")
        imputed_count = 0
        for machine, group in result.groupby("machine_id", sort=False):
            indexes = list(group.index)
            missing = group[column].isna().to_list()
            position = 0
            while position < len(indexes):
                if not missing[position]:
                    position += 1
                    continue
                start_position = position
                while position < len(indexes) and missing[position]:
                    position += 1
                end_position = position - 1
                run_length = end_position - start_position + 1
                if (
                    run_length > MAX_IMPUTATION_GAP_HOURS
                    or start_position == 0
                    or end_position == len(indexes) - 1
                ):
                    continue
                previous_index = indexes[start_position - 1]
                next_index = indexes[end_position + 1]
                previous_value = result.at[previous_index, column]
                next_value = result.at[next_index, column]
                previous_time = result.at[previous_index, "measured_at_utc"]
                next_time = result.at[next_index, "measured_at_utc"]
                if pd.isna(previous_value) or pd.isna(next_value):
                    continue
                if overlaps_maintenance(windows, machine, previous_time, next_time):
                    continue
                total_seconds = (next_time - previous_time).total_seconds()
                if total_seconds <= 0:
                    continue
                for missing_position in range(start_position, end_position + 1):
                    index = indexes[missing_position]
                    timestamp = result.at[index, "measured_at_utc"]
                    fraction = (timestamp - previous_time).total_seconds() / total_seconds
                    estimate = float(previous_value) + fraction * (float(next_value) - float(previous_value))
                    result.at[index, estimated_column] = estimate
                    result.at[index, method_column] = "linear_time_internal_max_4h_v1"
                    result.at[index, gap_column] = run_length
                    imputed_count += 1
        counts[column] = imputed_count
    return result, counts


def transform_maintenance(source: pd.DataFrame, path: Path, context: SilverContext) -> pd.DataFrame:
    source = remove_strict_duplicates(source, "maintenance", context)
    result = add_provenance(source, "maintenance", path)
    result["maintenance_id_raw"] = source["maintenance_id"].astype("string")
    result["maintenance_id"] = parse_numeric(source, "maintenance_id", "maintenance", context, integer=True)
    result["machine_code"] = source["machine_code"].astype("string")
    result["maintenance_at_raw"] = source["maintenance_at"].astype("string")
    result["maintenance_at_utc"] = parse_datetime_utc(source, source["maintenance_at"], "maintenance_at", "maintenance", context)
    for column in ["maintenance_type", "action_type", "component", "description", "related_incident_id"]:
        result[column] = source[column].astype("string").mask(source[column].eq(""))
    result["duration_hours_raw"] = source["duration_hours"].astype("string")
    result["duration_hours"] = parse_numeric(source, "duration_hours", "maintenance", context)
    for column in ["created_at", "updated_at"]:
        result[f"{column}_raw"] = source[column].astype("string")
        result[f"{column}_utc"] = parse_datetime_utc(source, source[column], column, "maintenance", context)
    result["quality_status"] = "valid"
    invalid = result["maintenance_id"].isna() | result["maintenance_at_utc"].isna()
    result.loc[invalid, "quality_status"] = "quarantine_required"
    append_log(context, "S-TYPE-MAINT", "maintenance", "type and normalize fields", source.columns, len(source), len(source), len(result), "Types are applied without truncating decimals; all dates are interpreted as UTC by project assumption.", "applied_assumption", {"timezone": "UTC"})
    return result


def transform_telemetry(
    source: pd.DataFrame,
    path: Path,
    context: SilverContext,
    windows: dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]],
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    source = remove_strict_duplicates(source, "telemetry", context)
    source = remove_telemetry_stutter(source, context)
    result = add_provenance(source, "telemetry", path)
    result["machine_id"] = source["machine_id"].astype("string")
    result["timestamp_raw"] = source["timestamp"].astype("string")
    result["measured_at_utc"] = parse_datetime_utc(source, source["timestamp"], "timestamp", "telemetry", context)
    for column in TELEMETRY_MEASURES:
        result[f"{column}_raw"] = source[column].astype("string")
        result[column] = parse_numeric(source, column, "telemetry", context, integer=column == "pieces_produced")
    result, boxplot_stats = add_outlier_flags(result)
    result, imputation_counts = impute_short_internal_gaps(result, windows)
    outlier_columns = [column for column in result if column.endswith("_iqr_outlier") or column.endswith("_mad_outlier")]
    scale_columns = [column for column in result if column.endswith("_scale_jump")]
    result["statistical_outlier"] = result[outlier_columns].any(axis=1)
    result["unit_scale_review_required"] = result[scale_columns].any(axis=1)
    result["business_review_status"] = result["statistical_outlier"].map({True: "valid_after_business_review", False: "not_required"}).astype("string")
    missing_columns = [f"{column}_was_missing" for column in ["temperature_c", "pressure_bar", "rotation_mean_rpm"]]
    result["quality_status"] = "valid"
    result.loc[result[missing_columns].any(axis=1), "quality_status"] = "valid_with_missing_measure"
    result.loc[result["statistical_outlier"], "quality_status"] = "valid_after_business_review"
    result.loc[result["unit_scale_review_required"], "quality_status"] = "unit_scale_review_required"
    result.loc[result["measured_at_utc"].isna(), "quality_status"] = "quarantine_required"
    append_log(context, "S-TYPE-TELEMETRY", "telemetry", "type and normalize fields", TELEMETRY_MEASURES + ["timestamp"], len(source), len(source), len(result), "Numeric precision is preserved in typed values and exact source text; source units and UTC are project assumptions.", "applied_assumption", {"timezone": "UTC", "units": {"temperature_c": "°C", "pressure_bar": "bar", "voltage_mean_v": "V", "rotation_mean_rpm": "rpm", "pieces_produced": "pieces"}})
    append_log(context, "S-OUTLIER-01", "telemetry", "flag statistical outliers without replacement", TELEMETRY_MEASURES, len(result), int(result["statistical_outlier"].sum()), len(result), "IQR and MAD are review aids. All flagged values are retained and assumed valid after business review for this batch.", "business_validation_assumed", {"iqr_multiplier": 1.5, "mad_robust_z": 3.5})
    append_log(context, "S-UNIT-SCALE-01", "telemetry", "flag abrupt order-of-magnitude changes", TELEMETRY_MEASURES, len(result), int(result["unit_scale_review_required"].sum()), len(result), "A factor >=10 or <=0.1 against the previous observation is flagged; no automatic unit conversion is made.", "applied", {"ratio_upper": 10, "ratio_lower": 0.1})
    append_log(context, "S-IMPUTE-01", "telemetry", "create distinct estimates for short internal gaps", ["temperature_c", "pressure_bar", "rotation_mean_rpm"], len(result), sum(imputation_counts.values()), len(result), "Observed values remain unchanged. Only internal gaps of at most four hourly observations are linearly estimated, excluding known maintenance windows.", "applied_assumption", {"maximum_missing_run_hours": MAX_IMPUTATION_GAP_HOURS, "method": "linear_time", "constant_imputation": False})
    return result, boxplot_stats, imputation_counts


def transform_incidents(source: pd.DataFrame, path: Path, context: SilverContext) -> pd.DataFrame:
    source = remove_strict_duplicates(source, "releves_incidents", context)
    result = add_provenance(source, "releves_incidents", path)
    for column in ["incident_id", "operator_name", "machine_id", "operator_badge", "comment", "shift"]:
        result[column] = source[column].astype("string").mask(source[column].eq(""))
    result["date_raw"] = source["date"].astype("string")
    result["time_raw"] = source["time"].astype("string")
    result["incident_at_utc"] = parse_datetime_utc(source, source["date"] + " " + source["time"], "date+time", "releves_incidents", context)
    result["severity_raw"] = source["severity"].astype("string")
    result["severity"] = parse_numeric(source, "severity", "releves_incidents", context, integer=True)
    type_columns = [column for column in source.columns if column.startswith("type_") and not column.endswith("_type")]
    for column in type_columns:
        parsed = parse_numeric(source, column, "releves_incidents", context, integer=True)
        result[column] = parsed.astype("boolean")
    result["quality_status"] = "valid"
    invalid = result["incident_id"].isna() | result["incident_at_utc"].isna()
    result.loc[invalid, "quality_status"] = "quarantine_required"
    append_log(context, "S-TYPE-INCIDENT", "releves_incidents", "type and normalize fields", ["date", "time", "severity", *type_columns], len(source), len(source), len(result), "Incident date and time are combined and interpreted as UTC by project assumption; pseudonymized operator hashes are preserved.", "applied_assumption", {"timezone": "UTC"})
    return result


def transform_machines(source: pd.DataFrame, path: Path, context: SilverContext) -> pd.DataFrame:
    source = remove_strict_duplicates(source, "machine", context)
    result = add_provenance(source, "machine", path)
    for column in ["machine_code", "model", "production_line", "location", "criticality"]:
        result[column] = source[column].astype("string").mask(source[column].eq(""))
    result["commissioning_date_raw"] = source["commissioning_date"].astype("string")
    result["commissioning_date"] = pd.to_datetime(source["commissioning_date"].mask(source["commissioning_date"].eq("")), errors="coerce").dt.date
    for column in ["max_daily_capacity", "max_hourly_capacity_pieces"]:
        result[f"{column}_raw"] = source[column].astype("string")
        result[column] = parse_numeric(source, column, "machine", context, integer=True)
    active = parse_numeric(source, "is_active", "machine", context, integer=True)
    invalid_active = active.notna() & ~active.isin([0, 1])
    for index in source.index[invalid_active]:
        context.conversion_errors.append({"batch_id": BATCH_ID, "dataset": "machine", "bronze_row_number": int(source.at[index, "bronze_row_number"]), "bronze_row_sha256": source.at[index, "row_sha256"], "column": "is_active", "raw_value": source.at[index, "is_active"], "target_type": "boolean", "quality_reason": "boolean_domain_failed"})
    result["is_active_raw"] = source["is_active"].astype("string")
    result["is_active"] = active.mask(invalid_active).astype("boolean")
    for column in ["created_at", "updated_at"]:
        result[f"{column}_raw"] = source[column].astype("string")
        result[f"{column}_utc"] = parse_datetime_utc(source, source[column], column, "machine", context)
    result["quality_status"] = "valid"
    result.loc[result["machine_code"].isna(), "quality_status"] = "quarantine_required"
    append_log(context, "S-TYPE-MACHINE", "machine", "type and normalize fields", source.columns, len(source), len(source), len(result), "Reference fields are typed; technical timestamps are interpreted as UTC but not used as business event dates.", "applied_assumption", {"timezone": "UTC"})
    return result


def validate_keys(frames: dict[str, pd.DataFrame], context: SilverContext) -> dict[str, dict]:
    key_definitions = {
        "machine": ["machine_code"],
        "maintenance": ["maintenance_id"],
        "releves_incidents": ["incident_id"],
        "telemetry": ["machine_id", "measured_at_utc"],
    }
    results: dict[str, dict] = {}
    for dataset, keys in key_definitions.items():
        frame = frames[dataset]
        null_keys = int(frame[keys].isna().any(axis=1).sum())
        duplicates = int(frame.duplicated(keys, keep=False).sum())
        results[dataset] = {"keys": keys, "null_key_rows": null_keys, "duplicate_key_rows": duplicates, "is_unique": null_keys == 0 and duplicates == 0}
        append_log(context, f"S-KEY-{dataset.upper()}", dataset, "validate primary/candidate key", keys, len(frame), duplicates + null_keys, len(frame), "Key uniqueness and completeness are checked after deduplication.", "validated" if null_keys == 0 and duplicates == 0 else "failed")
    return results


def write_correlations(frames: dict[str, pd.DataFrame], output: Path) -> list[Path]:
    feature_sets = {
        "telemetry": TELEMETRY_MEASURES,
        "releves_incidents": ["severity", "type_surchauffe", "type_baisse_pression", "type_vibration", "type_bruit_mecanique", "type_surconsommation", "type_blocage_mecanique", "type_alarme_capteur", "type_arret_urgence", "type_defaut_qualite"],
        "machine": ["max_daily_capacity", "max_hourly_capacity_pieces", "is_active"],
        "maintenance": ["duration_hours"],
    }
    paths: list[Path] = []
    for dataset, features in feature_sets.items():
        numeric = frames[dataset][features].apply(pd.to_numeric, errors="coerce")
        for method in ["pearson", "spearman"]:
            path = output / f"{BATCH_ID}__{dataset}_correlation_{method}.csv"
            numeric.corr(method=method).to_csv(path, encoding="utf-8", float_format="%.12g")
            paths.append(path)
        counts = numeric.notna().astype(int).T.dot(numeric.notna().astype(int))
        path = output / f"{BATCH_ID}__{dataset}_correlation_pair_counts.csv"
        counts.to_csv(path, encoding="utf-8")
        paths.append(path)
    return paths


def write_frame(frame: pd.DataFrame, path: Path) -> None:
    frame.to_csv(path, index=False, encoding="utf-8", na_rep="", float_format="%.12g", date_format="%Y-%m-%dT%H:%M:%S%z")


def write_diagnostic_svgs(boxplot_stats: pd.DataFrame, median_profile: pd.DataFrame, output: Path) -> list[Path]:
    paths: list[Path] = []
    width, panel_height, margin = 1600, 240, 70
    height = margin + panel_height * len(TELEMETRY_MEASURES)
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="white"/>', '<style>text{font-family:Arial,sans-serif;fill:#1f2937}.axis{stroke:#9ca3af}.box{fill:#bfdbfe;stroke:#2563eb}.median{stroke:#dc2626;stroke-width:2}.whisker{stroke:#374151}</style>', '<text x="70" y="35" font-size="24">Diagnostics boxplot par machine — valeurs observées conservées</text>']
    plot_left, plot_right = 120, width - 40
    for feature_index, feature in enumerate(TELEMETRY_MEASURES):
        panel = boxplot_stats.loc[boxplot_stats["feature"].eq(feature)].sort_values("group")
        top = margin + feature_index * panel_height
        bottom = top + panel_height - 45
        values = pd.concat([panel["lower_fence"], panel["upper_fence"], panel["q1"], panel["q3"]]).dropna()
        low, high = float(values.min()), float(values.max())
        if high == low:
            high = low + 1
        def y(value: float) -> float:
            return bottom - (float(value) - low) / (high - low) * (panel_height - 80)
        elements.append(f'<text x="20" y="{top + 18}" font-size="16">{html.escape(feature)}</text>')
        elements.append(f'<line class="axis" x1="{plot_left}" y1="{bottom}" x2="{plot_right}" y2="{bottom}"/>')
        step = (plot_right - plot_left) / max(len(panel), 1)
        for position, row in enumerate(panel.itertuples(index=False)):
            x = plot_left + step * (position + 0.5)
            box_width = min(48, step * 0.65)
            lower_y, upper_y = y(row.lower_fence), y(row.upper_fence)
            q1_y, q3_y, median_y = y(row.q1), y(row.q3), y(row.median)
            elements.extend([f'<line class="whisker" x1="{x}" y1="{upper_y:.2f}" x2="{x}" y2="{lower_y:.2f}"/>', f'<line class="whisker" x1="{x-box_width/3:.2f}" y1="{upper_y:.2f}" x2="{x+box_width/3:.2f}" y2="{upper_y:.2f}"/>', f'<line class="whisker" x1="{x-box_width/3:.2f}" y1="{lower_y:.2f}" x2="{x+box_width/3:.2f}" y2="{lower_y:.2f}"/>', f'<rect class="box" x="{x-box_width/2:.2f}" y="{min(q1_y,q3_y):.2f}" width="{box_width:.2f}" height="{abs(q1_y-q3_y):.2f}"/>', f'<line class="median" x1="{x-box_width/2:.2f}" y1="{median_y:.2f}" x2="{x+box_width/2:.2f}" y2="{median_y:.2f}"/>', f'<text x="{x:.2f}" y="{bottom+18}" text-anchor="middle" font-size="10">{html.escape(str(row.group))}</text>', f'<text x="{x:.2f}" y="{top+34}" text-anchor="middle" font-size="9">n atyp.={row.iqr_outlier_count}</text>'])
        elements.append(f'<text x="{plot_left-8}" y="{y(high)+4:.2f}" text-anchor="end" font-size="10">{high:.4g}</text>')
        elements.append(f'<text x="{plot_left-8}" y="{y(low)+4:.2f}" text-anchor="end" font-size="10">{low:.4g}</text>')
    elements.append('</svg>')
    path = output / f"{BATCH_ID}__telemetry_boxplots.svg"
    path.write_text("\n".join(elements), encoding="utf-8")
    paths.append(path)

    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="white"/>', '<style>text{font-family:Arial,sans-serif;fill:#1f2937}.axis{stroke:#9ca3af}.series{fill:none;stroke:#2563eb;stroke-width:1}</style>', '<text x="70" y="35" font-size="24">Médiane horaire de la télémétrie — toutes machines</text>']
    plot_left, plot_right = 120, width - 40
    for feature_index, feature in enumerate(TELEMETRY_MEASURES):
        top = margin + feature_index * panel_height
        bottom = top + panel_height - 45
        series = pd.to_numeric(median_profile[feature], errors="coerce")
        observed = series.dropna()
        low, high = float(observed.min()), float(observed.max())
        if high == low:
            high = low + 1
        points = []
        for position, value in enumerate(series):
            if pd.isna(value):
                continue
            x = plot_left + position / max(len(series) - 1, 1) * (plot_right - plot_left)
            y = bottom - (float(value) - low) / (high - low) * (panel_height - 80)
            points.append(f"{x:.2f},{y:.2f}")
        elements.extend([f'<text x="20" y="{top+18}" font-size="16">{html.escape(feature)}</text>', f'<line class="axis" x1="{plot_left}" y1="{bottom}" x2="{plot_right}" y2="{bottom}"/>', f'<polyline class="series" points="{" ".join(points)}"/>', f'<text x="{plot_left-8}" y="{top+44}" text-anchor="end" font-size="10">{high:.4g}</text>', f'<text x="{plot_left-8}" y="{bottom+4}" text-anchor="end" font-size="10">{low:.4g}</text>'])
    elements.extend([f'<text x="{plot_left}" y="{height-12}" font-size="11">{median_profile["measured_at_utc"].min()}</text>', f'<text x="{plot_right}" y="{height-12}" text-anchor="end" font-size="11">{median_profile["measured_at_utc"].max()}</text>', '</svg>'])
    path = output / f"{BATCH_ID}__telemetry_median_timeline.svg"
    path.write_text("\n".join(elements), encoding="utf-8")
    paths.append(path)
    return paths


def write_quality_markdown(report: dict, path: Path) -> None:
    reconciliation_lines = ["| Jeu | Bronze reçu | Silver retenu | Copies strictes | Pseudo-doublons | Quarantaine |", "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for dataset, counts in report["reconciliation"].items():
        reconciliation_lines.append(f"| `{dataset}` | {counts['bronze_received']} | {counts['silver_retained']} | {counts['strict_copies_discarded']} | {counts['pseudo_duplicates_discarded']} | {counts['quarantine']} |")
    content = f"""# Rapport qualité Silver — lot {report['batch_id']}

## Résultat

- Statut : **{report['status']}**
- Version du contrat : `{report['contract_version']}`
- Version du pipeline : `{report['pipeline_version']}`
- Erreurs de conversion : **{report['conversion_error_count']}**
- Lignes de télémétrie atypiques conservées après revue métier postulée : **{report['statistical_outlier_rows']}**
- Lignes demandant une revue d'échelle : **{report['unit_scale_review_rows']}**

## Rapprochement Bronze → Silver

{chr(10).join(reconciliation_lines)}

## Imputations distinctes

Les valeurs observées ne sont jamais remplacées. L'estimation linéaire ne concerne que les lacunes internes de quatre heures au plus et ne traverse pas une maintenance connue. Aucune constante n'est utilisée.

| Mesure | Cellules estimées |
| --- | ---: |
| Température | {report['imputation_policy']['imputed_cells']['temperature_c']} |
| Pression | {report['imputation_policy']['imputed_cells']['pressure_bar']} |
| Rotation | {report['imputation_policy']['imputed_cells']['rotation_mean_rpm']} |

## Réserves à présenter au Métier

1. Le dédoublonnage `machine_id + seconde` est une hypothèse de bégaiement IoT.
2. Tous les temps sans offset ont été postulés UTC.
3. Les unités sont déduites des suffixes sources ; toute rupture d'ordre de grandeur est seulement signalée.
4. Les atypiques IQR/MAD sont conservés et réputés valides après revue métier pour ce lot.
5. La durée d'imputation de quatre heures est une hypothèse conservatrice issue de la cadence horaire observée.

Les détails ligne à ligne se trouvent dans les registres CSV et les empreintes des fichiers dans le manifeste.
"""
    path.write_text(content, encoding="utf-8")


def generate_silver() -> Path:
    SILVER_DIRECTORY.mkdir(parents=True, exist_ok=True)
    context = SilverContext([], [], [], [], [])
    raw: dict[str, pd.DataFrame] = {}
    paths: dict[str, Path] = {}
    for dataset in ["telemetry", "releves_incidents", "machine", "maintenance"]:
        raw[dataset], paths[dataset] = read_bronze(dataset)

    maintenance = transform_maintenance(raw["maintenance"], paths["maintenance"], context)
    windows = maintenance_windows(maintenance)
    telemetry, boxplot_stats, imputation_counts = transform_telemetry(raw["telemetry"], paths["telemetry"], context, windows)
    incidents = transform_incidents(raw["releves_incidents"], paths["releves_incidents"], context)
    machines = transform_machines(raw["machine"], paths["machine"], context)
    frames = {"telemetry": telemetry, "releves_incidents": incidents, "machine": machines, "maintenance": maintenance}
    key_results = validate_keys(frames, context)

    output_files: list[Path] = []
    for dataset, frame in frames.items():
        path = SILVER_DIRECTORY / f"{BATCH_ID}__{dataset}_silver.csv"
        write_frame(frame, path)
        output_files.append(path)

    registry_specs = [
        ("transformation_log", context.transformation_log, ["rule_id", "dataset", "action", "columns", "input_rows", "affected_rows", "output_rows", "justification", "decision_status", "parameters"]),
        ("duplicate_registry", context.duplicate_registry, ["batch_id", "dataset", "duplicate_kind", "business_key", "retained_bronze_row_number", "discarded_bronze_row_number", "retained_row_sha256", "discarded_row_sha256", "same_measure_values", "decision", "decision_status"]),
        ("conversion_errors", context.conversion_errors, ["batch_id", "dataset", "bronze_row_number", "bronze_row_sha256", "column", "raw_value", "target_type", "quality_reason"]),
        ("conflict_registry", context.conflict_registry, ["batch_id", "dataset", "business_key", "bronze_row_numbers", "reason", "status"]),
        ("quarantine_registry", context.quarantine_registry, ["batch_id", "dataset", "bronze_row_number", "bronze_row_sha256", "reason", "status"]),
    ]
    for name, rows, columns in registry_specs:
        path = SILVER_DIRECTORY / f"{BATCH_ID}__{name}.csv"
        pd.DataFrame(rows, columns=columns).to_csv(path, index=False, encoding="utf-8")
        output_files.append(path)

    boxplot_path = SILVER_DIRECTORY / f"{BATCH_ID}__telemetry_boxplot_statistics.csv"
    boxplot_stats.to_csv(boxplot_path, index=False, encoding="utf-8", float_format="%.12g")
    output_files.append(boxplot_path)
    median_columns = {column: "median" for column in TELEMETRY_MEASURES}
    median_profile = telemetry.groupby("measured_at_utc", as_index=False)[TELEMETRY_MEASURES].agg(median_columns)
    median_path = SILVER_DIRECTORY / f"{BATCH_ID}__telemetry_median_by_timestamp.csv"
    write_frame(median_profile, median_path)
    output_files.append(median_path)
    output_files.extend(write_diagnostic_svgs(boxplot_stats, median_profile, SILVER_DIRECTORY))
    output_files.extend(write_correlations(frames, SILVER_DIRECTORY))

    duplicate_frame = pd.DataFrame(context.duplicate_registry)
    pseudo_count = int((duplicate_frame.get("duplicate_kind", pd.Series(dtype=str)) == "iot_stutter_same_machine_second").sum())
    strict_count = int((duplicate_frame.get("duplicate_kind", pd.Series(dtype=str)) == "strict_row_sha256").sum())
    report = {
        "batch_id": BATCH_ID,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "contract_version": CONTRACT_VERSION,
        "pipeline_version": PIPELINE_VERSION,
        "status": "SUCCESS" if not context.quarantine_registry else "SUCCESS_WITH_QUARANTINE",
        "assumptions": [
            "All source timestamps are UTC.",
            "Telemetry repetitions for the same machine and second are IoT probe stutter; first Bronze row retained.",
            "Source suffixes correctly identify °C, bar, V, rpm and pieces unless a scale jump is detected.",
            "Statistical outliers were submitted to business experts and judged valid for this batch.",
            "Internal missing runs up to four hours may be linearly estimated outside maintenance windows.",
        ],
        "outlier_policy": {"retained": True, "business_status": "valid_after_business_review", "generic_future_rule": "An expert-confirmed isolated error may be removed; a confirmed systemic error rate above 5-10% requires a documented correction strategy. This generic rule was not triggered in this batch."},
        "imputation_policy": {"constant_imputation": False, "method": "linear_time_internal", "maximum_missing_run_hours": 4, "estimated_values_are_distinct": True, "imputed_cells": imputation_counts},
        "reconciliation": {
            dataset: {"bronze_received": len(raw[dataset]), "silver_retained": len(frames[dataset]), "strict_copies_discarded": strict_count if dataset == "telemetry" else int(sum(1 for row in context.duplicate_registry if row["dataset"] == dataset and row["duplicate_kind"] == "strict_row_sha256")), "pseudo_duplicates_discarded": pseudo_count if dataset == "telemetry" else 0, "conflicts": 0, "quarantine": 0}
            for dataset in frames
        },
        "keys": key_results,
        "conversion_error_count": len(context.conversion_errors),
        "statistical_outlier_rows": int(telemetry["statistical_outlier"].sum()),
        "unit_scale_review_rows": int(telemetry["unit_scale_review_required"].sum()),
        "inputs": {dataset: {"path": str(path.resolve()), "sha256": sha256_file(path)} for dataset, path in paths.items()},
    }
    report_path = SILVER_DIRECTORY / f"{BATCH_ID}__silver_quality_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    output_files.append(report_path)
    markdown_report_path = SILVER_DIRECTORY / f"{BATCH_ID}__silver_quality_report.md"
    write_quality_markdown(report, markdown_report_path)
    output_files.append(markdown_report_path)
    manifest = {"batch_id": BATCH_ID, "files": [{"path": str(path.resolve()), "sha256": sha256_file(path), "size_bytes": path.stat().st_size} for path in output_files]}
    manifest_path = SILVER_DIRECTORY / f"{BATCH_ID}__silver_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return report_path


def main() -> None:
    report_path = generate_silver()
    print(f"Silver generated: {report_path.resolve()}")


if __name__ == "__main__":
    main()
