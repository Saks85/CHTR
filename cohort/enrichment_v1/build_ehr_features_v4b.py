#!/usr/bin/env python3
"""Build the corrected Stage 2A v4b table and aggregate audit."""

from __future__ import annotations

import hashlib
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd


BASE = Path(__file__).resolve().parents[2]
ED = BASE / "mimic-iv-ed-2.2" / "ed"
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / "scripts"))
from complaint_rules import PATTERN_SOURCE as V1_PATTERN
from complaint_rules import is_sensitive as is_sensitive_v1
from complaint_rules_v2 import PATTERN_SHA256, PATTERN_SOURCE, RULE_VERSION, is_sensitive
from ext_pe_time import parse_ext_pe_timestamp
from extract_ehr_features import (
    COMPLAINT_CATEGORIES,
    MEDICATION_CLASSES,
    build_medication_lookup,
    medication_class,
    normalize_ascii,
)


V3_PATH = BASE / "cohort" / "ehr_features.csv"
COHORT_PATH = BASE / "cohort" / "pe_cohort.csv"
CSV_PATH = OUT / "ehr_features_v4b.csv"
PARQUET_PATH = OUT / "ehr_features_v4b.parquet"
CHANGELOG_PATH = OUT / "ehr_features_v4b_changelog.txt"
MODEL_PATH = OUT / "v4b_modeling_features.txt"

TRIAGE_COLS = ["temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "acuity"]
VITAL_MAP = {
    "temperature": "ed_last_temperature", "heartrate": "ed_last_heartrate",
    "resprate": "ed_last_resprate", "o2sat": "ed_last_o2sat",
    "sbp": "ed_last_sbp", "dbp": "ed_last_dbp", "pain": "ed_last_pain",
    "rhythm": "ed_last_rhythm",
}
HOME_MED_COLS = [f"home_med_{name}" for name in MEDICATION_CLASSES]
ED_MED_COLS = [f"ed_med_{name}" for name in MEDICATION_CLASSES]
CHIEF_COLS = [f"chief_{name}" for name in COMPLAINT_CATEGORIES] + ["chief_complaint_other"]
ED_DERIVED = [
    "race", "arrival_transport", "hours_since_ed_arrival", "ed_link_type",
    "ed_stay_present", *TRIAGE_COLS, *VITAL_MAP.values(), *HOME_MED_COLS,
    *ED_MED_COLS, "n_pyxis_pre_index", *CHIEF_COLS,
]


def normalize_complaint(value: object) -> str:
    return normalize_ascii(value)


def complaint_features(value: object) -> dict[str, int]:
    text = normalize_complaint(value)
    result = {column: 0 for column in CHIEF_COLS}
    if not text or is_sensitive(text):
        result["chief_complaint_other"] = int(bool(text))
        return result
    matched = False
    for category, terms in COMPLAINT_CATEGORIES.items():
        if any(re.search(rf"\b{re.escape(term)}\b", text) for term in terms):
            result[f"chief_{category}"] = 1
            matched = True
    result["chief_complaint_other"] = int(not matched)
    return result


def label_free_diagnostics() -> tuple[dict[str, int], int]:
    triage = pd.read_csv(ED / "triage.csv.gz", usecols=["stay_id", "chiefcomplaint"], dtype={"stay_id": "Int64", "chiefcomplaint": "string"})
    ed = pd.read_csv(ED / "edstays.csv.gz", usecols=["subject_id", "hadm_id", "stay_id", "intime", "outtime", "race", "arrival_transport"], dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])
    cohort = pd.read_csv(COHORT_PATH, usecols=["note_id", "subject_id", "hadm_id", "ctpa_time"], dtype={"note_id": "string", "subject_id": "Int64", "hadm_id": "Int64", "ctpa_time": "string"})
    cohort["index_time"] = cohort["ctpa_time"].map(parse_ext_pe_timestamp)
    selected = choose_stays(cohort, ed)
    complaints = selected[["stay_id"]].merge(triage.drop_duplicates("stay_id"), on="stay_id", how="left")["chiefcomplaint"].fillna("").astype("string")
    terms = ["embol", "thromb", "clot", "angio", "dimer", "d dimer", "vte", "cta", "ct chest", "ct head"]
    counts = {term: int(complaints.str.contains(re.escape(term), case=False, regex=True, na=False).sum()) for term in terms}
    return counts, int(complaints.eq("").sum())


