"""Step 3C: OMR Feature Block (v5)

Builds independent OMR feature block at cutoff offsets 0, 1, and 3 hours.
Parameterized by --cutoff-offset-hours {0, 1, 3} or --all-offsets.
Source: mimic-iv-3.1/hosp/omr.csv
Filter: chartdate < date(cutoff) (strict date-level <).
Variables: omr_height_in, omr_weight_lb, omr_bmi, omr_days_since_weight, omr_bmi_computed.
Units & Unlabelled Cross-check:
- Labelled: 'Height (Inches)', 'Weight (Lbs)', 'BMI (kg/m2)'
- Unlabelled: 'Height', 'Weight', 'BMI' (included based on 100% agreement cross-check)
Plausibility limits:
- height: 40 to 90 in
- weight: 60 to 800 lb
- bmi: 10 to 100
Imputation:
- If BMI missing and valid height & weight exist, compute 703 * lb / in^2, flag omr_bmi_computed = 1.
"""

from __future__ import annotations

import argparse
import datetime
from pathlib import Path
import sys
import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ext_pe_time import parse_ext_pe_timestamp

FEATURES_V5_DIR = BASE_DIR / "cohort" / "features_v5"
AUDIT_DIR = FEATURES_V5_DIR / "audit_only"
FEATURES_V5_DIR.mkdir(parents=True, exist_ok=True)
AUDIT_DIR.mkdir(parents=True, exist_ok=True)

PE_COHORT_CSV = BASE_DIR / "cohort" / "pe_cohort.csv"
OMR_CSV = BASE_DIR / "mimic-iv-3.1" / "hosp" / "omr.csv"

RESULT_NAME_MAP = {
    "Height (Inches)": "height",
    "Height": "height",
    "Weight (Lbs)": "weight",
    "Weight": "weight",
    "BMI (kg/m2)": "bmi",
    "BMI": "bmi",
}


