#!/usr/bin/env python3
"""Build the Stage 2A v4 ED-enriched feature table and aggregate changelog."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd


BASE = Path(__file__).resolve().parents[2]
ED = BASE / "mimic-iv-ed-2.2" / "ed"
sys.path.insert(0, str(BASE / "scripts"))
from complaint_rules import PATTERN_SHA256, PATTERN_SOURCE, RULE_VERSION, is_sensitive
from ext_pe_time import parse_ext_pe_timestamp
from extract_ehr_features import (
    COMPLAINT_CATEGORIES,
    MEDICATION_CLASSES,
    MEDICATION_NAME_CLASSES,
    build_medication_lookup,
    medication_class,
    normalize_ascii,
    normalize_identifier,
)


OUT_DIR = Path(__file__).resolve().parent
V3 = BASE / "cohort" / "ehr_features.csv"
COHORT = BASE / "cohort" / "pe_cohort.csv"
CSV_OUT = OUT_DIR / "ehr_features_v4.csv"
PARQUET_OUT = OUT_DIR / "ehr_features_v4.parquet"
CHANGELOG = OUT_DIR / "ehr_features_v4_changelog.txt"

ED_VALUE_COLUMNS = [
    "temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "acuity",
    "ed_last_temperature", "ed_last_heartrate", "ed_last_resprate", "ed_last_o2sat",
    "ed_last_sbp", "ed_last_dbp", "ed_last_pain", "ed_last_rhythm",
    *[f"med_{name}" for name in MEDICATION_CLASSES],
    *[f"chief_{name}" for name in COMPLAINT_CATEGORIES],
    "chief_complaint_other",
    "n_pyxis_pre_index",
]
ED_MISSING_COLUMNS = [column for column in pd.read_csv(V3, nrows=0).columns if column.endswith("_missing") and column not in {"age_at_index_missing"}]
ED_ALL_COLUMNS = ED_VALUE_COLUMNS + ED_MISSING_COLUMNS


def qtext(values: pd.Series) -> str:
    values = pd.to_numeric(values, errors="coerce").dropna()
    if values.empty:
        return "n=0"
    q = values.quantile([0.25, 0.5, 0.75, 0.9, 0.95])
    return "n={:,}; p25={:.3f}; p50={:.3f}; p75={:.3f}; p90={:.3f}; p95={:.3f}".format(
        len(values), q[0.25], q[0.5], q[0.75], q[0.9], q[0.95]
    )


def load_base() -> tuple[pd.DataFrame, pd.DataFrame]:
    v3 = pd.read_csv(V3, dtype={"note_id": "string", "pe_label": "Int64", "split": "string"})
    cohort = pd.read_csv(
        COHORT,
        dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "ctpa_time": "string"},
    )
    cohort["index_time"] = cohort["ctpa_time"].map(parse_ext_pe_timestamp)
    return v3, cohort


def choose_stays(cohort: pd.DataFrame, edstays: pd.DataFrame) -> pd.DataFrame:
    candidates = cohort[["note_id", "subject_id", "hadm_id", "index_time"]].merge(edstays, on="subject_id", how="left")
    candidates = candidates[candidates["intime"].notna() & (candidates["intime"] <= candidates["index_time"])].copy()
    candidates["contains"] = candidates["intime"] <= candidates["index_time"]
    candidates["contains"] &= candidates["index_time"] <= candidates["outtime"]
    candidates["same_hadm_prior"] = candidates["hadm_id_x"].notna() & candidates["hadm_id_x"].eq(candidates["hadm_id_y"]) & (candidates["outtime"] < candidates["index_time"])
    candidates["same_subject_24h"] = (candidates["outtime"] < candidates["index_time"]) & ((candidates["index_time"] - candidates["outtime"]) <= pd.Timedelta(hours=24))
    selected = []
    for note_id, group in candidates.groupby("note_id", sort=False):
        for flag, link_type in (("contains", "containing"), ("same_hadm_prior", "same_hadm_prior"), ("same_subject_24h", "same_subject_24h_24h")):
            eligible = group[group[flag]]
            if not eligible.empty:
                chosen = eligible.sort_values(["intime", "outtime", "stay_id"], ascending=False).iloc[0].copy()
                chosen["ed_link_type"] = link_type
                selected.append(chosen)
                break
    if not selected:
        return pd.DataFrame(columns=["note_id", "stay_id", "intime", "hours_since_ed_arrival", "ed_link_type"])
    result = pd.DataFrame(selected)
    result["hours_since_ed_arrival"] = (result["index_time"] - result["intime"]).dt.total_seconds() / 3600
    return result[["note_id", "stay_id", "intime", "index_time", "hours_since_ed_arrival", "ed_link_type"]]


def complaint_features(value: object, frozen: bool) -> dict[str, object]:
    text = normalize_ascii(value)
    result = {f"chief_{name}": 0 for name in COMPLAINT_CATEGORIES}
    result["chief_complaint_other"] = 0
    if not text:
        return result
    if frozen and is_sensitive(text):
        result["chief_complaint_other"] = 1
        return result
    matched = False
    for category, terms in COMPLAINT_CATEGORIES.items():
        if any(re.search(rf"\b{re.escape(term)}\b", text) for term in terms):
            result[f"chief_{category}"] = 1
            matched = True
    result["chief_complaint_other"] = int(not matched)
    return result


def add_ed_values(features: pd.DataFrame, cohort: pd.DataFrame, selected: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int | float | str]]:
    features = features.drop(
        columns=[
            column
            for column in [*ED_ALL_COLUMNS, "ed_stay_present", "ed_link_type", "hours_since_ed_arrival"]
            if column in features
        ]
    )
    features = features.merge(selected, on="note_id", how="left", validate="one_to_one")
    features["ed_stay_present"] = features["stay_id"].notna().astype("Int64")

    triage = pd.read_csv(ED / "triage.csv.gz", dtype={"stay_id": "Int64"})
    triage_cols = ["temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "acuity"]
    triage = triage[["stay_id", "chiefcomplaint", *triage_cols]].drop_duplicates("stay_id")
    features = features.merge(triage, on="stay_id", how="left", validate="many_to_one")
    complaints = features["chiefcomplaint"].map(lambda value: complaint_features(value, True)).apply(pd.Series)
    features = pd.concat([features, complaints], axis=1)

    vitals = pd.read_csv(ED / "vitalsign.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    vital_names = {"temperature": "ed_last_temperature", "heartrate": "ed_last_heartrate", "resprate": "ed_last_resprate", "o2sat": "ed_last_o2sat", "sbp": "ed_last_sbp", "dbp": "ed_last_dbp", "pain": "ed_last_pain", "rhythm": "ed_last_rhythm"}
    vjoin = features[["note_id", "stay_id", "index_time"]].merge(vitals, on="stay_id", how="left")
    vjoin = vjoin[vjoin["charttime"].notna() & (vjoin["charttime"] < vjoin["index_time"])]
    latest = vjoin.sort_values(["note_id", "charttime"]).drop_duplicates("note_id", keep="last")
    features = features.merge(latest[["note_id", *vital_names]].rename(columns=vital_names), on="note_id", how="left", validate="one_to_one")

    medrecon = pd.read_csv(ED / "medrecon.csv.gz", dtype={"stay_id": "Int64", "name": "string", "gsn": "string", "ndc": "string"}, parse_dates=["charttime"])
    pyxis = pd.read_csv(ED / "pyxis.csv.gz", dtype={"stay_id": "Int64", "name": "string", "gsn": "string"}, parse_dates=["charttime"])
    pyxis["ndc"] = pd.NA
    medications = pd.concat([medrecon.assign(source="medrecon"), pyxis.assign(source="pyxis")], ignore_index=True)
    lookup = build_medication_lookup(medications)
    med_counts = {}
    for source, frame in (("medrecon", medrecon), ("pyxis", pyxis)):
        joined = features[["note_id", "stay_id", "index_time"]].merge(frame, on="stay_id", how="left")
        joined = joined[joined["charttime"].notna() & (joined["charttime"] < joined["index_time"])].copy()
        med_counts[f"{source}_pre_index"] = joined["note_id"].nunique()
        med_counts[f"n_{source}_pre_index_rows"] = len(joined)
        if source == "pyxis":
            features["n_pyxis_pre_index"] = joined.groupby("note_id").size().reindex(features["note_id"]).fillna(0).to_numpy()
            fill_value = 0
        else:
            fill_value = np.nan
        if joined.empty:
            mapped = pd.DataFrame(columns=["note_id", "medication_class"])
        else:
            joined["medication_class"] = joined.apply(lambda row: medication_class(row, lookup)[0], axis=1)
            mapped = joined[joined["medication_class"].ne("")]
        piv = mapped.assign(value=1).pivot_table(index="note_id", columns="medication_class", values="value", aggfunc="max", fill_value=0) if not mapped.empty else pd.DataFrame()
        for name in MEDICATION_CLASSES:
            column = f"med_{name}"
            values = piv[name] if name in piv else pd.Series(dtype="float64")
            features[column] = features["note_id"].map(values).fillna(fill_value)
    features["chiefcomplaint"] = None
    features["index_time"] = None
    features["intime"] = None
    absent = features["ed_stay_present"].eq(0)
    for column in ED_ALL_COLUMNS:
        if column in features:
            features.loc[absent, column] = np.nan
    return features, med_counts


def old_sensitive(text: object) -> bool:
    old = re.compile(r"\b(?:pulmonary embol|embolism|deep vein thromb|dvt|venous throm|blood clot|pe|clot)\b", re.IGNORECASE)
    return bool(old.search(str(text))) if text is not None else False


def independent_check(cohort: pd.DataFrame, selected: pd.DataFrame, seed: int = 24017) -> int:
    sample = cohort.sample(n=200, random_state=seed)[["note_id", "subject_id", "hadm_id", "index_time"]]
    ed = pd.read_csv(ED / "edstays.csv.gz", dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])
    mismatches = 0
    for row in sample.itertuples(index=False):
        stays = ed[(ed["subject_id"] == row.subject_id) & ed["intime"].notna() & (ed["intime"] <= row.index_time)]
        choice = None
        for condition, link_type in (
            ((stays["intime"] <= row.index_time) & (row.index_time <= stays["outtime"]), "containing"),
            (stays["hadm_id"].eq(row.hadm_id) & (stays["outtime"] < row.index_time), "same_hadm_prior"),
            ((stays["outtime"] < row.index_time) & ((row.index_time - stays["outtime"]) <= pd.Timedelta(hours=24)), "same_subject_24h_24h"),
        ):
            candidate = stays[condition]
            if not candidate.empty:
                choice = candidate.sort_values(["intime", "outtime", "stay_id"], ascending=False).iloc[0]
                break
        actual = selected[selected["note_id"] == row.note_id]
        if choice is None:
            mismatches += int(not actual.empty)
        else:
            mismatches += int(actual.empty or int(actual.iloc[0]["stay_id"]) != int(choice["stay_id"]))
    return mismatches


def main() -> None:
    v3, cohort = load_base()
    edstays = pd.read_csv(ED / "edstays.csv.gz", dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])
    selected = choose_stays(cohort, edstays)
    features, med_counts = add_ed_values(v3.copy(), cohort, selected)
    features = features.drop(columns=[column for column in ["chief_complaint_missing", "chief_complaint_excluded_sensitive", "chiefcomplaint", "index_time", "intime", "stay_id"] if column in features])
    features = features.rename(columns={"ed_link_type": "ed_link_type"})
    features.to_csv(CSV_OUT, index=False)
    features.to_parquet(PARQUET_OUT, index=False)

    triage = pd.read_csv(ED / "triage.csv.gz", dtype={"stay_id": "Int64"})[["stay_id", "chiefcomplaint"]]
    complaints = v3[["note_id"]].merge(selected[["note_id", "stay_id"]], on="note_id", how="left").merge(triage.drop_duplicates("stay_id"), on="stay_id", how="left")
    complaints["old"] = complaints["chiefcomplaint"].map(old_sensitive)
    complaints["new"] = complaints["chiefcomplaint"].map(is_sensitive)
    term_names = ["pulmonary embol", "embolism", "deep vein thromb", "dvt", "venous throm", "blood clot", "pe", "clot", "d-?dimer", "cta", "ct ?angio", "ct ?chest"]
    term_counts = {}
    for term in term_names:
        term_counts[term] = int(complaints["chiefcomplaint"].fillna("").str.contains(rf"\b{term}\b", case=False, regex=True).sum())
    matched = complaints[complaints["new"]]
    positive_rate = v3.set_index("note_id").loc[matched["note_id"].drop_duplicates(), "pe_label"].mean() if not matched.empty else np.nan
    absent = features["ed_stay_present"].eq(0)
    nan_lines = []
    distinct_lines = []
    for column in features.columns:
        nan_lines.append(f"{column}: present_nan_rate={features.loc[~absent, column].isna().mean():.6f}; absent_nan_rate={features.loc[absent, column].isna().mean():.6f}")
        distinct_lines.append(f"{column}: absent_distinct_non_nan={features.loc[absent, column].dropna().nunique()}")
    mismatch = independent_check(cohort, selected)
    with CHANGELOG.open("w", encoding="utf-8") as out:
        out.write("ehr_features_v4 Stage 2A changelog\n")
        out.write(f"Rule version: {RULE_VERSION}\nPattern SHA256: {PATTERN_SHA256}\nPattern source: {PATTERN_SOURCE}\n")
        out.write("Original extract_ehr_features.py pattern: \\b(?:pulmonary embol|embolism|deep vein thromb|dvt|venous throm|blood clot|pe|clot)\\b\n")
        out.write(f"Rows: v3={len(v3):,}; v4={len(features):,}; columns: v3={len(v3.columns):,}; v4={len(features.columns):,}\n")
        out.write(f"ED coverage: {int(features.ed_stay_present.sum()):,}/{len(features):,} ({features.ed_stay_present.mean():.6%})\n")
        out.write("ed_link_type is audit-only and excluded from the modeling feature list; no edstays.disposition, note storetime, lag, or current-admission field was used.\n")
        out.write(f"Sensitive old matches: {int(complaints.old.sum()):,}; new matches: {int(complaints.new.sum()):,}; changed rows: {int((complaints.old != complaints.new).sum()):,}; matched-row PE-positive rate: {positive_rate:.6f}\n")
        out.write("Term match counts:\n" + "\n".join(f"  {k}: {v:,}" for k, v in term_counts.items()) + "\n")
        out.write(f"medrecon events with pre-index rows: {med_counts['medrecon_pre_index']:,}; pyxis events with pre-index rows: {med_counts['pyxis_pre_index']:,}\n")
        out.write(f"Independent 200-event ED re-derivation seed: 24017; mismatch count: {mismatch:,}\n")
        out.write("Set identity versus v3: " + "; ".join(f"{key}={set(v3[key].dropna()) == set(features[key].dropna())}" for key in ["note_id", "pe_label", "split"]) + "\n")
        out.write("NaN rates by column (ED-present / ED-absent):\n" + "\n".join(nan_lines) + "\n")
        out.write("Distinct non-NaN values among ED-absent events (required value: 1, NaN):\n" + "\n".join(distinct_lines) + "\n")


if __name__ == "__main__":
    main()