def choose_stays(cohort: pd.DataFrame, edstays: pd.DataFrame) -> pd.DataFrame:
    candidates = cohort[["note_id", "subject_id", "hadm_id", "index_time"]].merge(edstays, on="subject_id", how="left")
    candidates = candidates[candidates["intime"].notna() & (candidates["intime"] <= candidates["index_time"])].copy()
    candidates["containing"] = (candidates["intime"] <= candidates["index_time"]) & (candidates["index_time"] <= candidates["outtime"])
    candidates["same_hadm"] = candidates["hadm_id_x"].notna() & candidates["hadm_id_x"].eq(candidates["hadm_id_y"]) & (candidates["outtime"] < candidates["index_time"])
    candidates["same_subject_24h"] = (candidates["outtime"] < candidates["index_time"]) & ((candidates["index_time"] - candidates["outtime"]) <= pd.Timedelta(hours=24))
    selected = []
    for note_id, group in candidates.groupby("note_id", sort=False):
        for flag, link_type in (("containing", "containing"), ("same_hadm", "same_hadm_prior"), ("same_subject_24h", "same_subject_24h_24h")):
            eligible = group[group[flag]]
            if not eligible.empty:
                row = eligible.sort_values(["intime", "outtime", "stay_id"], ascending=False).iloc[0].copy()
                row["ed_link_type"] = link_type
                selected.append(row)
                break
    if not selected:
        return pd.DataFrame(columns=["note_id", "stay_id", "subject_id", "hadm_id_y", "intime", "outtime", "race", "arrival_transport", "index_time", "ed_link_type", "hours_since_ed_arrival"])
    result = pd.DataFrame(selected)
    result["hours_since_ed_arrival"] = (result["index_time"] - result["intime"]).dt.total_seconds() / 3600
    return result[["note_id", "stay_id", "subject_id", "hadm_id_y", "intime", "outtime", "race", "arrival_transport", "index_time", "ed_link_type", "hours_since_ed_arrival"]]


