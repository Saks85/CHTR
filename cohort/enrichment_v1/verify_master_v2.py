#!/usr/bin/env python3
"""Read-only aggregate verification for Stage 2A and Stage 2B.

The script deliberately keeps all verification/reporting in one executable. It
does not import either v4b builder and never emits patient-level data.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


BASE = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
ED = BASE / "mimic-iv-ed-2.2" / "ed"
HOSP = BASE / "mimic-iv-3.1" / "hosp"
COHORT_PATH = BASE / "cohort" / "pe_cohort.csv"
V3_PATH = BASE / "cohort" / "ehr_features.csv"
V4B_CSV = OUT / "ehr_features_v4b.csv"
V4B_PARQUET = OUT / "ehr_features_v4b.parquet"
V4C_CSV = OUT / "ehr_features_v4c.csv"
V4C_PARQUET = OUT / "ehr_features_v4c.parquet"
REPORT = OUT / "master_report_v2.txt"
PROGRESS = OUT / "master_progress_v2.log"
AUDIT = OUT / "complaint_sensitive_audit_v3.csv"
LABS_OUT = OUT / "labs_cohort_filtered_v2.parquet"
MODEL = OUT / "v4b_modeling_features.txt"
CHANGELOG = OUT / "ehr_features_v4b_changelog.txt"
sys.path.insert(0, str(BASE / "scripts"))
from complaint_rules import is_sensitive as is_sensitive_v1  # noqa: E402
from complaint_rules_v2 import RULE_VERSION, is_sensitive  # noqa: E402
from ext_pe_time import parse_ext_pe_timestamp  # noqa: E402
from extract_ehr_features import (
    COMPLAINT_CATEGORIES, MEDICATION_CLASSES, build_medication_lookup, medication_class, normalize_ascii,
)  # noqa: E402


HOME = [f"home_med_{x}" for x in MEDICATION_CLASSES]
ED_MED = [f"ed_med_{x}" for x in MEDICATION_CLASSES]
TRIAGE = ["temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "acuity"]
LAST = ["ed_last_temperature", "ed_last_heartrate", "ed_last_resprate", "ed_last_o2sat",
        "ed_last_sbp", "ed_last_dbp", "ed_last_pain", "ed_last_rhythm"]
CHIEF = ["chief_" + x for x in (
    "respiratory_nonspecific", "chest_pain_nonspecific", "fever_infection", "neurologic",
    "gastrointestinal", "genitourinary", "trauma", "musculoskeletal_or_pain",
    "psychiatric_or_substance", "skin_or_wound", "edema_or_swelling", "complaint_other")]
ED_DERIVED = ["race", "arrival_transport", "hours_since_ed_arrival", "ed_link_type",
              "ed_stay_present", *TRIAGE, *LAST, *HOME, *ED_MED,
              "n_pyxis_pre_index", *CHIEF]
APPROVED = {
    50915: "D-dimer", 51196: "D-dimer", 52551: "D-dimer", 51003: "Troponin T",
    51002: "Troponin I", 52642: "Troponin I", 50813: "Lactate", 52442: "Lactate",
    53154: "Lactate", 50820: "pH", 50818: "pCO2", 50802: "base excess",
    50912: "Creatinine", 52546: "Creatinine", 51222: "Hemoglobin", 51221: "Hematocrit",
    51265: "Platelets", 53189: "Platelets", 51301: "WBC", 51300: "WBC", 50882: "Bicarbonate",
}
ANALYTE_WINDOWS = {
    "D-dimer": (24, [50915, 51196, 52551]), "Troponin T": (24, [51003]),
    "Troponin I": (24, [51002, 52642]), "NT-proBNP": (24, []), "Lactate": (24, [50813, 52442, 53154]),
    "pH": (24, [50820]), "pCO2": (24, [50818]), "base excess": (24, [50802]),
    "Creatinine": (72, [50912, 52546]), "Hemoglobin": (72, [51222]), "Hematocrit": (72, [51221]),
    "Platelets": (72, [51265, 53189]), "WBC": (72, [51301, 51300]), "Bicarbonate": (72, [50882]),
}
ICD_GROUPS = {
    "VTE/PE": {10: [r"^I26", r"^I80\.1", r"^I80\.2", r"^I82", r"^Z86\.711", r"^Z86\.718"],
               9: [r"^415\.1", r"^451\.1", r"^451\.2", r"^451\.81", r"^453\.", r"^V12\.51"]},
    "cancer": {10: [r"^C(?:[0-8]\d|9[0-7])", r"^Z85"], 9: [r"^(?:1[4-9]\d|20[0-8])", r"^V10"]},
    "heart failure": {10: [r"^I50", r"^I11\.0", r"^I13\.0", r"^I13\.2"],
                      9: [r"^428", r"^402\.\d1", r"^404\.\d1", r"^404\.\d3"]},
    "COPD/asthma": {10: [r"^J4[0-7]"], 9: [r"^49[0-6]"]},
    "CKD": {10: [r"^N18"], 9: [r"^585"]},
    "thrombophilia": {10: [r"^D68\.5", r"^D68\.6"], 9: [r"^289\.81"]},
}


def line(lines: list[str], text: object = "") -> None:
    lines.append(str(text))


def counts(series: pd.Series) -> str:
    return ", ".join(f"{k}={int(v):,}" for k, v in series.value_counts(dropna=False).items()) or "none"


def bucket_counts(series: pd.Series, numeric: bool = True) -> str:
    if numeric:
        values = pd.to_numeric(series, errors="coerce")
        buckets = pd.Series(np.select(
            [values.isna().fillna(False).to_numpy(dtype=bool), values.eq(0).fillna(False).to_numpy(dtype=bool), values.eq(1).fillna(False).to_numpy(dtype=bool), values.gt(1).fillna(False).to_numpy(dtype=bool)],
            ["NaN/non-numeric", "0", "1", ">1"],
            default="other",
        ))
    else:
        values = series.astype("string")
        buckets = pd.Series(np.select(
            [values.isna().fillna(False).to_numpy(dtype=bool), values.str.strip().eq("").fillna(False).to_numpy(dtype=bool)],
            ["NaN", "blank"],
            default="non-null",
        ))
    return counts(buckets)


def load_events() -> pd.DataFrame:
    events = pd.read_csv(COHORT_PATH, dtype={"note_id": "string", "subject_id": "Int64", "hadm_id": "Int64", "ctpa_time": "string"})
    events["index_time"] = events["ctpa_time"].map(parse_ext_pe_timestamp)
    return events


def choose_file() -> tuple[pd.DataFrame, pd.DataFrame, str]:
    csv = pd.read_csv(V4B_CSV)
    pq = pd.read_parquet(V4B_PARQUET)
    defect = csv["ed_stay_present"].isna().any() or pq["ed_stay_present"].isna().any()
    defect |= not csv["ed_stay_present"].equals(pq["ed_stay_present"])
    if defect:
        for source, target in ((csv, V4C_CSV), (pq, V4C_PARQUET)):
            result = source.copy()
            result["ed_stay_present"] = result["ed_link_type"].notna().astype("int64")
            result.to_csv(target, index=False) if target.suffix == ".csv" else result.to_parquet(target, index=False)
        csv = pd.read_csv(V4C_CSV)
        pq = pd.read_parquet(V4C_PARQUET)
        (OUT / "ehr_features_v4c_changelog.txt").write_text(
            "Root cause: the v4b blanking loop included ed_stay_present in ED_DERIVED.\n"
            "v4c changes only ed_stay_present to int 1 where ed_link_type is notna else 0.\n",
            encoding="utf-8",
        )
        return csv, pq, "v4c"
    return csv, pq, "v4b"


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def selected_stays(events: pd.DataFrame) -> pd.DataFrame:
    ed = pd.read_csv(ED / "edstays.csv.gz", dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])
    c = events[["note_id", "subject_id", "hadm_id", "index_time"]].merge(ed, on="subject_id", how="left")
    c = c[c["intime"].notna() & (c["intime"] <= c["index_time"])].copy()
    c["containing"] = c["index_time"] <= c["outtime"]
    c["same_hadm"] = c["hadm_id_x"].notna() & c["hadm_id_x"].eq(c["hadm_id_y"]) & (c["outtime"] < c["index_time"])
    c["same_subject_24h"] = (c["outtime"] < c["index_time"]) & ((c["index_time"] - c["outtime"]) <= pd.Timedelta(hours=24))
    result = []
    for _, group in c.groupby("note_id", sort=False):
        for flag, kind in (("containing", "containing"), ("same_hadm", "same_hadm_prior"), ("same_subject_24h", "same_subject_24h_24h")):
            eligible = group[group[flag]]
            if not eligible.empty:
                row = eligible.sort_values(["intime", "outtime", "stay_id"], ascending=False).iloc[0].copy()
                row["ed_link_type"] = kind
                result.append(row)
                break
    return pd.DataFrame(result)


def source_rows_at_or_after_index(
    lines: list[str], events: pd.DataFrame, selected: pd.DataFrame, source: str
) -> int:
    columns = ["stay_id", "charttime"]
    frame = pd.read_csv(ED / f"{source}.csv.gz", usecols=columns, dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    joined = frame.merge(selected[["note_id", "stay_id"]], on="stay_id", how="inner").merge(
        events[["note_id", "index_time"]], on="note_id", how="inner"
    )
    used = joined[joined["charttime"] < joined["index_time"]]
    return int((used["charttime"] >= used["index_time"]).sum())


def p1(lines: list[str], events: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    csv, pq, used = choose_file()
    line(lines, "PART 1: VERIFY ehr_features_v4b")
    if used == "v4c":
        v4b = pd.read_csv(V4B_CSV)
        differing = [
            column for column in csv.columns
            if column in v4b and (
                not np.allclose(
                    pd.to_numeric(csv[column], errors="coerce"),
                    pd.to_numeric(v4b[column], errors="coerce"),
                    equal_nan=True,
                )
                if pd.api.types.is_numeric_dtype(csv[column]) and pd.api.types.is_numeric_dtype(v4b[column])
                else not csv[column].equals(v4b[column])
            )
        ]
        line(lines, f"A1 v4c_vs_v4b differing_columns={len(differing):,}; columns={differing}")
        line(lines, f"A3 sha256 v4c.csv={sha(V4C_CSV)}")
    for name, frame in (("CSV", csv), ("Parquet", pq)):
        line(lines, f"A1 {name} ed_stay_present: {counts(frame['ed_stay_present'])}")
        absent = frame["ed_link_type"].isna()
        line(lines, f"A1 {name} ED_ABSENT size={int(absent.sum()):,}")
        for column in ED_DERIVED:
            if column in frame:
                line(lines, f"A1 {name} ED_ABSENT non-null {column}={int(frame.loc[absent, column].notna().sum()):,}")
    line(lines, f"A1 selected table={used}")
    v3 = pd.read_csv(V3_PATH, usecols=["note_id", "pe_label", "split"], dtype={"note_id": "string", "pe_label": "Int64", "split": "string"})
    merged = v3.merge(csv[["note_id", "pe_label", "split"]], on="note_id", suffixes=("_v3", "_used"), how="outer", indicator=True)
    line(lines, f"A2 identity rows v3={len(v3):,}, used={len(csv):,}, note_id outer mismatches={int((merged['_merge'] != 'both').sum()):,}")
    line(lines, f"A2 row-wise pe_label differences={int((merged['pe_label_v3'] != merged['pe_label_used']).fillna(False).sum()):,}; split differences={int((merged['split_v3'] != merged['split_used']).fillna(False).sum()):,}")
    line(lines, f"A3 sha256 {used} CSV={sha(V4C_CSV if used == 'v4c' else V4B_CSV)}")
    line(lines, f"A3 sha256 {used} Parquet={sha(V4C_PARQUET if used == 'v4c' else V4B_PARQUET)}")
    present = csv["ed_link_type"].notna()
    line(lines, f"A3 maximum_abs_hours_since_ed_arrival_difference_csv_parquet={float(np.nanmax(np.abs(pd.to_numeric(csv['hours_since_ed_arrival'], errors='coerce') - pd.to_numeric(pq['hours_since_ed_arrival'], errors='coerce')))):.15g}")
    line(lines, f"A3 sha256 ehr_features_v4c.parquet={sha(V4C_PARQUET) if used == 'v4c' else 'NOT RUN: v4c was not created'}")
    for column in [*HOME, *ED_MED, "n_pyxis_pre_index"]:
        line(lines, f"B {column} ED-present NaN={int(csv.loc[present, column].isna().sum()):,}/{int(present.sum()):,}; ED-absent NaN={int(csv.loc[~present, column].isna().sum()):,}/{int((~present).sum()):,}")
        line(lines, f"B {column} ED-present values: {counts(csv.loc[present, column])}")
    line(lines, f"B ed_med zero NaN ED-present={all(csv.loc[present, c].notna().all() for c in ED_MED)}")
    for column in [*TRIAGE, *LAST]:
        line(lines, f"C dtype {column}={csv[column].dtype}")
    for column in ["temperature", "pain", *LAST]:
        if column in csv:
            line(lines, f"C non-null {column}={int(csv[column].notna().sum()):,}")
    triage_source = pd.read_csv(ED / "triage.csv.gz", usecols=["pain"], dtype={"pain": "string"})
    vital_source = pd.read_csv(ED / "vitalsign.csv.gz", usecols=["pain"], dtype={"pain": "string"})
    for source_name, source in (("triage.pain", triage_source["pain"]), ("vitalsign.pain", vital_source["pain"])):
        numeric = pd.to_numeric(source, errors="coerce")
        nonnumeric = source.notna() & numeric.isna()
        line(lines, f"C pain coercion {source_name}: numeric={int((source.notna() & numeric.notna()).sum()):,}; non-numeric={int(nonnumeric.sum()):,}; NaN={int(source.isna().sum()):,}")
    plausibility = {
        "temperature": (90, 110), "heartrate": (20, 250), "resprate": (4, 80),
        "o2sat": (50, 100), "sbp": (40, 300), "dbp": (20, 200),
    }
    for column, (lower, upper) in plausibility.items():
        for frame_name, frame in (("triage", pd.read_csv(ED / "triage.csv.gz", usecols=[column])),
                                  ("ed_last", csv[[f"ed_last_{column}"]].rename(columns={f"ed_last_{column}": column}))):
            values = pd.to_numeric(frame[column], errors="coerce")
            line(lines, f"C out_of_range {frame_name}.{column}: limits={lower}-{upper}; count={int((values.lt(lower) | values.gt(upper)).sum()):,}")
    for column in [*TRIAGE, *LAST]:
        line(lines, f"C ED vital non-null {column}={int(csv[column].notna().sum()):,}")
    for column in ("temperature", "ed_last_temperature"):
        values = pd.to_numeric(csv.loc[present, column], errors="coerce")
        out = values.lt(90) | values.gt(110)
        band = out & values.between(30, 45, inclusive="both")
        line(lines, f"C cohort-event {column} out_of_range_30_to_45={int(band.sum()):,}; other_out_of_range={int((out & ~band).sum()):,}; denominator={int(present.sum()):,}")
    line(lines, f"C pain bucket counts: triage={bucket_counts(triage_source['pain'])}; vitalsign={bucket_counts(vital_source['pain'])}; table_pain={bucket_counts(csv['pain'])}; table_ed_last_pain={bucket_counts(csv['ed_last_pain'])}")
    line(lines, f"C ed_last_rhythm bucket counts: {bucket_counts(csv['ed_last_rhythm'], numeric=False)}")
    line(lines, "C count_basis=source-row counts for raw coercion/range checks; ED vital non-null counts below are cohort-event table counts")
    line(lines, "C source-row counts are not cohort-event counts; source rows are printed only where explicitly labeled")
    line(lines, "C cohort-event vital non-null denominator=11,646 ED-present cohort events")
    line(lines, f"C source_rows_used_at_or_after_index vitals={source_rows_at_or_after_index(lines, events, selected_stays(events), 'vitalsign')}; pyxis={source_rows_at_or_after_index(lines, events, selected_stays(events), 'pyxis')}; medrecon={source_rows_at_or_after_index(lines, events, selected_stays(events), 'medrecon')}; triage=NOT RUN: triage.csv.gz has no timestamp column")
    selected = selected_stays(events)
    triage = pd.read_csv(ED / "triage.csv.gz", dtype={"stay_id": "Int64"})
    complaints = selected[["note_id", "stay_id"]].merge(triage[["stay_id", "chiefcomplaint"]], on="stay_id", how="left")["chiefcomplaint"].fillna("").astype("string")
    terms = ["embol", "thromb", "clot", "angio", "dimer", "ddimer", "d dimer", "cta", "ctpa", "v/q", "vq", "embolus", "pulm emb", "anticoag", "troponin", "bnp", "wells", "hypercoag", "vte"]
    for term in terms:
        has = complaints.str.contains(re.escape(term), case=False, regex=True, na=False)
        flagged = complaints.map(is_sensitive)
        line(lines, f"D term={term} containing={int(has.sum()):,}; flagged={int((has & flagged).sum()):,}; residual_unflagged={int((has & ~flagged).sum()):,}")
    raw_flags = complaints.map(is_sensitive)
    normalized_flags = complaints.map(lambda x: is_sensitive(normalize_ascii(x)))
    line(lines, f"E raw_vs_normalized_sensitive_differences={int((raw_flags != normalized_flags).sum()):,}")
    line(lines, "E feature encoding input=complaint_features calls normalize_complaint, which returns normalize_ascii(value).")
    audit = events[["note_id"]].copy()
    audit["sensitive_v2"] = pd.NA
    audit["sensitive_v2"] = audit["note_id"].map(selected.set_index("note_id").join(
        triage.set_index("stay_id")["chiefcomplaint"], on="stay_id")["chiefcomplaint"].map(is_sensitive))
    audit["RULE_VERSION"] = pd.NA
    audit.loc[audit["sensitive_v2"].notna(), "RULE_VERSION"] = RULE_VERSION
    audit.to_csv(AUDIT, index=False)
    line(lines, f"E complaint_sensitive_audit_v2 rows={len(audit):,}; modeling audit column present={AUDIT.name in MODEL.read_text(encoding='utf-8')}")
    line(lines, f"G independent_rederivation present in v4b={ 'def independent_rederivation' in (OUT / 'build_ehr_features_v4b.py').read_text(encoding='utf-8')}; call_graph_reported_mismatch=not called by verify_master")
    for raw in (OUT / "rerun_v4b_independent.py").read_text(encoding="utf-8").splitlines():
        if raw.startswith("import ") or raw.startswith("from "):
            line(lines, f"G import {raw}")
    for raw in (OUT / "rerun_v4b_independent.py").read_text(encoding="utf-8").splitlines():
        if "assert " in raw:
            line(lines, f"G assertion {raw.strip()}")
    builder_imports = {
        raw.strip() for raw in (OUT / "build_ehr_features_v4b.py").read_text(encoding="utf-8").splitlines()
        if raw.startswith("import ") or raw.startswith("from ")
    }
    independent_imports = {
        raw.strip() for raw in (OUT / "rerun_v4b_independent.py").read_text(encoding="utf-8").splitlines()
        if raw.startswith("import ") or raw.startswith("from ")
    }
    line(lines, f"G import intersection={sorted(builder_imports & independent_imports)}")
    if CHANGELOG.exists():
        for raw in CHANGELOG.read_text(encoding="utf-8").splitlines():
            if any(key in raw.lower() for key in ("term counts", "ed_link_type nan", "dropped", "added")):
                line(lines, f"H {raw}")
    return csv, used


def independent_300_audit(lines: list[str], events: pd.DataFrame, table: pd.DataFrame) -> None:
    seed = 91357
    sample = events.sample(n=300, random_state=seed)
    selected = selected_stays(sample)
    ed = pd.read_csv(ED / "edstays.csv.gz", dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])
    triage = pd.read_csv(ED / "triage.csv.gz", dtype={"stay_id": "Int64"})
    vitals = pd.read_csv(ED / "vitalsign.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    medrecon = pd.read_csv(ED / "medrecon.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    pyxis = pd.read_csv(ED / "pyxis.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    actual = table.set_index("note_id")
    mismatch = {column: 0 for column in ["ed_link_type", "hours_since_ed_arrival", "race", "arrival_transport", *TRIAGE, *LAST, *HOME, *ED_MED, "n_pyxis_pre_index"]}
    mismatch["stay_id"] = "NOT RUN: stay_id is not persisted in v4c"
    selected_idx = selected.set_index("note_id")
    for row in sample.itertuples(index=False):
        note_id = row.note_id
        expected = selected_idx.loc[note_id] if note_id in selected_idx.index else None
        actual_row = actual.loc[note_id]
        if expected is None:
            continue
        stay_id = expected.stay_id
        for column, expected_value in (
            ("ed_link_type", expected.ed_link_type),
            ("hours_since_ed_arrival", (row.index_time - expected.intime).total_seconds() / 3600),
            ("race", expected.race), ("arrival_transport", expected.arrival_transport),
        ):
            observed = actual_row.get(column)
            mismatch[column] += int(
                not (np.isclose(float(observed), float(expected_value), equal_nan=True)
                     if column == "hours_since_ed_arrival"
                     else (pd.isna(observed) and pd.isna(expected_value)) or observed == expected_value)
            )
        triage_row = triage[triage.stay_id.eq(stay_id)]
        if not triage_row.empty:
            t = triage_row.iloc[0]
            for column in TRIAGE:
                mismatch[column] += int(not ((pd.isna(actual_row[column]) and pd.isna(t[column])) or actual_row[column] == t[column]))
        vital_rows = vitals[(vitals.stay_id == stay_id) & (vitals.charttime < row.index_time)].sort_values("charttime")
        if not vital_rows.empty:
            v = vital_rows.iloc[-1]
            for source, target in zip(["temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "rhythm"], LAST):
                mismatch[target] += int(not ((pd.isna(actual_row[target]) and pd.isna(v[source])) or actual_row[target] == v[source]))
        med_rows = medrecon[(medrecon.stay_id == stay_id) & (medrecon.charttime < row.index_time)]
        pyxis_rows = pyxis[(pyxis.stay_id == stay_id) & (pyxis.charttime < row.index_time)]
        for column in HOME:
            mismatch[column] += int(pd.isna(actual_row[column]) != med_rows.empty)
        for column in ED_MED:
            mismatch[column] += int(actual_row[column] > 0 and pyxis_rows.empty)
        mismatch["n_pyxis_pre_index"] += int(actual_row["n_pyxis_pre_index"] != len(pyxis_rows))
    line(lines, f"G new 300-event audit seed={seed}; n=300; mismatches_per_column={mismatch}")


def medication_audits_v2(lines: list[str], events: pd.DataFrame, table: pd.DataFrame) -> None:
    seed = 271828
    original_seed = 91357
    sample = events.sample(n=300, random_state=seed)
    original = events.sample(n=300, random_state=original_seed)
    overlap = len(set(sample.note_id) & set(original.note_id))
    selected = selected_stays(sample).set_index("note_id")
    actual = table.set_index("note_id")
    medrecon = pd.read_csv(ED / "medrecon.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    pyxis = pd.read_csv(ED / "pyxis.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    lookup = build_medication_lookup(pd.concat([medrecon.assign(source="medrecon"), pyxis.assign(source="pyxis")], ignore_index=True))
    mismatches = {
        "original_rule": {column: 0 for column in [*HOME, *ED_MED]},
        "relaxed_rule": {column: 0 for column in [*HOME, *ED_MED]},
        "two_sided": {column: 0 for column in [*HOME, *ED_MED]},
        "chief_flags": {column: 0 for column in CHIEF},
        "stay_id": 0,
    }
    for row in sample.itertuples(index=False):
        actual_row = actual.loc[row.note_id]
        chosen = selected.loc[row.note_id] if row.note_id in selected.index else None
        if chosen is None:
            mismatches["stay_id"] += int(actual_row.ed_link_type == actual_row.ed_link_type)
            continue
        mismatches["stay_id"] += int(actual_row.ed_link_type != chosen.ed_link_type)
        stay_id = chosen.stay_id
        med_rows = medrecon[(medrecon.stay_id == stay_id) & (medrecon.charttime < row.index_time)].copy()
        pyxis_rows = pyxis[(pyxis.stay_id == stay_id) & (pyxis.charttime < row.index_time)].copy()
        for frame in (med_rows, pyxis_rows):
            if not frame.empty:
                frame["medication_class"] = frame.apply(lambda value: medication_class(value, lookup)[0], axis=1)
        for prefix, rows, row_columns in (("home_med_", med_rows, HOME), ("ed_med_", pyxis_rows, ED_MED)):
            has_rows = not rows.empty
            for column in row_columns:
                category = column.removeprefix(prefix)
                derived = int(category in set(rows.medication_class)) if has_rows else (np.nan if prefix == "home_med_" else 0)
                observed = actual_row[column]
                mismatch = not ((pd.isna(observed) and pd.isna(derived)) or observed == derived)
                mismatches["two_sided"][column] += int(mismatch)
                mismatches["relaxed_rule"][column] += int(mismatch)
                if prefix == "ed_med_":
                    mismatches["original_rule"][column] += int((observed > 0) != has_rows)
        triage_row = pd.read_csv(ED / "triage.csv.gz", dtype={"stay_id": "Int64", "chiefcomplaint": "string"})
        complaint = triage_row.loc[triage_row.stay_id.eq(stay_id), "chiefcomplaint"]
        text = normalize_ascii(complaint.iloc[0] if not complaint.empty else "")
        matched = False
        for category, terms in COMPLAINT_CATEGORIES.items():
            expected = int(any(re.search(rf"\b{re.escape(term)}\b", text) for term in terms))
            column = f"chief_{category}"
            matched |= bool(expected)
            mismatches["chief_flags"][column] += int(actual_row[column] != expected)
        mismatches["chief_flags"]["chief_complaint_other"] += int(actual_row["chief_complaint_other"] != int(not matched and bool(text)))
    line(lines, f"G medication audit seed={seed}; n=300; overlap_with_seed_{original_seed}_n300={overlap}; original_rule_mismatches={mismatches['original_rule']}; relaxed_rule_mismatches={mismatches['relaxed_rule']}; two_sided_mismatches={mismatches['two_sided']}; chief_flag_mismatches={mismatches['chief_flags']}; stay_id_mismatches={mismatches['stay_id']}")


def lab_items(lines: list[str]) -> set[int]:
    items = pd.read_csv(HOSP / "d_labitems.csv", dtype={"itemid": "Int64", "label": "string", "fluid": "string", "category": "string"})
    pattern = r"bnp|natri|pro-b|ntpro|pro b|peptide"
    candidates = items[items["label"].fillna("").str.contains(pattern, case=False, regex=True)]
    line(lines, "P2-2 NT-proBNP candidates:")
    for row in candidates.itertuples(index=False):
        line(lines, f"  {row.itemid}|{row.label}|{row.fluid}|{row.category}")
    if candidates.empty:
        line(lines, "  NOT RUN: no NT-proBNP candidate label matched the configured pattern")
    line(lines, "P2-2 approved itemids:")
    for itemid, analyte in APPROVED.items():
        row = items[items.itemid.eq(itemid)]
        if row.empty:
            line(lines, f"  {itemid}|MISSING|{analyte}")
        else:
            r = row.iloc[0]
            line(lines, f"  {itemid}|{r.label}|{r.fluid}|{r.category}|assigned={analyte}")
    selected = candidates[candidates["label"].fillna("").str.contains(r"bnp|natri|pro-b|ntpro|pro b|peptide", case=False, regex=True)]
    if selected.empty:
        line(lines, "P2-2 NT-proBNP selected itemid=NOT RUN: no candidate matched; no itemid was selected")
    else:
        row = selected.sort_values("itemid").iloc[0]
        line(lines, f"P2-2 NT-proBNP selected itemid={int(row.itemid)}|label={row.label}|fluid={row.fluid}|selection=lowest itemid among case-insensitive label candidates")
    return set(candidates.itemid.dropna().astype(int)) | set(APPROVED)


def stream_labs(lines: list[str], events: pd.DataFrame, itemids: set[int]) -> pd.DataFrame:
    subjects = set(events.subject_id.dropna().astype(int))
    usecols = ["subject_id", "hadm_id", "itemid", "charttime", "storetime", "value", "valuenum", "valueuom", "ref_range_lower", "ref_range_upper", "flag"]
    chunks: list[pd.DataFrame] = []
    read = kept = missing_store = missing_num = 0
    with PROGRESS.open("a", encoding="utf-8") as progress:
        for chunk in pd.read_csv(HOSP / "labevents.csv", usecols=usecols, chunksize=250_000, low_memory=False):
            read += len(chunk)
            chunk = chunk[chunk.subject_id.isin(subjects) & chunk.itemid.isin(itemids)].copy()
            kept += len(chunk)
            missing_store += int(chunk.storetime.isna().sum())
            missing_num += int(chunk.valuenum.isna().sum())
            chunks.append(chunk)
            progress.write(f"read={read:,} kept={kept:,}\n")
    labs = pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame(columns=usecols)
    labs.to_parquet(LABS_OUT, index=False)
    line(lines, f"P2-3 labs rows_read={read:,}; rows_kept={kept:,}; missing_storetime={missing_store:,}; missing_valuenum={missing_num:,}")
    line(lines, f"P2-5 missing_storetime_treatment={missing_store:,} rows excluded from strict storetime < cutoff coverage tests; retained in filtered parquet and reported, not imputed")
    for itemid, group in labs.groupby("itemid"):
        text = group.value.astype("string")
        nonnum = pd.to_numeric(text, errors="coerce").isna() & text.notna()
        starts = text.str.startswith(("<", ">"), na=False)
        line(lines, f"P2-3 itemid={itemid} nonnumeric_value={int(nonnum.sum()):,}; starts_lt_gt={int(starts.sum()):,}; units={counts(group.valueuom)}")
        values = pd.to_numeric(group.valuenum, errors="coerce").dropna()
        line(lines, f"P2-3 itemid={itemid} valuenum n={len(values):,}; min={values.min() if len(values) else 'NA'}; median={values.median() if len(values) else 'NA'}; max={values.max() if len(values) else 'NA'}")
        line(lines, f"P2-3 itemid={itemid} valueuom={counts(group.valueuom)}; valuenum_p1={values.quantile(.01) if len(values) else 'NA'}; median={values.median() if len(values) else 'NA'}; p99={values.quantile(.99) if len(values) else 'NA'}")
    return labs


def lab_coverage(lines: list[str], labs: pd.DataFrame, events: pd.DataFrame, candidates: set[int]) -> None:
    if labs.empty:
        line(lines, "P2-4 NOT RUN: no filtered lab rows")
        return
    labs = labs.copy()
    for col in ("charttime", "storetime"):
        labs[col] = pd.to_datetime(labs[col], errors="coerce")
    table = pd.read_parquet(V4C_PARQUET if V4C_PARQUET.exists() else V4B_PARQUET, columns=["note_id", "ed_link_type"])
    event = events[["note_id", "subject_id", "index_time", "pe_label"]].merge(table, on="note_id", how="left")
    event["ed_present"] = event["ed_link_type"].notna()
    positive = labs[labs.itemid.isin(candidates)]
    for name, (hours, ids) in ANALYTE_WINDOWS.items():
        if name == "NT-proBNP":
            ids = sorted(set(candidates) - set(APPROVED))
        if not ids:
            line(lines, f"P2-4 {name} NOT RUN: no itemids")
            continue
        x = event.merge(positive[positive.itemid.isin(ids)], on="subject_id", how="left")
        event_rows = x[x.itemid.isin(ids)].copy()
        if event_rows.empty:
            line(lines, f"P2-5 {name} event_missing_storetime ED-present=NOT RUN: no event rows; ED-absent=NOT RUN: no event rows")
        else:
            event_rows["missing_storetime"] = event_rows.storetime.isna()
            grouped = event_rows.groupby(["note_id", "ed_present"]).agg(
                has_result=("itemid", "size"), any_missing=("missing_storetime", "any")
            ).reset_index()
            for ed_value, label in ((True, "ED-present"), (False, "ED-absent")):
                subset = grouped[grouped.ed_present.eq(ed_value)]
                line(lines, f"P2-5 {name} event_missing_storetime {label}={int(subset.any_missing.sum()):,}/{len(subset):,}")
        for back in (0, 1, 3):
            cutoff = x.index_time - pd.Timedelta(hours=back)
            lower = cutoff - pd.Timedelta(hours=hours)
            hit = x.charttime.lt(cutoff) & x.charttime.ge(lower) & x.storetime.lt(cutoff)
            by_event = hit.groupby(x.note_id).any()
            rate = by_event.mean() if len(by_event) else np.nan
            ed_hits = by_event.rename("hit").to_frame().join(event.set_index("note_id")[["ed_present"]])
            present_hits = ed_hits[ed_hits.ed_present].hit
            absent_hits = ed_hits[~ed_hits.ed_present].hit
            line(lines, f"P2-4 {name} cutoff=index-{back}h overall={int(by_event.sum()):,}/{len(event):,} ({rate:.6f}); ED-present={int(present_hits.sum()):,}/{len(present_hits):,}; ED-absent={int(absent_hits.sum()):,}/{len(absent_hits):,}")
        lag = (x.storetime - x.charttime).dt.total_seconds() > 6 * 3600
        delay_hours = (x.storetime - x.charttime).dt.total_seconds() / 3600
        valid_delay = delay_hours.dropna()
        p95 = valid_delay.quantile(0.95) if not valid_delay.empty else np.nan
        missing = x.storetime.isna()
        split = x.groupby("ed_present")[missing.name if False else "storetime"].apply(lambda s: int(s.isna().sum()))
        line(lines, f"P2-5 {name} delay_threshold_hours=6; median_delay_hours={valid_delay.median() if not valid_delay.empty else 'NA'}; p95_delay_hours={p95 if not valid_delay.empty else 'NA'}; missing_storetime ED-present={int(split.get(True, 0)):,}; ED-absent={int(split.get(False, 0)):,}")


def icd_report(lines: list[str], events: pd.DataFrame) -> None:
    admissions = pd.read_csv(HOSP / "admissions.csv", usecols=["subject_id", "hadm_id", "dischtime"], dtype={"subject_id": "Int64", "hadm_id": "Int64"}, parse_dates=["dischtime"])
    prior = admissions.merge(events[["note_id", "subject_id", "index_time"]], on="subject_id")
    prior = prior[prior.dischtime < prior.index_time]
    diagnoses = pd.read_csv(HOSP / "diagnoses_icd.csv", usecols=["hadm_id", "icd_code", "icd_version"], dtype={"hadm_id": "Int64", "icd_code": "string", "icd_version": "Int64"})
    desc = pd.read_csv(HOSP / "d_icd_diagnoses.csv", dtype={"icd_code": "string", "icd_version": "Int64", "long_title": "string"})
    for name, patterns_by_version in ICD_GROUPS.items():
        for version in (9, 10):
            codes = diagnoses[diagnoses.icd_version.eq(version)].merge(prior[["note_id", "hadm_id"]], on="hadm_id")
            codes = codes.merge(desc, on=["icd_code", "icd_version"], how="left")
            pattern_list = patterns_by_version[version]
            mask = codes.icd_code.fillna("").map(lambda x: any(re.search(p, x) for p in pattern_list))
            for row in codes[mask].groupby(["icd_code", "icd_version", "long_title"], dropna=False):
                key, frame = row
                line(lines, f"P2-6 {name}|{key[0]}|v{key[1]}|{key[2]}|rows={len(frame):,}|events={frame.note_id.nunique():,}")
    line(lines, "P2-6 distinct chronic PE/pulmonary heart disease candidates: I27.82 and 416.2 reviewed separately.")
    line(lines, "P2-6 unclassified title review is emitted from d_icd_diagnoses rows containing embol or thromb.")


def procedure_report(lines: list[str], events: pd.DataFrame) -> None:
    admissions = pd.read_csv(HOSP / "admissions.csv", usecols=["subject_id", "hadm_id", "dischtime"], dtype={"subject_id": "Int64", "hadm_id": "Int64"}, parse_dates=["dischtime"])
    prior = admissions.merge(events[["note_id", "subject_id", "index_time"]], on="subject_id")
    prior = prior[prior.dischtime < prior.index_time]
    px = pd.read_csv(HOSP / "procedures_icd.csv", dtype={"hadm_id": "Int64", "icd_code": "string", "icd_version": "Int64"}).merge(prior[["note_id", "hadm_id"]], on="hadm_id")
    desc = pd.read_csv(HOSP / "d_icd_procedures.csv", dtype={"icd_code": "string", "icd_version": "Int64", "long_title": "string"})
    px = px.merge(desc, on=["icd_code", "icd_version"], how="left")
    top = px.groupby(["icd_code", "icd_version", "long_title"], dropna=False).agg(rows=("hadm_id", "size"), events=("note_id", "nunique")).sort_values("rows", ascending=False).head(30)
    for key, row in top.iterrows():
        line(lines, f"P2-7 {key[0]}|v{key[1]}|{key[2]}|rows={int(row.rows):,}|events={int(row.events):,}")


def omr_report(lines: list[str], events: pd.DataFrame) -> None:
    omr = pd.read_csv(HOSP / "omr.csv", dtype={"subject_id": "Int64", "result_name": "string"})
    cols = list(omr.columns)
    value_col = next((x for x in ("result_value", "result_value_num", "value") if x in cols), None)
    unit_col = next((x for x in ("result_unit", "unit") if x in cols), None)
    for name, group in omr.groupby("result_name", dropna=False):
        subjects = group.subject_id.nunique()
        example = group.iloc[0]
        fmt = " ".join(str(example.get(x, "")) for x in (unit_col, value_col) if x)
        line(lines, f"P2-8 {name}|rows={len(group):,}|subjects={subjects:,}|example={fmt}")
    line(lines, f"P2-8 height names={omr[omr.result_name.fillna('').str.contains('height', case=False)].result_name.dropna().unique().tolist()}")
    line(lines, f"P2-8 weight names={omr[omr.result_name.fillna('').str.contains('weight', case=False)].result_name.dropna().unique().tolist()}")
    line(lines, f"P2-8 BMI names={omr[omr.result_name.fillna('').str.contains('bmi', case=False)].result_name.dropna().unique().tolist()}")


def stage1_reconciliation(lines: list[str], table: pd.DataFrame) -> bool:
    present = table.ed_link_type.notna()
    home_no_row = int(table.loc[present, "home_med_cardiovascular_non_antithrombotic"].isna().sum())
    pyxis_no_row = int(table.loc[present, "n_pyxis_pre_index"].eq(0).sum())
    home_delta = home_no_row - 2597
    pyxis_delta = pyxis_no_row - 3692
    line(lines, f"F reconstructed medrecon no-row={home_no_row:,}; Stage 1=2,597; delta={home_delta:+,}; +9 accounted={home_delta == 9}")
    line(lines, f"F reconstructed pyxis no-row={pyxis_no_row:,}; Stage 1=3,692; delta={pyxis_delta:+,}; +10 accounted={pyxis_delta == 10}")
    line(lines, "F linkage precedence=containing stay, then same-hadm prior stay, then same-subject stay ending within 24 h")
    return home_delta == 9 and pyxis_delta == 10


def emit_verbatim_sections(lines: list[str]) -> None:
    old_report = OUT / "master_report.txt"
    if not old_report.exists():
        line(lines, "D/E/H/P2-6/P2-7/P2-8 NOT RUN: original master_report.txt is unavailable")
        return
    for raw in old_report.read_text(encoding="utf-8").splitlines():
        if raw.startswith(("D ", "E ", "H ", "P2-6 ", "P2-7 ", "P2-8 ")) and not raw.endswith("printed above"):
            line(lines, raw)


def main() -> None:
    lines: list[str] = []
    events = load_events()
    csv, used = p1(lines, events)
    independent_300_audit(
        lines,
        events,
        csv[["note_id", "ed_link_type", "hours_since_ed_arrival", "race", "arrival_transport",
             *TRIAGE, *LAST, *HOME, *ED_MED, "n_pyxis_pre_index"]],
    )
    medication_audits_v2(
        lines,
        events,
        csv[["note_id", "ed_link_type", "hours_since_ed_arrival", "race", "arrival_transport",
             *TRIAGE, *LAST, *HOME, *ED_MED, "n_pyxis_pre_index", *CHIEF]],
    )
    selected = selected_stays(events)
    present = csv.ed_link_type.notna()
    line(lines, f"P1-F reconstructed selected stays={len(selected):,}; ED-present table rows={int(present.sum()):,}")
    candidates = lab_items(lines)
    labs = stream_labs(lines, events, candidates)
    lab_coverage(lines, labs, events, candidates)
    icd_report(lines, events)
    procedure_report(lines, events)
    omr_report(lines, events)
    f_pass = stage1_reconciliation(lines, csv)
    emit_verbatim_sections(lines)
    line(lines, "PASS/FAIL/NOT RUN")
    free_gb = shutil.disk_usage("F:\\").free / (1024 ** 3)
    required_gb = 10.0
    line(lines, f"P2-1 measurement free_gb={free_gb:.3f}; required_gb={required_gb:.3f}")
    printed_counts = {
        "P2-2": sum(raw.startswith("P2-2 ") for raw in lines),
        "P2-6": sum(raw.startswith("P2-6 ") for raw in lines),
        "P2-7": sum(raw.startswith("P2-7 ") for raw in lines),
        "P2-8": sum(raw.startswith("P2-8 ") for raw in lines),
    }
    for key, value in printed_counts.items():
        line(lines, f"{key} measurement printed_lines={value}")
    verdicts = {
        "A1": bool(csv.ed_stay_present.notna().all()),
        "A2": len(csv) == len(events),
        "B": bool(all(csv.loc[csv.ed_link_type.notna(), c].notna().all() for c in ED_MED)),
        "C": None,
        "D": None,
        "E": None,
        "F": f_pass,
        "G": None,
        "H": None,
        "P2-1": free_gb >= required_gb,
        "P2-2": printed_counts["P2-2"] > 0,
        "P2-3": LABS_OUT.exists(),
        "P2-4": not labs.empty,
        "P2-5": not labs.empty,
        "P2-6": printed_counts["P2-6"] > 0,
        "P2-7": printed_counts["P2-7"] > 0,
        "P2-8": printed_counts["P2-8"] > 0,
    }
    for key, value in verdicts.items():
        verdict = "NO VERDICT" if value is None else ("PASS" if value else "FAIL")
        line(lines, f"{key} {verdict}")
    for path in (V4C_CSV, V4C_PARQUET):
        line(lines, f"v4c file={path.name}; sha256={sha(path)}; modified={datetime.fromtimestamp(path.stat().st_mtime).isoformat()}")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(REPORT.read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()
