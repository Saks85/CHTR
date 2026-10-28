#!/usr/bin/env python3
"""Validate Ext-PE timestamp expansion and compare it with all local ED stays."""

import argparse
import re
from pathlib import Path

import pandas as pd


CTPA_PATTERN = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}) (\d{1,2}):(\d{1,2})$")


def parse_ctpa(value: object) -> pd.Timestamp:
    match = CTPA_PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid Ext-PE timestamp: {value!r}")
    month, day, year, hour, minute = (int(part) for part in match.groups())
    full_year = 2200 + year if year <= 19 else 2100 + year
    return pd.Timestamp(year=full_year, month=month, day=day, hour=hour, minute=minute)


def parse_raw_year(value: object) -> int:
    match = CTPA_PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid Ext-PE timestamp: {value!r}")
    return int(match.group(3))


def count_text(value: int) -> str:
    return f"{int(value):,}"


def pct(numerator: int, denominator: int) -> str:
    return f"{100 * numerator / denominator:.2f}%" if denominator else "n/a"


def write_split_options(base_dir: Path, eligible: pd.DataFrame, all_overlap_subjects: int) -> None:
    official = eligible.drop_duplicates("note_id")
    official_subjects = official["subject_id"].nunique()
    option_2 = official.copy()
    subject_labels = official.groupby("subject_id", as_index=False)["pe_label"].max()
    subject_split = {}
    for label, group in subject_labels.groupby("pe_label"):
        subjects = sorted(group["subject_id"].unique())
        train_end = int(len(subjects) * 0.70)
        validate_end = train_end + int(len(subjects) * 0.15)
        subject_split.update({
            subject: ("train" if index < train_end else "validate" if index < validate_end else "test")
            for index, subject in enumerate(subjects)
        })
    option_2["new_split"] = option_2["subject_id"].map(subject_split)

    lines = [
        "MIMIC-CXR SPLIT STRATEGY OPTIONS",
        "=" * 80,
        "",
        "No strategy is selected automatically. Final selection and cxr_split assignment require user review.",
        "Counts below are based on the 3,099 eligible AP/PA <=24h CTPA events.",
        "The source candidate table and pe_cohort.csv were not modified.",
        "",
        "Reference population",
        f"  PE CTPA events: {count_text(19942)}",
        f"  Eligible AP/PA <=24h events: {count_text(len(official))}",
        f"  Eligible event subjects: {count_text(official_subjects)}",
        f"  All PE/CXR-overlapping subjects from prior validation: {count_text(all_overlap_subjects)}",
        "",
        "1. Keep official MIMIC-CXR split",
    ]
    official_counts = official.groupby("split").agg(events=("note_id", "nunique"), subjects=("subject_id", "nunique")).reindex(["train", "validate", "test"])
    for split, row in official_counts.iterrows():
        lines.append(f"  {split}: {count_text(row.events)} events, {count_text(row.subjects)} subjects")
    lines.extend([
        "  Interpretation: preserves official CXR comparability, but validate/test event counts are too small for dependable standalone AUROC/AUPRC comparisons.",
        "  Recommended inference: bootstrap confidence intervals and/or cross-validation within train; treat official validate/test as descriptive.",
        "",
        "2. New patient-level stratified split, approximately 70/15/15",
        "  Deterministic assignment: sorted subject_id within each PE-label stratum; no random seed used.",
    ])
    new_counts = option_2.groupby("new_split").agg(events=("note_id", "nunique"), subjects=("subject_id", "nunique")).reindex(["train", "validate", "test"])
    for split, row in new_counts.iterrows():
        lines.append(f"  {split}: {count_text(row.events)} events, {count_text(row.subjects)} subjects")
    lines.extend([
        "  Interpretation: preserves patient disjointness and creates usable evaluation partitions, but changes the official CXR partition and may complicate direct benchmark comparability.",
        "",
        "3. Hybrid",
        f"  Official CXR partition counts: train {count_text(official_counts.loc['train', 'events'])}, validate {count_text(official_counts.loc['validate', 'events'])}, test {count_text(official_counts.loc['test', 'events'])} events; subjects {count_text(official_counts.loc['train', 'subjects'])}/{count_text(official_counts.loc['validate', 'subjects'])}/{count_text(official_counts.loc['test', 'subjects'])}.",
        "  Primary analysis: repeated/nested patient-level cross-validation within the eligible cohort; retain official split for CXR-only/fusion comparability.",
        "  Interpretation: reports both benchmark-compatible and statistically more stable estimates, at the cost of a more complex analysis plan.",
        "",
        "Decision required",
        "  Choose 1, 2, or 3 before final selection. Do not assign cxr_split or create the final selection until that decision is made.",
    ])
    (base_dir / "cohort" / "split_strategy_options.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def validate(base_dir: Path) -> None:
    cohort_path = base_dir / "cohort" / "pe_cohort.csv"
    candidates_path = base_dir / "cohort" / "pe_cxr_candidates_24h_ap_pa.csv"
    ed_path = base_dir / "mimic-iv-ed-2.2" / "ed" / "edstays.csv.gz"
    patients_path = base_dir / "mimic-iv" / "hosp" / "patients.csv"

    cohort = pd.read_csv(cohort_path, dtype={"subject_id": "Int64", "hadm_id": "Int64", "ctpa_time": "string", "note_id": "string"})
    candidates = pd.read_csv(candidates_path, dtype={"subject_id": "Int64", "note_id": "string", "split": "string"})
    ed = pd.read_csv(ed_path, dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])

    cohort["ctpa_datetime"] = cohort["ctpa_time"].map(parse_ctpa)
    cohort["raw_year"] = cohort["ctpa_time"].map(parse_raw_year)
    ed = ed[ed["subject_id"].isin(cohort["subject_id"].dropna().unique())].copy()

    by_subject = cohort.merge(ed, on="subject_id", how="left", suffixes=("_pe", "_ed"))
    by_subject["in_ed_interval"] = by_subject["ctpa_datetime"].between(by_subject["intime"], by_subject["outtime"], inclusive="both")
    interval_matches = by_subject[by_subject["in_ed_interval"]].copy()
    events_with_interval_match = interval_matches["note_id"].nunique()
    multi_interval_events = (interval_matches.groupby("note_id")["stay_id"].nunique() > 1).sum()

    exact_hadm = by_subject[by_subject["hadm_id_pe"].notna() & by_subject["hadm_id_ed"].eq(by_subject["hadm_id_pe"])].copy()
    exact_hadm["in_ed_interval"] = exact_hadm["ctpa_datetime"].between(exact_hadm["intime"], exact_hadm["outtime"], inclusive="both")
    exact_hadm_matches = exact_hadm["note_id"].nunique()
    exact_hadm_interval = exact_hadm[exact_hadm["in_ed_interval"]]["note_id"].nunique()
    before_intime = exact_hadm[exact_hadm["ctpa_datetime"] < exact_hadm["intime"]]
    after_outtime = exact_hadm[exact_hadm["ctpa_datetime"] > exact_hadm["outtime"]]
    null_hadm_interval = interval_matches[interval_matches["hadm_id_pe"].isna()]["note_id"].nunique()

    mismatch_by_year = exact_hadm[~exact_hadm["in_ed_interval"]].groupby("raw_year")["note_id"].nunique().reindex(range(100), fill_value=0)
    year_counts = cohort["raw_year"].value_counts().sort_index().reindex(range(100), fill_value=0)
    patient_order = cohort.sort_values(["subject_id", "ctpa_datetime"]).groupby("subject_id")["ctpa_datetime"].apply(lambda values: values.is_monotonic_increasing)
    duplicated_timestamps = cohort.groupby(["subject_id", "ctpa_datetime"]).size()

    boundary_values = []
    for raw_year in [0, 1, 9, 10, 12, 18, 19, 20, 21, 98, 99]:
        mapped = 2200 + raw_year if raw_year <= 19 else 2100 + raw_year
        boundary_values.append(f"  YY={raw_year:02d} -> {mapped}")

    lines = [
        "MIMIC-IV-Ext-PE TIMESTAMP MAPPING VALIDATION",
        "=" * 80,
        "",
        "Mapping tested: YY 00-19 -> 2200-2219; YY 20-99 -> 2120-2199.",
        "This report uses all locally available MIMIC-IV-ED edstays.csv.gz rows for overlapping subjects.",
        "",
        "A. Inputs and coverage",
        f"  Ext-PE/PE cohort events: {count_text(len(cohort))}",
        f"  ED stay rows in source: {count_text(len(pd.read_csv(ed_path, usecols=['subject_id'])))}",
        f"  ED stays for PE-overlapping subjects: {count_text(len(ed))}",
        f"  PE events with any ED stay by subject: {count_text(cohort[cohort.subject_id.isin(ed.subject_id)].note_id.nunique())}",
        "",
        "B. ED interval cross-validation",
        f"  Events with subject + time interval match: {count_text(events_with_interval_match)} / {count_text(len(cohort))} ({pct(events_with_interval_match, len(cohort))})",
        f"  Exact subject + hadm_id matches: {count_text(exact_hadm_matches)} / {count_text(cohort.hadm_id.notna().sum())} non-null-hadm events",
        f"  Exact hadm_id matches also inside ED interval: {count_text(exact_hadm_interval)} / {count_text(exact_hadm_matches)} ({pct(exact_hadm_interval, exact_hadm_matches)})",
        f"  Null-hadm events inside an ED interval by subject: {count_text(null_hadm_interval)}",
        f"  Events with multiple matching ED intervals: {count_text(multi_interval_events)}",
        f"  Exact-hadm mismatches before intime: {count_text(before_intime['note_id'].nunique())}",
        f"  Exact-hadm mismatches after outtime: {count_text(after_outtime['note_id'].nunique())}",
        "  Interpretation: ED stay containment is a plausibility check, not an exact CTPA timestamp ground truth; hadm_id alone is not sufficient.",
        "",
        "C. Mismatch breakdown by raw two-digit year for exact-hadm matches",
        "  YY | cohort events | exact-hadm interval mismatches",
    ]
    lines.extend(f"  {year:02d} | {count_text(year_counts[year]):>13} | {count_text(mismatch_by_year[year]):>30}" for year in range(100))
    lines.extend([
        "",
        "D. Internal patient timeline checks",
        f"  Subjects with multiple Ext-PE timestamps: {count_text((cohort.groupby('subject_id').size() > 1).sum())}",
        f"  Subjects whose mapped timestamps are not monotonic after sorting: {count_text((~patient_order).sum())}",
        f"  Subject/timestamp duplicate groups (allowed, not a mapping failure): {count_text((duplicated_timestamps > 1).sum())}",
        "  Note: without unshifted source dates or anchor dates, a single fixed patient offset cannot be independently reconstructed; monotonicity is the available internal check.",
        "",
        "E. Boundary stress test",
        *boundary_values,
        f"  Observed YY=19 events: {count_text(year_counts[19])}",
        f"  Observed YY=20 events: {count_text(year_counts[20])}",
        f"  Observed YY=99 events: {count_text(year_counts[99])}",
        f"  Observed YY=00 events: {count_text(year_counts[0])}",
        "  Boundary ordering is intentional: YY=19 maps to 2219 and YY=20 maps to 2120, reflecting de-identification wraparound rather than chronological ordering across patients.",
        "",
        "F. Independent patients.csv cross-check",
        f"  Expected local path: {patients_path}",
        f"  File available: {'YES' if patients_path.is_file() else 'NO'}",
        "  anchor_year/anchor_year_group validation: NOT PERFORMED because patients.csv is not present in the workspace.",
        "",
        "G. Decision",
        "  Confidence is NOT high enough to proceed automatically: the requested independent patients.csv check is unavailable locally, and ED stays provide interval plausibility rather than definitive timestamp ground truth.",
        "  STOP before Step 1. Acquire patients.csv (and, if available, the previously used full ED validation inputs) and rerun this validation before final CXR selection.",
    ])
    (base_dir / "cohort" / "timestamp_mapping_validation.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    all_overlap_subjects = 7268
    write_split_options(base_dir, candidates, all_overlap_subjects)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    validate(args.base_dir)
    print("Wrote cohort/timestamp_mapping_validation.txt")
    print("Wrote cohort/split_strategy_options.txt")


if __name__ == "__main__":
    main()