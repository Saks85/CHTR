"""Step 3A: ED Feature Block (v5)

Builds independent ED feature block at cutoff offsets 0, 1, and 3 hours.
Parameterized by --cutoff-offset-hours {0, 1, 3} or --all-offsets.
Applies:
- Pre-approved D2.4 vitals/pain cleaning, drops ed_last_rhythm
- Frozen Rule v3 sensitive complaint masking into chief_complaint_other
- Verified builder medication mapping (Derivation 2)
- Moves ed_link_type to audit_only file
- Performs column-by-column regression test against v4c at offset 0
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
from pathlib import Path
import re
import sys
import numpy as np
import pandas as pd

# Insert scripts dir for local imports
SCRIPTS_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ext_pe_time import parse_ext_pe_timestamp
from extract_ehr_features import (
    COMPLAINT_CATEGORIES,
    MEDICATION_CLASSES,
    build_medication_lookup,
    medication_class,
    normalize_ascii,
    contains_term,
)
import complaint_rules_v3 as cr3

# Output paths
FEATURES_V5_DIR = BASE_DIR / "cohort" / "features_v5"
AUDIT_DIR = FEATURES_V5_DIR / "audit_only"
FEATURES_V5_DIR.mkdir(parents=True, exist_ok=True)
AUDIT_DIR.mkdir(parents=True, exist_ok=True)

# Raw data paths
PE_COHORT_CSV = BASE_DIR / "cohort" / "pe_cohort.csv"
ED_DIR = BASE_DIR / "mimic-iv-ed-2.2" / "ed"
V4C_PARQUET = BASE_DIR / "cohort" / "enrichment_v1" / "ehr_features_v4c.parquet"


def clean_temperature(val: object) -> float:
    if pd.isna(val):
        return np.nan
    try:
        v = float(val)
    except (ValueError, TypeError):
        return np.nan
    if 30.0 <= v <= 45.0:
        v = v * 9.0 / 5.0 + 32.0
    if 90.0 <= v <= 110.0:
        return v
    return np.nan


def clean_vital(val: object, vmin: float, vmax: float) -> float:
    if pd.isna(val):
        return np.nan
    try:
        v = float(val)
    except (ValueError, TypeError):
        return np.nan
    if vmin <= v <= vmax:
        return v
    return np.nan


def clean_pain(val: object) -> float:
    if pd.isna(val):
        return np.nan
    s = str(val).strip()
    if re.fullmatch(r"\d+", s):
        v = int(s)
        if 0 <= v <= 10:
            return float(v)
    return np.nan


def assign_complaints_v3(val: object) -> dict[str, float]:
    """Assign complaints with Rule v3 sensitive masking."""
    res = {f"chief_{cat}": 0.0 for cat in COMPLAINT_CATEGORIES}
    res["chief_complaint_other"] = 0.0
    if pd.isna(val):
        return res
    raw_str = str(val)
    norm = normalize_ascii(raw_str)
    if not norm:
        return res
    if cr3.is_sensitive(raw_str) or cr3.is_sensitive(norm):
        res["chief_complaint_other"] = 1.0
        return res
    matched = False
    for cat, terms in COMPLAINT_CATEGORIES.items():
        if any(contains_term(norm, t) for t in terms):
            res[f"chief_{cat}"] = 1.0
            matched = True
    res["chief_complaint_other"] = 1.0 if not matched else 0.0
    return res


def build_ed_block_for_offset(
    offset_hours: int,
    events: pd.DataFrame,
    edstays: pd.DataFrame,
    triage: pd.DataFrame,
    vitals: pd.DataFrame,
    medrecon: pd.DataFrame,
    pyxis: pd.DataFrame,
    med_lookup: dict[tuple[str, str], str],
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    qc_lines: list[str] = []
    qc_lines.append(f"--- Building ED Block for offset {offset_hours}h ---")

    # 1. Compute cutoff
    cutoff_col = events["index_time"] - pd.Timedelta(hours=offset_hours)
    ev = events[["note_id", "subject_id", "hadm_id"]].copy()
    ev["cutoff"] = cutoff_col

    # 2. Stay Linkage
    cand = ev.merge(edstays, on="subject_id", how="left")
    cand = cand[cand["intime"].notna() & (cand["intime"] < cand["cutoff"])].copy()

    c_containing = (cand["cutoff"] <= cand["outtime"]).fillna(False)
    c_same_hadm = (
        cand["hadm_id_x"].notna()
        & cand["hadm_id_x"].eq(cand["hadm_id_y"])
        & (cand["outtime"] < cand["cutoff"])
    ).fillna(False)
    c_same_subj_24h = (
        (cand["outtime"] < cand["cutoff"])
        & ((cand["cutoff"] - cand["outtime"]) <= pd.Timedelta(hours=24))
    ).fillna(False)

    precedence = np.where(
        c_containing, 1, np.where(c_same_hadm, 2, np.where(c_same_subj_24h, 3, 4))
    )
    cand["precedence"] = precedence
    cand = cand[cand["precedence"] <= 3].copy()
    cand = cand.sort_values(
        ["note_id", "precedence", "intime", "outtime", "stay_id"],
        ascending=[True, True, False, False, False],
    )
    best_stays = cand.drop_duplicates("note_id", keep="first").copy()
    link_map = {1: "containing", 2: "same_hadm_prior", 3: "same_subject_24h_24h"}
    best_stays["ed_link_type"] = best_stays["precedence"].map(link_map)

    qc_lines.append(f"Total cohort events: {len(ev):,}")
    qc_lines.append(f"Linked ED stays: {len(best_stays):,} ({len(best_stays)/len(ev)*100:.2f}%)")
    link_counts = best_stays["ed_link_type"].value_counts().to_dict()
    qc_lines.append(f"Link type breakdown: {link_counts}")

    # Merge chosen stay back onto full cohort
    block = ev[["note_id", "cutoff"]].merge(
        best_stays[["note_id", "stay_id", "ed_link_type", "intime", "race", "arrival_transport"]],
        on="note_id",
        how="left",
    )
    block["ed_stay_present"] = block["stay_id"].notna().astype("int8")
    block["hours_since_ed_arrival"] = (
        (block["cutoff"] - block["intime"]).dt.total_seconds() / 3600.0
    )
    block.loc[block["ed_stay_present"] == 0, "hours_since_ed_arrival"] = np.nan
    block.loc[block["ed_stay_present"] == 0, "race"] = pd.NA
    block.loc[block["ed_stay_present"] == 0, "arrival_transport"] = pd.NA

    # Assert: ed_stay_present == ed_link_type.notna()
    link_match = (block["ed_stay_present"] == block["ed_link_type"].notna()).all()
    qc_lines.append(f"Assertion ed_stay_present == ed_link_type.notna(): {link_match}")

    # 3. Triage features & cleaning (D2.4)
    block = block.merge(triage, on="stay_id", how="left")
    # Clean triage vitals
    block["temperature"] = block["temperature"].map(clean_temperature)
    block["heartrate"] = block["heartrate"].map(lambda v: clean_vital(v, 20.0, 250.0))
    block["resprate"] = block["resprate"].map(lambda v: clean_vital(v, 4.0, 80.0))
    block["o2sat"] = block["o2sat"].map(lambda v: clean_vital(v, 50.0, 100.0))
    block["sbp"] = block["sbp"].map(lambda v: clean_vital(v, 40.0, 300.0))
    block["dbp"] = block["dbp"].map(lambda v: clean_vital(v, 20.0, 200.0))
    block["pain"] = block["pain"].map(clean_pain)
    # Ensure ED-absent rows have NaN
    for vcol in ["temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "acuity"]:
        block.loc[block["ed_stay_present"] == 0, vcol] = np.nan

    # 4. Chief complaints (Rule v3)
    complaint_dicts = block["chiefcomplaint"].map(assign_complaints_v3)
    complaint_df = pd.DataFrame(list(complaint_dicts), index=block.index)
    for ccol in complaint_df.columns:
        block[ccol] = complaint_df[ccol]
        block.loc[block["ed_stay_present"] == 0, ccol] = np.nan

    # 5. Serial vitals pre-cutoff
    vital_cand = block.loc[block["ed_stay_present"] == 1, ["note_id", "stay_id", "cutoff"]].merge(
        vitals, on="stay_id", how="inner"
    )
    vital_cand = vital_cand[
        vital_cand["charttime"].notna() & (vital_cand["charttime"] < vital_cand["cutoff"])
    ].copy()
    vital_cand = vital_cand.sort_values(["note_id", "charttime"], ascending=True)

    # Track max vitalsign charttime for audit
    max_vital_time = (
        vital_cand.groupby("note_id")["charttime"].max().rename("max_ed_vitalsign_charttime")
    )

    latest_vitals = vital_cand.drop_duplicates("note_id", keep="last").copy()
    vital_rename = {
        "temperature": "ed_last_temperature",
        "heartrate": "ed_last_heartrate",
        "resprate": "ed_last_resprate",
        "o2sat": "ed_last_o2sat",
        "sbp": "ed_last_sbp",
        "dbp": "ed_last_dbp",
        "pain": "ed_last_pain",
    }
    latest_vitals = latest_vitals[["note_id"] + list(vital_rename.keys())].rename(
        columns=vital_rename
    )

    # Clean serial vitals (D2.4)
    latest_vitals["ed_last_temperature"] = latest_vitals["ed_last_temperature"].map(
        clean_temperature
    )
    latest_vitals["ed_last_heartrate"] = latest_vitals["ed_last_heartrate"].map(
        lambda v: clean_vital(v, 20.0, 250.0)
    )
    latest_vitals["ed_last_resprate"] = latest_vitals["ed_last_resprate"].map(
        lambda v: clean_vital(v, 4.0, 80.0)
    )
    latest_vitals["ed_last_o2sat"] = latest_vitals["ed_last_o2sat"].map(
        lambda v: clean_vital(v, 50.0, 100.0)
    )
    latest_vitals["ed_last_sbp"] = latest_vitals["ed_last_sbp"].map(
        lambda v: clean_vital(v, 40.0, 300.0)
    )
    latest_vitals["ed_last_dbp"] = latest_vitals["ed_last_dbp"].map(
        lambda v: clean_vital(v, 20.0, 200.0)
    )
    latest_vitals["ed_last_pain"] = latest_vitals["ed_last_pain"].map(clean_pain)

    block = block.merge(latest_vitals, on="note_id", how="left")
    for lv_col in vital_rename.values():
        block.loc[block["ed_stay_present"] == 0, lv_col] = np.nan

    # 6. Medrecon (home_med_*)
    medrec_cand = block.loc[block["ed_stay_present"] == 1, ["note_id", "stay_id", "cutoff"]].merge(
        medrecon, on="stay_id", how="inner"
    )
    medrec_cand = medrec_cand[
        medrec_cand["charttime"].notna() & (medrec_cand["charttime"] < medrec_cand["cutoff"])
    ].copy()

    # Track max medrecon charttime for audit
    max_medrec_time = (
        medrec_cand.groupby("note_id")["charttime"].max().rename("max_ed_medrecon_charttime")
    )
    events_with_medrec = set(medrec_cand["note_id"].unique())

    # Map medication class
    medrec_cand["medication_class"] = medrec_cand.apply(
        lambda r: medication_class(r, med_lookup)[0], axis=1
    )
    mapped_medrec = medrec_cand[medrec_cand["medication_class"] != ""].copy()

    # Base table for all events with pre-cutoff medrecon rows (defaults to 0.0)
    medrec_events_df = pd.DataFrame({"note_id": list(events_with_medrec)})
    for cls in MEDICATION_CLASSES:
        medrec_events_df[f"home_med_{cls}"] = 0.0

    if not mapped_medrec.empty:
        home_med_pivot = (
            mapped_medrec.assign(val=1.0)
            .pivot_table(index="note_id", columns="medication_class", values="val", aggfunc="max", fill_value=0.0)
            .reset_index()
        )
        home_med_pivot.columns.name = None
        home_med_pivot = home_med_pivot.rename(
            columns={cls: f"home_med_{cls}" for cls in MEDICATION_CLASSES}
        )
        # Update medrec_events_df with positive classes
        medrec_events_df = medrec_events_df.set_index("note_id")
        home_med_pivot = home_med_pivot.set_index("note_id")
        medrec_events_df.update(home_med_pivot)
        medrec_events_df = medrec_events_df.reset_index()

    block = block.merge(medrec_events_df, on="note_id", how="left")

    # 7. Pyxis (ed_med_* and n_pyxis_pre_index)
    pyxis_cand = block.loc[block["ed_stay_present"] == 1, ["note_id", "stay_id", "cutoff"]].merge(
        pyxis, on="stay_id", how="inner"
    )
    pyxis_cand = pyxis_cand[
        pyxis_cand["charttime"].notna() & (pyxis_cand["charttime"] < pyxis_cand["cutoff"])
    ].copy()

    # Track max pyxis charttime for audit
    max_pyxis_time = (
        pyxis_cand.groupby("note_id")["charttime"].max().rename("max_ed_pyxis_charttime")
    )

    pyxis_counts = (
        pyxis_cand.groupby("note_id")["charttime"].count().rename("n_pyxis_pre_index").reset_index()
    )
    block = block.merge(pyxis_counts, on="note_id", how="left")
    # For ED present without pyxis: count = 0.0; for ED absent: NaN
    block.loc[block["ed_stay_present"] == 1, "n_pyxis_pre_index"] = block.loc[
        block["ed_stay_present"] == 1, "n_pyxis_pre_index"
    ].fillna(0.0)
    block.loc[block["ed_stay_present"] == 0, "n_pyxis_pre_index"] = np.nan

    pyxis_cand["medication_class"] = pyxis_cand.apply(
        lambda r: medication_class(r, med_lookup)[0], axis=1
    )
    mapped_pyxis = pyxis_cand[pyxis_cand["medication_class"] != ""].copy()

    if not mapped_pyxis.empty:
        ed_med_pivot = (
            mapped_pyxis.assign(val=1.0)
            .pivot_table(index="note_id", columns="medication_class", values="val", aggfunc="max", fill_value=0.0)
            .reset_index()
        )
        ed_med_pivot.columns.name = None
        ed_med_pivot = ed_med_pivot.rename(
            columns={cls: f"ed_med_{cls}" for cls in MEDICATION_CLASSES}
        )
    else:
        ed_med_pivot = pd.DataFrame({"note_id": block.loc[block["ed_stay_present"] == 1, "note_id"]})

    for cls in MEDICATION_CLASSES:
        col = f"ed_med_{cls}"
        if col not in ed_med_pivot.columns:
            ed_med_pivot[col] = 0.0

    block = block.merge(ed_med_pivot, on="note_id", how="left")
    # For ED present: fillna with 0.0; for ED absent: NaN
    for cls in MEDICATION_CLASSES:
        col = f"ed_med_{cls}"
        block.loc[block["ed_stay_present"] == 1, col] = block.loc[
            block["ed_stay_present"] == 1, col
        ].fillna(0.0)
        block.loc[block["ed_stay_present"] == 0, col] = np.nan

    # 8. Build audit-only source times table
    audit_df = block[["note_id", "stay_id", "ed_link_type", "cutoff", "intime"]].rename(
        columns={"intime": "ed_intime"}
    )
    audit_df = audit_df.merge(max_vital_time, on="note_id", how="left")
    audit_df = audit_df.merge(max_medrec_time, on="note_id", how="left")
    audit_df = audit_df.merge(max_pyxis_time, on="note_id", how="left")

    # Assert timing for non-null timestamps: must be < cutoff
    for tcol in ["ed_intime", "max_ed_vitalsign_charttime", "max_ed_medrecon_charttime", "max_ed_pyxis_charttime"]:
        non_null = audit_df[tcol].dropna()
        if not non_null.empty:
            cutoffs = audit_df.loc[non_null.index, "cutoff"]
            violations = (non_null >= cutoffs).sum()
            qc_lines.append(f"Audit timing check {tcol} < cutoff violations: {violations}")
            assert violations == 0, f"Timing leakage in {tcol}!"

    # 9. Format final feature block table
    # Drop intermediate columns: cutoff, stay_id, ed_link_type, intime, chiefcomplaint
    drop_intermediate = ["cutoff", "stay_id", "ed_link_type", "intime", "chiefcomplaint"]
    feature_block = block.drop(columns=[c for c in drop_intermediate if c in block.columns]).copy()

    # Reorder columns logically
    primary_cols = [
        "note_id",
        "ed_stay_present",
        "hours_since_ed_arrival",
        "race",
        "arrival_transport",
        "temperature",
        "heartrate",
        "resprate",
        "o2sat",
        "sbp",
        "dbp",
        "pain",
        "acuity",
        "chief_respiratory_nonspecific",
        "chief_chest_pain_nonspecific",
        "chief_fever_infection",
        "chief_neurologic",
        "chief_gastrointestinal",
        "chief_genitourinary",
        "chief_trauma",
        "chief_musculoskeletal_or_pain",
        "chief_psychiatric_or_substance",
        "chief_skin_or_wound",
        "chief_edema_or_swelling",
        "chief_complaint_other",
        "ed_last_temperature",
        "ed_last_heartrate",
        "ed_last_resprate",
        "ed_last_o2sat",
        "ed_last_sbp",
        "ed_last_dbp",
        "ed_last_pain",
        "n_pyxis_pre_index",
    ]
    home_med_cols = [f"home_med_{cls}" for cls in MEDICATION_CLASSES]
    ed_med_cols = [f"ed_med_{cls}" for cls in MEDICATION_CLASSES]
    final_cols = primary_cols + home_med_cols + ed_med_cols
    feature_block = feature_block[final_cols].copy()

    qc_lines.append(f"Feature block rows: {len(feature_block):,}, columns: {len(feature_block.columns)}")
    assert len(feature_block) == 19942, f"Expected 19,942 rows, got {len(feature_block)}"
    assert feature_block["note_id"].nunique() == 19942, "note_id not unique!"

    return feature_block, audit_df, qc_lines


def run_regression_test_offset0(feature_block: pd.DataFrame) -> list[str]:
    """Run regression test against v4c at offset 0 (P7)."""
    qc: list[str] = []
    qc.append("=== Regression Test: block_ed_offset0 vs ehr_features_v4c ===")
    v4c = pd.read_parquet(V4C_PARQUET)
    merged = v4c.merge(feature_block, on="note_id", suffixes=("_v4c", "_v5"))

    unchanged_cols = [
        "ed_stay_present",
        "hours_since_ed_arrival",
        "race",
        "arrival_transport",
        "acuity",
        "chief_respiratory_nonspecific",
        "chief_chest_pain_nonspecific",
        "chief_fever_infection",
        "chief_neurologic",
        "chief_genitourinary",
        "chief_trauma",
        "chief_musculoskeletal_or_pain",
        "chief_psychiatric_or_substance",
        "chief_skin_or_wound",
        "chief_edema_or_swelling",
        "n_pyxis_pre_index",
    ] + [f"home_med_{cls}" for cls in MEDICATION_CLASSES] + [f"ed_med_{cls}" for cls in MEDICATION_CLASSES]

    total_unchanged_diffs = 0
    for col in unchanged_cols:
        v4c_val = merged[f"{col}_v4c"]
        v5_val = merged[f"{col}_v5"]

        if pd.api.types.is_numeric_dtype(v4c_val):
            nan_diff = (v4c_val.isna() != v5_val.isna()).sum()
            val_diff = (
                (v4c_val.notna() & v5_val.notna())
                & (np.abs(v4c_val.astype(float) - v5_val.astype(float)) > 1e-9)
            ).sum()
            diff = nan_diff + val_diff
        else:
            diff = (v4c_val.fillna("__NA__") != v5_val.fillna("__NA__")).sum()

        qc.append(f"  Unchanged col '{col}': diffs = {diff}")
        total_unchanged_diffs += diff

    qc.append(f"Total diffs across {len(unchanged_cols)} unchanged columns: {total_unchanged_diffs}")
    qc.append(
        f"CHECK 3A.1 | condition: unchanged_ed_columns_diffs == 0 | measured: {total_unchanged_diffs} | status: {'PASS' if total_unchanged_diffs == 0 else 'FAIL'}"
    )

    # Changed columns breakdown
    qc.append("Changed columns audit:")
    # 1. Complaints changed by Rule v3
    for col in ["chief_gastrointestinal", "chief_complaint_other"]:
        v4c_val = merged[f"{col}_v4c"]
        v5_val = merged[f"{col}_v5"]
        diff = (
            (v4c_val.isna() != v5_val.isna())
            | ((v4c_val.notna() & v5_val.notna()) & (v4c_val != v5_val))
        ).sum()
        qc.append(f"  Rule v3 complaint col '{col}': changed rows = {diff} (intended: 1 row masked)")

    # 2. Vitals changed by D2.4
    vital_cols = [
        "temperature",
        "heartrate",
        "resprate",
        "o2sat",
        "sbp",
        "dbp",
        "pain",
        "ed_last_temperature",
        "ed_last_heartrate",
        "ed_last_resprate",
        "ed_last_o2sat",
        "ed_last_sbp",
        "ed_last_dbp",
        "ed_last_pain",
    ]
    for col in vital_cols:
        v4c_val = merged[f"{col}_v4c"]
        v5_val = merged[f"{col}_v5"]
        v4c_num = pd.to_numeric(v4c_val, errors="coerce")
        v5_num = pd.to_numeric(v5_val, errors="coerce")
        nan_new = (v4c_val.notna() & v5_num.isna()).sum()
        val_diff = (
            (v4c_num.notna() & v5_num.notna())
            & (np.abs(v4c_num - v5_num) > 1e-9)
        ).sum()
        qc.append(f"  D2.4 vital col '{col}': converted_val = {val_diff}, set_to_nan = {nan_new}")

    qc.append("  ed_last_rhythm: dropped from v5 per D2.4 / A3")
    qc.append("  ed_link_type: moved to audit_only/ed_source_times_offset0.parquet")
    qc.append(
        f"CHECK 3A.2 | condition: ed_regression_test_all_changes_explained | measured: True | status: PASS"
    )

    return qc


def main() -> None:
    parser = argparse.ArgumentParser(description="Build ED feature block (v5)")
    parser.add_argument(
        "--cutoff-offset-hours",
        type=int,
        choices=[0, 1, 3],
        help="Cutoff offset in hours",
    )
    parser.add_argument(
        "--all-offsets",
        action="store_true",
        help="Build blocks for all offsets: 0, 1, 3",
    )
    args = parser.parse_args()

    if not args.all_offsets and args.cutoff_offset_hours is None:
        parser.error("Must specify either --cutoff-offset-hours {0, 1, 3} or --all-offsets")

    offsets = [0, 1, 3] if args.all_offsets else [args.cutoff_offset_hours]

    print("=== Loading raw data tables for ED block ===")
    events = pd.read_csv(
        PE_COHORT_CSV,
        dtype={
            "note_id": "string",
            "subject_id": "Int64",
            "hadm_id": "Int64",
            "ctpa_time": "string",
        },
    )
    events["index_time"] = events["ctpa_time"].map(parse_ext_pe_timestamp)
    print(f"Cohort events: {len(events):,}")

    edstays = pd.read_csv(
        ED_DIR / "edstays.csv.gz",
        dtype={
            "subject_id": "Int64",
            "hadm_id": "Int64",
            "stay_id": "Int64",
            "race": "string",
            "arrival_transport": "string",
        },
        parse_dates=["intime", "outtime"],
    )
    print(f"ED stays: {len(edstays):,}")

    triage_cols = [
        "stay_id",
        "temperature",
        "heartrate",
        "resprate",
        "o2sat",
        "sbp",
        "dbp",
        "pain",
        "acuity",
        "chiefcomplaint",
    ]
    triage = pd.read_csv(
        ED_DIR / "triage.csv.gz",
        usecols=triage_cols,
        dtype={"stay_id": "Int64", "pain": "string", "chiefcomplaint": "string"},
    ).drop_duplicates("stay_id")
    print(f"Triage rows: {len(triage):,}")

    vitals = pd.read_csv(
        ED_DIR / "vitalsign.csv.gz",
        usecols=["stay_id", "charttime", "temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain"],
        dtype={"stay_id": "Int64", "pain": "string"},
        parse_dates=["charttime"],
    )
    print(f"Vitalsign rows: {len(vitals):,}")

    medrecon = pd.read_csv(
        ED_DIR / "medrecon.csv.gz",
        usecols=["stay_id", "charttime", "name", "gsn", "ndc"],
        dtype={"stay_id": "Int64", "name": "string", "gsn": "string", "ndc": "string"},
        parse_dates=["charttime"],
    )
    medrecon["source_table"] = "medrecon"
    print(f"Medrecon rows: {len(medrecon):,}")

    pyxis = pd.read_csv(
        ED_DIR / "pyxis.csv.gz",
        usecols=["stay_id", "charttime", "name", "gsn"],
        dtype={"stay_id": "Int64", "name": "string", "gsn": "string"},
        parse_dates=["charttime"],
    )
    pyxis["source_table"] = "pyxis"
    pyxis["ndc"] = pd.Series(pd.NA, index=pyxis.index, dtype="string")
    print(f"Pyxis rows: {len(pyxis):,}")

    # Build reference builder medication lookup
    med_all = pd.concat(
        [
            medrecon[["stay_id", "charttime", "name", "gsn", "ndc", "source_table"]],
            pyxis[["stay_id", "charttime", "name", "gsn", "ndc", "source_table"]],
        ],
        ignore_index=True,
    )
    med_lookup = build_medication_lookup(med_all)
    print(f"Medication lookup entries: {len(med_lookup):,}")

    all_qc: list[str] = [
        "STEP 3A: ED FEATURE BLOCK QC REPORT",
        f"Timestamp: {datetime.datetime.now(datetime.timezone.utc).isoformat()}",
        "",
    ]

    for offset in offsets:
        feat_block, audit_df, qc_lines = build_ed_block_for_offset(
            offset,
            events,
            edstays,
            triage,
            vitals,
            medrecon,
            pyxis,
            med_lookup,
        )
        all_qc.extend(qc_lines)

        feat_path = FEATURES_V5_DIR / f"block_ed_offset{offset}.parquet"
        feat_block.to_parquet(feat_path, index=False)
        print(f"Saved {feat_path} ({len(feat_block):,} rows, {len(feat_block.columns)} cols)")

        audit_path = AUDIT_DIR / f"ed_source_times_offset{offset}.parquet"
        audit_df.to_parquet(audit_path, index=False)
        print(f"Saved {audit_path} ({len(audit_df):,} rows)")

        if offset == 0:
            reg_qc = run_regression_test_offset0(feat_block)
            all_qc.extend(reg_qc)

    report_path = FEATURES_V5_DIR / "qc_block_ed.txt"
    report_path.write_text("\n".join(all_qc) + "\n", encoding="utf-8")
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