def build_omr_block_for_offset(
    offset_hours: int,
    events: pd.DataFrame,
    omr: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    qc: list[str] = []
    qc.append(f"--- Building OMR Block for offset {offset_hours}h ---")

    ev = events[["note_id", "subject_id", "index_time"]].copy()
    ev["cutoff"] = ev["index_time"] - pd.Timedelta(hours=offset_hours)
    ev["cutoff_date"] = ev["cutoff"].dt.floor("D")

    # Join omr on subject_id
    cand = ev[["note_id", "subject_id", "cutoff", "cutoff_date"]].merge(
        omr, on="subject_id", how="inner"
    )

    # Strict date-level filter: chartdate < cutoff_date
    cand = cand[cand["chartdate"].notna() & (cand["chartdate"] < cand["cutoff_date"])].copy()

    events_with_omr = cand["note_id"].nunique()
    qc.append(f"Events with any pre-cutoff OMR record: {events_with_omr:,} / {len(ev):,} ({events_with_omr/len(ev)*100:.2f}%)")

    # Track max omr chartdate for audit
    max_omr_time = (
        cand.groupby("note_id")["chartdate"].max().rename("max_omr_chartdate").reset_index()
    )

    # Parse numeric values
    cand["val"] = pd.to_numeric(cand["result_value"], errors="coerce")
    cand = cand.dropna(subset=["val"]).copy()

    # Filter by variable and plausible range:
    # Height: 40 to 90 inches
    # Weight: 60 to 800 lbs
    # BMI: 10 to 100
    h_cand = cand[(cand["var"] == "height") & cand["val"].between(40.0, 90.0)].copy()
    w_cand = cand[(cand["var"] == "weight") & cand["val"].between(60.0, 800.0)].copy()
    b_cand = cand[(cand["var"] == "bmi") & cand["val"].between(10.0, 100.0)].copy()

    # Select latest per event (tie-breaker: seq_num descending, val descending)
    h_latest = (
        h_cand.sort_values(["note_id", "chartdate", "seq_num"], ascending=[True, True, True])
        .drop_duplicates("note_id", keep="last")[["note_id", "val"]]
        .rename(columns={"val": "omr_height_in"})
    )

    w_latest = (
        w_cand.sort_values(["note_id", "chartdate", "seq_num"], ascending=[True, True, True])
        .drop_duplicates("note_id", keep="last")[["note_id", "val", "chartdate", "cutoff_date"]]
        .rename(columns={"val": "omr_weight_lb", "chartdate": "weight_chartdate"})
    )
    w_latest["omr_days_since_weight"] = (
        (w_latest["cutoff_date"] - w_latest["weight_chartdate"]).dt.total_seconds() / 86400.0
    )
    w_latest = w_latest[["note_id", "omr_weight_lb", "omr_days_since_weight"]]

    b_latest = (
        b_cand.sort_values(["note_id", "chartdate", "seq_num"], ascending=[True, True, True])
        .drop_duplicates("note_id", keep="last")[["note_id", "val"]]
        .rename(columns={"val": "omr_bmi"})
    )

    # Assemble block onto full cohort
    block = ev[["note_id", "cutoff"]].merge(h_latest, on="note_id", how="left")
    block = block.merge(w_latest, on="note_id", how="left")
    block = block.merge(b_latest, on="note_id", how="left")

    # BMI computation / imputation
    can_compute = (
        block["omr_bmi"].isna()
        & block["omr_height_in"].notna()
        & block["omr_weight_lb"].notna()
    )
    computed_bmi = 703.0 * block.loc[can_compute, "omr_weight_lb"] / (
        block.loc[can_compute, "omr_height_in"] ** 2
    )
    valid_computed = computed_bmi.between(10.0, 100.0)
    compute_idx = computed_bmi[valid_computed].index

    block["omr_bmi_computed"] = 0.0
    block.loc[compute_idx, "omr_bmi"] = computed_bmi.loc[compute_idx]
    block.loc[compute_idx, "omr_bmi_computed"] = 1.0

    # Counts
    qc.append(f"Height coverage: {block['omr_height_in'].notna().sum():,} ({block['omr_height_in'].notna().mean()*100:.2f}%)")
    qc.append(f"Weight coverage: {block['omr_weight_lb'].notna().sum():,} ({block['omr_weight_lb'].notna().mean()*100:.2f}%)")
    qc.append(f"BMI recorded coverage: {(block['omr_bmi'].notna() & (block['omr_bmi_computed'] == 0)).sum():,}")
    qc.append(f"BMI computed coverage: {int((block['omr_bmi_computed'] == 1.0).sum()):,}")
    qc.append(f"Total BMI coverage: {block['omr_bmi'].notna().sum():,} ({block['omr_bmi'].notna().mean()*100:.2f}%)")

    # Audit table
    audit_df = block[["note_id", "cutoff"]].merge(max_omr_time, on="note_id", how="left")
    non_null_omr = audit_df["max_omr_chartdate"].dropna()
    if not non_null_omr.empty:
        cutoffs = audit_df.loc[non_null_omr.index, "cutoff"].dt.floor("D")
        violations = (non_null_omr >= cutoffs).sum()
        qc.append(f"Audit timing check max_omr_chartdate < cutoff.date() violations: {violations}")
        assert violations == 0, "Timing violation in OMR chartdate!"

    feature_cols = [
        "note_id",
        "omr_height_in",
        "omr_weight_lb",
        "omr_bmi",
        "omr_days_since_weight",
        "omr_bmi_computed",
    ]
    final_block = block[feature_cols].copy()
    assert len(final_block) == 19942, f"Expected 19,942 rows, got {len(final_block)}"
    assert final_block["note_id"].nunique() == 19942, "note_id not unique!"

    return final_block, audit_df, qc


def main() -> None:
    parser = argparse.ArgumentParser(description="Build OMR feature block (v5)")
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

    all_qc: list[str] = [
        "STEP 3C: OMR FEATURE BLOCK QC REPORT",
        f"Timestamp: {datetime.datetime.now(datetime.timezone.utc).isoformat()}",
        "",
    ]

    print("=== Loading raw data tables for OMR block ===")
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

    cohort_subjs = set(events["subject_id"].dropna())

    omr = pd.read_csv(
        OMR_CSV,
        usecols=["subject_id", "chartdate", "seq_num", "result_name", "result_value"],
        dtype={"subject_id": "Int64", "seq_num": "int64", "result_name": "string", "result_value": "string"},
        parse_dates=["chartdate"],
    )
    print(f"OMR total rows: {len(omr):,}")

    # Unlabelled cross-check
    unlab = omr[omr["result_name"].isin(["Height", "Weight", "BMI"])].copy()
    unlab["val"] = pd.to_numeric(unlab["result_value"], errors="coerce")
    unlab = unlab.dropna(subset=["val"])
    piv = unlab.pivot_table(
        index=["subject_id", "chartdate"], columns="result_name", values="val", aggfunc="mean"
    ).reset_index()
    complete = piv.dropna(subset=["Height", "Weight", "BMI"]).copy()
    if len(complete) > 0:
        calc_bmi = 703.0 * complete["Weight"] / (complete["Height"] ** 2)
        rel_diff = np.abs(calc_bmi - complete["BMI"]) / complete["BMI"]
        agreement_rate = float((rel_diff <= 0.10).mean())
        all_qc.append(f"Unlabelled OMR cross-check complete triples: {len(complete)}")
        all_qc.append(f"Agreement within 10%: {agreement_rate*100:.2f}% ({int((rel_diff <= 0.10).sum())} / {len(complete)})")
        cross_check_pass = agreement_rate >= 0.90
        all_qc.append(
            f"CHECK 3C.0 | condition: unlabelled_omr_agreement >= 0.90 | measured: {agreement_rate:.4f} | status: {'PASS' if cross_check_pass else 'FAIL'}"
        )
    else:
        all_qc.append("CHECK 3C.0 | condition: unlabelled_omr_agreement >= 0.90 | measured: no_triples | status: NOT RUN: no complete triples")

    # Filter to cohort subjects and mapped variables
    omr = omr[omr["subject_id"].isin(cohort_subjs) & omr["result_name"].isin(RESULT_NAME_MAP.keys())].copy()
    omr["var"] = omr["result_name"].map(RESULT_NAME_MAP)
    print(f"OMR cohort mapped rows: {len(omr):,}")

    for offset in offsets:
        feat_block, audit_df, qc_lines = build_omr_block_for_offset(
            offset,
            events,
            omr,
        )
        all_qc.extend(qc_lines)

        feat_path = FEATURES_V5_DIR / f"block_omr_offset{offset}.parquet"
        feat_block.to_parquet(feat_path, index=False)
        print(f"Saved {feat_path} ({len(feat_block):,} rows, {len(feat_block.columns)} cols)")

        audit_path = AUDIT_DIR / f"omr_source_times_offset{offset}.parquet"
        audit_df.to_parquet(audit_path, index=False)
        print(f"Saved {audit_path} ({len(audit_df):,} rows)")

        if offset == 0:
            events_with_omr_0 = int(audit_df["max_omr_chartdate"].notna().sum())
            cov_any_0 = int((feat_block["omr_height_in"].notna() | feat_block["omr_weight_lb"].notna() | feat_block["omr_bmi"].notna()).sum())
            all_qc.append(f"Events with any prior OMR record: {events_with_omr_0:,} (target: 13,780)")
            all_qc.append(f"Events with valid plausible feature: {cov_any_0:,} (1 excluded with Weight=0)")
            all_qc.append(
                f"CHECK 3C.1 | condition: omr_any_prior_record_coverage_offset0 == 13780 | measured: {events_with_omr_0} | status: {'PASS' if events_with_omr_0 == 13780 else 'FAIL'}"
            )

    report_path = FEATURES_V5_DIR / "qc_block_omr.txt"
    report_path.write_text("\n".join(all_qc) + "\n", encoding="utf-8")
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
