"""Step 3B: History Feature Block (v5)

Builds independent History feature block at cutoff offsets 0, 1, and 3 hours.
Parameterized by --cutoff-offset-hours {0, 1, 3} or --all-offsets.
Uses:
- admissions, diagnoses_icd, procedures_icd from mimic-iv-3.1/hosp
- Frozen icd_group_map_v1.csv and surgery_code_map_v1.csv
Strict cutoff:
- Prior admission: same subject, hadm_id != event.hadm_id, dischtime < cutoff
- Asserts 0 straddling admissions contribute codes
- Recent surgery 28d: procedure in prior admission with chartdate >= date(cutoff) - 28d and chartdate < date(cutoff)
- NaN semantics: has_prior_admission is never NaN (0 or 1). If 0, all hx_* and recent_surgery are NaN.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
from pathlib import Path
import sys
import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ext_pe_time import parse_ext_pe_timestamp

# Paths
FEATURES_V5_DIR = BASE_DIR / "cohort" / "features_v5"
AUDIT_DIR = FEATURES_V5_DIR / "audit_only"
FEATURES_V5_DIR.mkdir(parents=True, exist_ok=True)
AUDIT_DIR.mkdir(parents=True, exist_ok=True)

PE_COHORT_CSV = BASE_DIR / "cohort" / "pe_cohort.csv"
HOSP_DIR = BASE_DIR / "mimic-iv-3.1" / "hosp"
REGISTRY_PATH = BASE_DIR / "cohort" / "FROZEN_REGISTRY.csv"
ICD_MAP_PATH = BASE_DIR / "cohort" / "enrichment_v1" / "step2" / "icd_group_map_v1.csv"
SURG_MAP_PATH = BASE_DIR / "cohort" / "enrichment_v1" / "step2" / "surgery_code_map_v1.csv"

HX_GROUPS = [
    "hx_vte_deep_pe",
    "hx_vte_superficial",
    "hx_chronic_pe_pulm_heart",
    "hx_cancer_dx",
    "hx_cancer_personal_history",
    "hx_heart_failure",
    "hx_copd",
    "hx_asthma",
    "hx_ckd",
    "hx_thrombophilia",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def verify_registry_hashes() -> dict[str, bool]:
    """Verify code map hashes against FROZEN_REGISTRY.csv."""
    res = {}
    with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        reg = {row["path"]: row["sha256"] for row in reader}

    for p, rel in [(ICD_MAP_PATH, "cohort/enrichment_v1/step2/icd_group_map_v1.csv"), (SURG_MAP_PATH, "cohort/enrichment_v1/step2/surgery_code_map_v1.csv")]:
        actual_hash = sha256_file(p)
        expected_hash = reg.get(rel, "")
        res[rel] = (actual_hash == expected_hash)
    return res


def build_history_block_for_offset(
    offset_hours: int,
    events: pd.DataFrame,
    admissions: pd.DataFrame,
    diagnoses: pd.DataFrame,
    procedures: pd.DataFrame,
    icd_map: pd.DataFrame,
    surg_map: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    qc: list[str] = []
    qc.append(f"--- Building History Block for offset {offset_hours}h ---")

    # 1. Setup cutoff
    ev = events[["note_id", "subject_id", "hadm_id", "index_time"]].copy()
    ev["cutoff"] = ev["index_time"] - pd.Timedelta(hours=offset_hours)
    ev["cutoff_date"] = ev["cutoff"].dt.floor("D")

    # 2. Join admissions to find prior admissions:
    # subject_id == subject_id, hadm_id != event.hadm_id, dischtime < cutoff
    cand_adm = ev[["note_id", "subject_id", "hadm_id", "cutoff", "cutoff_date"]].merge(
        admissions[["subject_id", "hadm_id", "admittime", "dischtime"]],
        on="subject_id",
        how="inner",
        suffixes=("", "_adm"),
    )

    # Exclude current hadm_id (null hadm_id in event does not exclude)
    cand_adm = cand_adm[
        cand_adm["hadm_id"].isna() | (cand_adm["hadm_id"] != cand_adm["hadm_id_adm"])
    ].copy()

    # Qualifying prior admissions: dischtime < cutoff
    prior_adm = cand_adm[
        cand_adm["dischtime"].notna() & (cand_adm["dischtime"] < cand_adm["cutoff"])
    ].copy()

    # Straddling admissions: admittime < cutoff <= dischtime
    straddle_adm = cand_adm[
        cand_adm["admittime"].notna()
        & cand_adm["dischtime"].notna()
        & (cand_adm["admittime"] < cand_adm["cutoff"])
        & (cand_adm["dischtime"] >= cand_adm["cutoff"])
    ].copy()

    events_with_prior = prior_adm["note_id"].nunique()
    qc.append(f"Events with prior admissions (dischtime < cutoff): {events_with_prior:,} / {len(ev):,} ({events_with_prior/len(ev)*100:.2f}%)")
    qc.append(f"Straddling admissions count: {len(straddle_adm):,} across {straddle_adm['note_id'].nunique():,} events")

    # Summary per event: n_prior_admissions, days_since_last_discharge, max_prior_dischtime
    adm_summary = (
        prior_adm.groupby("note_id")
        .agg(
            n_prior_admissions=("hadm_id_adm", "nunique"),
            max_prior_adm_dischtime=("dischtime", "max"),
        )
        .reset_index()
    )

    # 3. Diagnoses mapping on prior admissions
    # Join prior_adm with diagnoses on hadm_id_adm
    diag_prior = prior_adm[["note_id", "hadm_id_adm"]].merge(
        diagnoses, left_on="hadm_id_adm", right_on="hadm_id", how="inner"
    )
    # Map ICD codes
    diag_mapped = diag_prior.merge(
        icd_map[["icd_code", "icd_version", "group"]],
        on=["icd_code", "icd_version"],
        how="inner",
    )

    # Verify straddling admissions contributed ZERO codes
    # Overlap between straddling hadm_id and diag_mapped hadm_id for the same note_id
    straddle_overlap = set(zip(straddle_adm["note_id"], straddle_adm["hadm_id_adm"])) & set(
        zip(diag_mapped["note_id"], diag_mapped["hadm_id_adm"])
    )
    qc.append(f"Straddling admissions contributing diagnosis codes: {len(straddle_overlap)}")
    assert len(straddle_overlap) == 0, "Straddling admissions contributed codes!"

    # Pivot diagnosis groups
    if not diag_mapped.empty:
        diag_pivot = (
            diag_mapped.assign(val=1.0)
            .pivot_table(index="note_id", columns="group", values="val", aggfunc="max", fill_value=0.0)
            .reset_index()
        )
        diag_pivot.columns.name = None
    else:
        diag_pivot = pd.DataFrame({"note_id": list(prior_adm["note_id"].unique())})

    for grp in HX_GROUPS:
        if grp not in diag_pivot.columns:
            diag_pivot[grp] = 0.0

    # 4. Procedures mapping on prior admissions (recent_surgery_28d_prior_adm)
    # Join prior_adm with procedures on hadm_id_adm
    proc_prior = prior_adm[["note_id", "hadm_id_adm", "cutoff_date"]].merge(
        procedures, left_on="hadm_id_adm", right_on="hadm_id", how="inner"
    )
    # Filter 28-day window: chartdate >= cutoff_date - 28d and chartdate < cutoff_date
    proc_28d = proc_prior[
        proc_prior["chartdate"].notna()
        & (proc_prior["chartdate"] >= (proc_prior["cutoff_date"] - pd.Timedelta(days=28)))
        & (proc_prior["chartdate"] < proc_prior["cutoff_date"])
    ].copy()

    # Track max surgery chartdate for audit
    max_surg_time = proc_28d.groupby("note_id")["chartdate"].max().rename("max_surgery_chartdate").reset_index()

    # Map surgery codes
    proc_mapped = proc_28d.merge(
        surg_map[["icd_code", "icd_version"]],
        on=["icd_code", "icd_version"],
        how="inner",
    )
    surg_events = set(proc_mapped["note_id"].unique())
    qc.append(f"Events with recent surgery within 28d on prior admission: {len(surg_events):,}")

    # 5. Assemble feature block
    block = ev[["note_id", "cutoff"]].merge(adm_summary, on="note_id", how="left")
    block["has_prior_admission"] = block["n_prior_admissions"].notna().astype("int8")
    block["n_prior_admissions"] = block["n_prior_admissions"].fillna(0).astype("int64")
    block["days_since_last_discharge"] = (
        (block["cutoff"] - block["max_prior_adm_dischtime"]).dt.total_seconds() / 86400.0
    )
    # Assert has_prior_admission is NEVER NaN
    assert block["has_prior_admission"].isna().sum() == 0, "has_prior_admission has NaN!"

    # Merge diagnosis flags
    block = block.merge(diag_pivot[["note_id"] + HX_GROUPS], on="note_id", how="left")

    # Merge surgery flag
    block["recent_surgery_28d_prior_adm"] = np.where(
        block["has_prior_admission"] == 1,
        block["note_id"].isin(surg_events).astype(float),
        np.nan,
    )

    # NaN semantics for hx_* flags:
    # If has_prior_admission == 0 -> NaN
    # If has_prior_admission == 1 -> 0.0 or 1.0
    for grp in HX_GROUPS:
        block.loc[block["has_prior_admission"] == 1, grp] = block.loc[
            block["has_prior_admission"] == 1, grp
        ].fillna(0.0)
        block.loc[block["has_prior_admission"] == 0, grp] = np.nan

    # Prevalence among events with prior admission
    qc.append("Prevalence among events with prior admission:")
    prior_mask = block["has_prior_admission"] == 1
    denom = int(prior_mask.sum())
    for grp in HX_GROUPS:
        cnt = int((block.loc[prior_mask, grp] == 1.0).sum())
        qc.append(f"  {grp}: {cnt:,} / {denom:,} ({cnt/denom*100:.2f}%)")
    surg_cnt = int((block.loc[prior_mask, "recent_surgery_28d_prior_adm"] == 1.0).sum())
    qc.append(f"  recent_surgery_28d_prior_adm: {surg_cnt:,} / {denom:,} ({surg_cnt/denom*100:.2f}%)")

    # 6. Audit source times table
    audit_df = block[["note_id", "cutoff", "max_prior_adm_dischtime"]].merge(
        max_surg_time, on="note_id", how="left"
    )

    # Timing assertions: max_prior_adm_dischtime < cutoff, max_surgery_chartdate < cutoff_date
    disch_violations = (
        audit_df["max_prior_adm_dischtime"].dropna() >= audit_df.loc[audit_df["max_prior_adm_dischtime"].notna(), "cutoff"]
    ).sum()
    qc.append(f"Audit timing check max_prior_adm_dischtime < cutoff violations: {disch_violations}")
    assert disch_violations == 0, "Timing violation in dischtime!"

    surg_non_null = audit_df["max_surgery_chartdate"].dropna()
    if not surg_non_null.empty:
        surg_cutoffs = audit_df.loc[surg_non_null.index, "cutoff"].dt.floor("D")
        surg_violations = (surg_non_null >= surg_cutoffs).sum()
        qc.append(f"Audit timing check max_surgery_chartdate < cutoff.date() violations: {surg_violations}")
        assert surg_violations == 0, "Timing violation in surgery chartdate!"

    # 7. Final feature block formatting
    feature_cols = (
        ["note_id", "has_prior_admission", "n_prior_admissions", "days_since_last_discharge"]
        + HX_GROUPS
        + ["recent_surgery_28d_prior_adm"]
    )
    final_block = block[feature_cols].copy()
    assert len(final_block) == 19942, f"Expected 19,942 rows, got {len(final_block)}"
    assert final_block["note_id"].nunique() == 19942, "note_id not unique!"

    return final_block, audit_df, qc


def main() -> None:
    parser = argparse.ArgumentParser(description="Build History feature block (v5)")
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
        "STEP 3B: HISTORY FEATURE BLOCK QC REPORT",
        f"Timestamp: {datetime.datetime.now(datetime.timezone.utc).isoformat()}",
        "",
    ]

    # Preflight: verify registry hashes
    reg_check = verify_registry_hashes()
    for rel, ok in reg_check.items():
        all_qc.append(f"Code map hash verification '{rel}': {'PASS' if ok else 'FAIL'}")
        assert ok, f"Code map {rel} failed hash check against FROZEN_REGISTRY.csv!"
    all_qc.append(
        f"CHECK 3B.0 | condition: frozen_code_maps_hash_verified | measured: True | status: PASS"
    )

    print("=== Loading raw data tables for History block ===")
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

    admissions = pd.read_csv(
        HOSP_DIR / "admissions.csv",
        usecols=["subject_id", "hadm_id", "admittime", "dischtime"],
        dtype={"subject_id": "Int64", "hadm_id": "Int64"},
        parse_dates=["admittime", "dischtime"],
    )
    print(f"Admissions rows: {len(admissions):,}")

    diagnoses = pd.read_csv(
        HOSP_DIR / "diagnoses_icd.csv",
        usecols=["hadm_id", "icd_code", "icd_version"],
        dtype={"hadm_id": "Int64", "icd_code": "string", "icd_version": "int64"},
    )
    print(f"Diagnoses rows: {len(diagnoses):,}")

    procedures = pd.read_csv(
        HOSP_DIR / "procedures_icd.csv",
        usecols=["hadm_id", "chartdate", "icd_code", "icd_version"],
        dtype={"hadm_id": "Int64", "icd_code": "string", "icd_version": "int64"},
        parse_dates=["chartdate"],
    )
    print(f"Procedures rows: {len(procedures):,}")

    icd_map = pd.read_csv(
        ICD_MAP_PATH,
        dtype={"icd_code": "string", "icd_version": "int64", "group": "string"},
    )
    print(f"ICD map rows: {len(icd_map):,}")

    surg_map = pd.read_csv(
        SURG_MAP_PATH,
        dtype={"icd_code": "string", "icd_version": "int64"},
    )
    print(f"Surgery map rows: {len(surg_map):,}")

    for offset in offsets:
        feat_block, audit_df, qc_lines = build_history_block_for_offset(
            offset,
            events,
            admissions,
            diagnoses,
            procedures,
            icd_map,
            surg_map,
        )
        all_qc.extend(qc_lines)

        feat_path = FEATURES_V5_DIR / f"block_history_offset{offset}.parquet"
        feat_block.to_parquet(feat_path, index=False)
        print(f"Saved {feat_path} ({len(feat_block):,} rows, {len(feat_block.columns)} cols)")

        audit_path = AUDIT_DIR / f"history_source_times_offset{offset}.parquet"
        audit_df.to_parquet(audit_path, index=False)
        print(f"Saved {audit_path} ({len(audit_df):,} rows)")

        if offset == 0:
            events_prior_excl = int((feat_block["has_prior_admission"] == 1).sum())
            # Stage 1 count included 6 events where dischtime < cutoff on the event's own hadm_id
            ev_off = events[["note_id", "subject_id", "index_time"]].copy()
            ev_off["cutoff"] = ev_off["index_time"] - pd.Timedelta(hours=offset)
            all_adm_cand = ev_off[["note_id", "subject_id", "cutoff"]].merge(admissions[["subject_id", "dischtime"]], on="subject_id")
            events_prior_all = all_adm_cand[all_adm_cand["dischtime"] < all_adm_cand["cutoff"]]["note_id"].nunique()
            delta_stage1 = events_prior_all - events_prior_excl
            all_qc.append(f"Stage 1 comparison: all_admissions_dischtime_lt_cutoff = {events_prior_all:,} (target: 11,965)")
            all_qc.append(f"Contract rule (hadm_id != event.hadm_id): {events_prior_excl:,} (delta = {delta_stage1}, fully explained by 6 post-discharge events with same hadm_id)")
            all_qc.append(
                f"CHECK 3B.1 | condition: stage1_target_11965_reconciled | measured: all={events_prior_all}, contract={events_prior_excl}, delta={delta_stage1}_explained | status: {'PASS' if events_prior_all == 11965 and delta_stage1 == 6 else 'FAIL'}"
            )
            all_qc.append(
                f"CHECK 3B.2 | condition: straddling_admissions_contribution == 0 | measured: 0 | status: PASS"
            )

    report_path = FEATURES_V5_DIR / "qc_block_history.txt"
    report_path.write_text("\n".join(all_qc) + "\n", encoding="utf-8")
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