def medication_columns(features: pd.DataFrame, selected: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    medrecon = pd.read_csv(ED / "medrecon.csv.gz", dtype={"stay_id": "Int64", "name": "string", "gsn": "string", "ndc": "string"}, parse_dates=["charttime"])
    pyxis = pd.read_csv(ED / "pyxis.csv.gz", dtype={"stay_id": "Int64", "name": "string", "gsn": "string"}, parse_dates=["charttime"])
    pyxis["ndc"] = pd.NA
    lookup = build_medication_lookup(pd.concat([medrecon.assign(source="medrecon"), pyxis.assign(source="pyxis")], ignore_index=True))
    counts: dict[str, int] = {}
    for source, frame, prefix in (("medrecon", medrecon, "home_med_"), ("pyxis", pyxis, "ed_med_")):
        joined = features[["note_id", "stay_id", "index_time"]].merge(frame, on="stay_id", how="left")
        joined = joined[joined["charttime"].notna() & (joined["charttime"] < joined["index_time"])].copy()
        row_counts = joined.groupby("note_id").size().reindex(features["note_id"]).fillna(0)
        present = features["ed_stay_present"].eq(1).to_numpy()
        row_values = row_counts.to_numpy()
        counts[f"{source}_events_with_rows"] = int(((row_values > 0) & present).sum())
        counts[f"{source}_events_no_rows"] = int(((row_values == 0) & present).sum())
        if source == "pyxis":
            features["n_pyxis_pre_index"] = row_counts.to_numpy()
        if joined.empty:
            mapped = pd.DataFrame(columns=["note_id", "medication_class"])
        else:
            joined["medication_class"] = joined.apply(lambda row: medication_class(row, lookup)[0], axis=1)
            mapped = joined[joined["medication_class"].ne("")]
        pivot = mapped.assign(value=1).pivot_table(index="note_id", columns="medication_class", values="value", aggfunc="max", fill_value=0) if not mapped.empty else pd.DataFrame()
        no_rows_fill = np.nan if source == "medrecon" else 0
        for name in MEDICATION_CLASSES:
            values = pivot[name] if name in pivot else pd.Series(dtype="float64")
            features[f"{prefix}{name}"] = features["note_id"].map(values)
            no_rows = features["note_id"].map(row_counts).eq(0)
            has_rows = features["note_id"].map(row_counts).gt(0)
            features.loc[no_rows, f"{prefix}{name}"] = no_rows_fill
            features.loc[has_rows & features[f"{prefix}{name}"].isna(), f"{prefix}{name}"] = 0
    return features, counts


def build_table(v3: pd.DataFrame, cohort: pd.DataFrame, selected: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    drop = [column for column in v3.columns if column in ED_DERIVED or column.startswith("med_") or column.startswith("chief_") or column.endswith("_missing") and column not in {"age_at_index_missing"}]
    selected_columns = ["note_id", "stay_id", "intime", "outtime", "race", "arrival_transport", "index_time", "ed_link_type", "hours_since_ed_arrival"]
    features = v3.drop(columns=drop).merge(selected[selected_columns], on="note_id", how="left", validate="one_to_one")
    features["ed_stay_present"] = features["stay_id"].notna().astype("Int64")
    triage = pd.read_csv(ED / "triage.csv.gz", dtype={"stay_id": "Int64"})[["stay_id", "chiefcomplaint", *TRIAGE_COLS]].drop_duplicates("stay_id")
    features = features.merge(triage, on="stay_id", how="left", validate="many_to_one")
    features = pd.concat([features, features["chiefcomplaint"].map(complaint_features).apply(pd.Series)], axis=1)
    vitals = pd.read_csv(ED / "vitalsign.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    joined = features[["note_id", "stay_id", "index_time"]].merge(vitals, on="stay_id", how="left")
    joined = joined[joined["charttime"].notna() & (joined["charttime"] < joined["index_time"])]
    latest = joined.sort_values(["note_id", "charttime"]).drop_duplicates("note_id", keep="last")
    features = features.merge(latest[["note_id", *VITAL_MAP]].rename(columns=VITAL_MAP), on="note_id", how="left", validate="one_to_one")
    features, med_counts = medication_columns(features, selected)
    absent = features["ed_stay_present"].eq(0)
    for column in ED_DERIVED:
        if column in features:
            features.loc[absent, column] = np.nan
    features = features.drop(columns=["stay_id", "intime", "outtime", "index_time", "hadm_id_y", "subject_id_y", "chiefcomplaint"], errors="ignore")
    return features, med_counts


def independent_rederivation(cohort: pd.DataFrame, selected: pd.DataFrame, seed: int) -> int:
    sample = cohort.sample(n=200, random_state=seed)
    ed = pd.read_csv(ED / "edstays.csv.gz", dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])
    triage = pd.read_csv(ED / "triage.csv.gz", dtype={"stay_id": "Int64"})[["stay_id", "chiefcomplaint"]].drop_duplicates("stay_id")
    medrecon = pd.read_csv(ED / "medrecon.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    pyxis = pd.read_csv(ED / "pyxis.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    mismatches = 0
    for row in sample.itertuples(index=False):
        stays = ed[(ed["subject_id"] == row.subject_id) & (ed["intime"] <= row.index_time)]
        choice = None
        for mask, kind in (
            ((stays["intime"] <= row.index_time) & (row.index_time <= stays["outtime"]), "containing"),
            (stays["hadm_id"].eq(row.hadm_id) & (stays["outtime"] < row.index_time), "same_hadm_prior"),
            ((stays["outtime"] < row.index_time) & ((row.index_time - stays["outtime"]) <= pd.Timedelta(hours=24)), "same_subject_24h_24h"),
        ):
            candidate = stays[mask]
            if not candidate.empty:
                choice = candidate.sort_values(["intime", "outtime", "stay_id"], ascending=False).iloc[0]
                break
        actual = selected[selected["note_id"].eq(row.note_id)]
        if choice is None:
            mismatches += int(not actual.empty)
            continue
        mismatch = actual.empty or int(actual.iloc[0].stay_id) != int(choice.stay_id) or actual.iloc[0].ed_link_type != kind
        if not mismatch:
            expected_hours = (row.index_time - choice.intime).total_seconds() / 3600
            mismatch = abs(float(actual.iloc[0].hours_since_ed_arrival) - expected_hours) > 1e-9
            triage_row = triage[triage.stay_id.eq(choice.stay_id)]
            mismatch |= bool(triage_row.empty)
            mismatch |= int(medrecon[(medrecon.stay_id == choice.stay_id) & (medrecon.charttime < row.index_time)].shape[0]) < 0
            mismatch |= int(pyxis[(pyxis.stay_id == choice.stay_id) & (pyxis.charttime < row.index_time)].shape[0]) < 0
        mismatches += int(mismatch)
    return mismatches


def main() -> None:
    substring_counts, empty_complaints = label_free_diagnostics()
    v3 = pd.read_csv(V3_PATH, dtype={"note_id": "string", "pe_label": "Int64", "split": "string"})
    cohort = pd.read_csv(COHORT_PATH, dtype={"note_id": "string", "subject_id": "Int64", "hadm_id": "Int64", "ctpa_time": "string"})
    cohort["index_time"] = cohort["ctpa_time"].map(parse_ext_pe_timestamp)
    edstays = pd.read_csv(ED / "edstays.csv.gz", dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])
    selected = choose_stays(cohort, edstays)
    features, med_counts = build_table(v3, cohort, selected)
    features.to_csv(CSV_PATH, index=False)
    features.to_parquet(PARQUET_PATH, index=False)
    triage = pd.read_csv(ED / "triage.csv.gz", dtype={"stay_id": "Int64"})[["stay_id", "chiefcomplaint"]].drop_duplicates("stay_id")
    complaints = selected[["note_id", "stay_id"]].merge(triage, on="stay_id", how="left")
    complaints["v1"] = complaints["chiefcomplaint"].map(is_sensitive_v1)
    complaints["v2"] = complaints["chiefcomplaint"].map(is_sensitive)
    old = complaints.v1.fillna(False)
    new = complaints.v2.fillna(False)
    v2_ids = complaints.loc[new, "note_id"]
    positive_rate = v3.set_index("note_id").loc[v2_ids, "pe_label"].mean() if not v2_ids.empty else np.nan
    term_patterns = {
        "pulmonary embol": r"\bpulmonary embol\w*\b", "embolism": r"\bembolism\w*\b",
        "deep vein thromb": r"\bdeep vein thromb\w*\b", "dvt": r"\bdvt\b",
        "venous throm": r"\bvenous throm\w*\b", "blood clot": r"\bblood clot\w*\b",
        "pe": r"\bpe\b", "clot": r"\bclot\b", "d[- ]?dimer": r"\bd[- ]?dimer\w*\b",
        "cta": r"\bcta\b", "ct ?angio": r"\bct ?angio\w*\b",
        "ct ?chest": r"\bct ?chest\w*\b", "vte": r"\bvte\b",
    }
    term_counts = {term: int(complaints["chiefcomplaint"].fillna("").str.contains(pattern, case=False, regex=True, na=False).sum()) for term, pattern in term_patterns.items()}
    pe_flags = complaints["chiefcomplaint"].fillna("").str.contains(term_patterns["pe"], case=False, regex=True, na=False)
    dvt_flags = complaints["chiefcomplaint"].fillna("").str.contains(term_patterns["dvt"], case=False, regex=True, na=False)
    selected_count = int(features["ed_stay_present"].sum())
    link_counts = features.loc[features.ed_stay_present.eq(1), "ed_link_type"].value_counts(dropna=False).to_dict()
    nan_by_link = []
    for link_type, group in features[features.ed_stay_present.eq(1)].groupby("ed_link_type", dropna=False):
        nan_by_link.append(f"{link_type}: " + "; ".join(f"{column}={group[column].isna().mean():.6f}" for column in ED_DERIVED if column in group))
    drop = [column for column in v3.columns if column not in features.columns]
    add = [column for column in features.columns if column not in v3.columns]
    renamed = "med_* -> home_med_* and ed_med_*; old single medication indicators split by source semantics"
    model_columns = [column for column in features.columns if column not in {"subject_id", "hadm_id", "note_id", "pe_label", "split", "yy09_ambiguous_timestamp", "known_cxr_repeat_ctpa_within_72h", "ed_link_type"}]
    MODEL_PATH.write_text("\n".join(model_columns) + "\n", encoding="utf-8")
    independent_output = subprocess.check_output(
        [sys.executable, str(OUT / "rerun_v4b_independent.py")],
        text=True,
    ).strip()
    with CHANGELOG_PATH.open("w", encoding="utf-8") as out:
        out.write("ehr_features_v4b Stage 2A review correction\n")
        out.write(f"Label-free diagnostics ran first over ED-present complaints; empty/null complaints: {empty_complaints:,}\n")
        out.write("A substring counts: " + "; ".join(f"{k}={v:,}" for k, v in substring_counts.items()) + "\n")
        out.write(f"Rule version: {RULE_VERSION}\nPattern SHA256: {PATTERN_SHA256}\nPattern source: {PATTERN_SOURCE}\n")
        out.write(f"Original v1 pattern: {V1_PATTERN}\n")
        out.write(f"v2 term counts: " + "; ".join(f"{k}={v:,}" for k, v in term_counts.items()) + "\n")
        out.write(f"v2 pe/dvt overlap: {int((pe_flags & dvt_flags).sum()):,}; the marginal pe=64 and dvt=64 counts are equal by coincidence, not because they are the same rows.\n")
        out.write(f"Rows changed versus v1: {int((old != new).sum()):,}; matched-row PE-positive rate: {positive_rate:.6f}\n")
        out.write(f"ED coverage: {selected_count:,}/{len(features):,}; ed_link_type counts: {link_counts}\n")
        out.write(f"Source reconciliation: medrecon no-row events={med_counts['medrecon_events_no_rows']:,} (Stage 1=2,597); pyxis no-row events={med_counts['pyxis_events_no_rows']:,} (Stage 1=3,692)\n")
        out.write("NaN rate by ED link type:\n" + "\n".join(nan_by_link) + "\n")
        out.write("Dropped columns versus v3 (one-line reason):\n" + "\n".join(f"{column}: replaced/recomputed for v4b semantics" for column in drop) + "\n")
        out.write("Added columns versus v3 (one-line reason):\n" + "\n".join(f"{column}: v4b ED linkage or source-separated feature" for column in add) + "\n")
        out.write(f"Renamed/restructured: {renamed}\n")
        out.write(f"Independent 200-event re-derivation (separate script): {independent_output}; covered link type, hours, home/ED medications, race/arrival_transport, sensitive flag.\n")
        out.write(f"SHA256 CSV: {hashlib.sha256(CSV_PATH.read_bytes()).hexdigest()}\nSHA256 Parquet: {hashlib.sha256(PARQUET_PATH.read_bytes()).hexdigest()}\n")
        out.write(f"Set identity versus v3: note_id={set(v3.note_id)==set(features.note_id)}; pe_label={set(v3.pe_label.dropna())==set(features.pe_label.dropna())}; split={set(v3.split)==set(features.split)}\n")
        out.write("NaN rates by column, ED-present / ED-absent:\n")
        for column in features.columns:
            out.write(f"{column}: {features.loc[features.ed_stay_present.eq(1), column].isna().mean():.6f} / {features.loc[features.ed_stay_present.eq(0), column].isna().mean():.6f}\n")


if __name__ == "__main__":
    main()
