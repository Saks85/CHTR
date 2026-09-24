#!/usr/bin/env python3
"""Validate Ext-PE two-digit years against all locally available ED stays."""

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


def format_count(value: int) -> str:
    return f"{int(value):,}"


def build_report(base_dir: Path) -> Path:
    source_path = base_dir / "mimic-iv-ext-pe-pulmonary-embolism-labels-for-ct-pulmonary-angiography-radiology-reports-1.0.0" / "MIMIC-IV-Ext-PE.csv"
    ed_path = base_dir / "mimic-iv-ed-2.2" / "ed" / "edstays.csv.gz"
    patients_paths = list(base_dir.rglob("patients.csv")) + list(base_dir.rglob("patients.csv.gz"))
    report_path = base_dir / "cohort" / "timestamp_mapping_validation.txt"

    pe = pd.read_csv(source_path, usecols=["note_id", "subject_id", "hadm_id", "charttime"], dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "charttime": "string"})
    pe["ctpa_time_normalized"] = pe["charttime"].map(parse_ctpa)
    pe["year_2digit"] = pe["charttime"].str.extract(CTPA_PATTERN)[2].astype("Int64")
    ed = pd.read_csv(ed_path, usecols=["subject_id", "hadm_id", "stay_id", "intime", "outtime"], dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64", "intime": "string", "outtime": "string"})
    ed["intime"] = pd.to_datetime(ed["intime"], errors="coerce")
    ed["outtime"] = pd.to_datetime(ed["outtime"], errors="coerce")

    exact = pe.merge(ed, on=["subject_id", "hadm_id"], how="left", indicator=True)
    exact["within_exact_hadm_interval"] = exact["ctpa_time_normalized"].between(exact["intime"], exact["outtime"], inclusive="both")
    exact_by_event = exact.groupby("note_id")["within_exact_hadm_interval"].any()
    exact_match_count = int(exact_by_event.sum())

    by_subject = pe.merge(ed, on="subject_id", how="left")
    by_subject["within_subject_interval"] = by_subject["ctpa_time_normalized"].between(by_subject["intime"], by_subject["outtime"], inclusive="both")
    interval_by_event = by_subject.groupby("note_id")["within_subject_interval"].any()
    interval_match_count = int(interval_by_event.sum())
    match_rows = by_subject[by_subject["within_subject_interval"]].copy()
    matches_per_event = match_rows.groupby("note_id")["stay_id"].nunique()

    year_summary = pe[["note_id", "year_2digit"]].drop_duplicates().set_index("note_id")
    year_summary["exact_hadm_match"] = exact_by_event
    year_summary["subject_interval_match"] = interval_by_event
    mismatch_by_year = year_summary.groupby("year_2digit").agg(events=("exact_hadm_match", "size"), exact_hadm_matches=("exact_hadm_match", "sum"), subject_interval_matches=("subject_interval_match", "sum"))
    mismatch_by_year["exact_hadm_mismatches"] = mismatch_by_year["events"] - mismatch_by_year["exact_hadm_matches"]
    mismatch_by_year["subject_interval_mismatches"] = mismatch_by_year["events"] - mismatch_by_year["subject_interval_matches"]

    event_years = pe.groupby("subject_id")["year_2digit"].agg(list)
    mapped_years = pe.assign(mapped_year=pe["ctpa_time_normalized"].dt.year).groupby("subject_id")["mapped_year"].agg(list)
    multi_year_subjects = event_years[event_years.map(len) > 1].index
    cross_century_subjects = mapped_years[mapped_years.map(lambda years: any(year < 2200 for year in years) and any(year >= 2200 for year in years))].index
    non_monotonic_subjects = []
    for subject_id in multi_year_subjects:
        dates = pe.loc[pe["subject_id"] == subject_id, "ctpa_time_normalized"].sort_values()
        if not dates.is_monotonic_increasing:
            non_monotonic_subjects.append(subject_id)

    boundary_rows = []
    for year in (0, 19, 20, 99):
        subset = year_summary[year_summary["year_2digit"] == year]
        boundary_rows.append((year, len(subset), int(subset["exact_hadm_match"].sum()), int(subset["subject_interval_match"].sum())))

    with report_path.open("w", encoding="utf-8") as output:
        output.write("MIMIC-IV-Ext-PE TWO-DIGIT-YEAR TIMESTAMP VALIDATION\n")
        output.write("=" * 80 + "\n\n")
        output.write("Mapping tested: YY 00-19 -> 2200-2219; YY 20-99 -> 2120-2199.\n")
        output.write("The validation uses every row in the locally available MIMIC-IV-ED edstays.csv.gz.\n\n")
        output.write("1. Input coverage\n")
        output.write(f"   Ext-PE events: {format_count(len(pe))}\n")
        output.write(f"   ED stay rows: {format_count(len(ed))}\n")
        output.write(f"   ED subjects: {format_count(ed['subject_id'].nunique())}\n")
        output.write(f"   Ext-PE subjects: {format_count(pe['subject_id'].nunique())}\n\n")
        output.write("2. Cross-validation results\n")
        output.write(f"   Exact (subject_id, hadm_id) events with CTPA inside ED interval: {format_count(exact_match_count)} / {format_count(len(pe))} ({exact_match_count / len(pe):.2%})\n")
        output.write(f"   Subject-linked events with CTPA inside any ED interval: {format_count(interval_match_count)} / {format_count(len(pe))} ({interval_match_count / len(pe):.2%})\n")
        output.write(f"   Exact admission-key events outside their ED interval: {format_count(len(pe) - exact_match_count)}\n")
        output.write(f"   Subject-linked events outside every ED interval: {format_count(len(pe) - interval_match_count)}\n")
        output.write(f"   Events with multiple matching ED intervals: {format_count(int((matches_per_event > 1).sum()))}\n\n")
        output.write("3. Mismatch breakdown by two-digit year\n")
        output.write("   YY | events | exact hadm matches | exact mismatches | subject-interval matches | subject mismatches\n")
        for year, row in mismatch_by_year.iterrows():
            output.write(f"   {int(year):02d} | {format_count(row.events)} | {format_count(row.exact_hadm_matches)} | {format_count(row.exact_hadm_mismatches)} | {format_count(row.subject_interval_matches)} | {format_count(row.subject_interval_mismatches)}\n")
        output.write("\n")
        output.write("4. Boundary stress test\n")
        for year, events, exact_matches, interval_matches in boundary_rows:
            output.write(f"   YY={year:02d}: {format_count(events)} events; exact hadm interval matches={format_count(exact_matches)}; subject interval matches={format_count(interval_matches)}\n")
        output.write("   Boundary interpretation is not independently identifiable from ED interval containment alone because ED stays span hours and hadm_id matching is not a CTPA timestamp ground truth.\n\n")
        output.write("5. Per-patient internal timeline consistency\n")
        output.write(f"   Subjects with multiple Ext-PE timestamps: {format_count(len(multi_year_subjects))}\n")
        output.write(f"   Subjects spanning both mapped centuries (2100s and 2200s): {format_count(len(cross_century_subjects))}\n")
        output.write(f"   Subjects with non-monotonic normalized event ordering: {format_count(len(non_monotonic_subjects))}\n")
        output.write("   Note: normalized timestamps preserve the ordering of rows once sorted by timestamp; a true per-patient offset cannot be inferred without an unshifted reference timestamp.\n\n")
        output.write("6. Independent patients.csv cross-check\n")
        if patients_paths:
            output.write(f"   Found: {patients_paths[0]} (requires a separate anchor-year analysis)\n")
        else:
            output.write("   NOT AVAILABLE: no patients.csv or patients.csv.gz exists under the project directory.\n")
            output.write("   Required fields anchor_year and anchor_year_group cannot be cross-checked locally.\n")
        output.write("\n7. Decision\n")
        output.write("   STOP before final CXR selection. Confidence is not high enough for the requested timestamp mapping because the independent patients.csv ground truth is unavailable locally and ED intervals do not resolve the 19/20 boundary uniquely.\n")
    return report_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    print(f"Wrote {build_report(args.base_dir)}")


if __name__ == "__main__":
    main()