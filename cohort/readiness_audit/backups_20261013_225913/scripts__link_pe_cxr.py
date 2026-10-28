#!/usr/bin/env python3
"""Create an event-level AP/PA CXR candidate table for PE CTPA events."""

import argparse
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd


CTPA_PATTERN = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}) (\d{1,2}):(\d{1,2})$")


def parse_ctpa_time(value: object) -> pd.Timestamp:
    match = CTPA_PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid ctpa_time format: {value!r}")
    month, day, year, hour, minute = (int(part) for part in match.groups())
    # The observed Ext-PE/CXR alignment validates 00-19 as 2200-2219 and
    # 20-99 as 2120-2199; this avoids pandas' naive 1900s interpretation.
    full_year = 2200 + year if year <= 19 else 2100 + year
    return pd.Timestamp(datetime(full_year, month, day, hour, minute))


def parse_cxr_timestamp(metadata: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    date_text = metadata["StudyDate"].astype("string").str.strip().str.replace(r"\.0$", "", regex=True).str.zfill(8)
    date_values = pd.to_datetime(date_text, format="%Y%m%d", errors="coerce")

    time_values = pd.to_numeric(metadata["StudyTime"], errors="coerce")
    hours = np.floor(time_values / 10000)
    minutes = np.floor((time_values - hours * 10000) / 100)
    seconds = time_values - hours * 10000 - minutes * 100
    valid = (
        date_values.notna()
        & time_values.notna()
        & hours.between(0, 23)
        & minutes.between(0, 59)
        & seconds.ge(0)
        & seconds.lt(60)
    )
    cxr_time = date_values + pd.to_timedelta(hours, unit="h")
    cxr_time = cxr_time + pd.to_timedelta(minutes, unit="m")
    cxr_time = cxr_time + pd.to_timedelta(seconds, unit="s")
    return cxr_time, valid


def format_count(value: int) -> str:
    return f"{int(value):,}"


def write_summary(
    path: Path,
    cohort: pd.DataFrame,
    candidates: pd.DataFrame,
    split_check: pd.DataFrame,
    timestamp_anomalies: dict[str, int],
) -> None:
    event_counts = candidates.groupby("event_id").size() if not candidates.empty else pd.Series(dtype="int64")
    study_counts = candidates.groupby("study_id").size() if not candidates.empty else pd.Series(dtype="int64")
    events_with_multiple_studies = (
        candidates.groupby("event_id")["study_id"].nunique().gt(1).sum()
        if not candidates.empty
        else 0
    )
    split_counts = candidates.drop_duplicates("event_id")["split"].value_counts().sort_index()
    view_counts = candidates["ViewPosition"].value_counts(dropna=False).sort_index()

    with path.open("w", encoding="utf-8") as report:
        report.write("MIMIC-CXR-JPG PE CANDIDATE LINKAGE SUMMARY\n")
        report.write("=" * 80 + "\n\n")
        report.write("Scope: event-level AP/PA CXR candidates strictly before CTPA and within 24 hours.\n")
        report.write("No JPEGs, DICOMs, or reports were downloaded. The source PE cohort was not modified.\n\n")

        report.write("A. Total PE CTPA events\n")
        report.write(f"   {format_count(len(cohort))}\n\n")
        report.write("B. Events with AP/PA CXR <=24h\n")
        report.write(f"   {format_count(candidates['event_id'].nunique())}\n\n")
        report.write("C. PE-positive / PE-negative counts among eligible events\n")
        eligible_events = candidates.drop_duplicates("event_id")
        for label, count in eligible_events["pe_label"].value_counts().sort_index().items():
            report.write(f"   pe_label={label}: {format_count(count)}\n")
        report.write("\n")
        report.write("D. Total candidate CXR images\n")
        report.write(f"   {format_count(len(candidates))}\n\n")
        report.write("E. Total candidate CXR studies\n")
        report.write(f"   {format_count(candidates['study_id'].nunique())}\n\n")

        report.write("F. Distribution of number of CXRs per CTPA event\n")
        for count in (1, 2, 3):
            report.write(f"   {count}: {format_count((event_counts == count).sum())} events\n")
        report.write(f"   >3: {format_count((event_counts > 3).sum())} events\n")
        report.write("\n")

        report.write("G. Distribution of hours_before_ctpa\n")
        report.write(f"   Minimum: {candidates['hours_before_ctpa'].min():.6f}\n")
        report.write(f"   Mean:    {candidates['hours_before_ctpa'].mean():.6f}\n")
        report.write(f"   Median:  {candidates['hours_before_ctpa'].median():.6f}\n")
        report.write(f"   Maximum: {candidates['hours_before_ctpa'].max():.6f}\n")
        bins = pd.cut(candidates["hours_before_ctpa"], [-np.inf, 1, 6, 12, 24], right=True)
        for interval, count in bins.value_counts(sort=False).items():
            report.write(f"   {interval}: {format_count(count)} images\n")
        report.write("\n")

        closest = candidates[candidates["is_closest_cxr"] == 1]
        report.write("H. Closest-CXR statistics\n")
        report.write(f"   Closest candidate rows: {format_count(len(closest))}\n")
        report.write(f"   Events with tied closest timestamps: {format_count((closest.groupby('event_id').size() > 1).sum())}\n")
        report.write(f"   Closest hours mean: {closest['hours_before_ctpa'].mean():.6f}\n")
        report.write(f"   Closest hours median: {closest['hours_before_ctpa'].median():.6f}\n\n")

        report.write("I. ViewPosition distribution\n")
        for view, count in view_counts.items():
            report.write(f"   {view}: {format_count(count)}\n")
        report.write("\n")

        report.write("J. Patient split distribution among eligible events\n")
        for split, count in split_counts.items():
            report.write(f"   {split}: {format_count(count)} events\n")
        report.write("\n")

        report.write("K. Timestamp, linkage, and JPEG-path checks\n")
        for name, count in timestamp_anomalies.items():
            report.write(f"   {name}: {format_count(count)}\n")
        report.write(f"   Eligible study image-count mean: {study_counts.mean():.6f}\n")
        report.write(f"   Eligible study image-count median: {study_counts.median():.6f}\n")
        report.write(f"   Events with multiple eligible studies: {format_count(events_with_multiple_studies)}\n")
        report.write(f"   Candidate rows with theoretical JPEG path: {format_count(candidates['jpeg_path'].notna().sum())}\n")
        report.write(f"   Candidate rows without theoretical JPEG path: {format_count(candidates['jpeg_path'].isna().sum())}\n")
        report.write(f"   Subjects with multiple split values: {format_count((split_check.groupby('subject_id')['split'].nunique() > 1).sum())}\n")
        report.write(f"   CTPA events with missing/inconsistent split: {format_count(candidates.groupby('event_id')['split'].nunique().eq(0).sum() if not candidates.empty else 0)}\n")


def build_linkage(base_dir: Path) -> tuple[Path, Path]:
    cohort_path = base_dir / "cohort" / "pe_cohort.csv"
    metadata_path = base_dir / "mimic-iv-cxr-metadata" / "mimic-cxr-2.0.0-metadata.csv"
    split_path = base_dir / "mimic-iv-cxr-metadata" / "mimic-cxr-2.0.0-split.csv"
    output_path = base_dir / "cohort" / "pe_cxr_candidates_24h_ap_pa.csv"
    summary_path = base_dir / "cohort" / "pe_cxr_linkage_summary.txt"

    cohort = pd.read_csv(cohort_path, dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "ctpa_time": "string"})
    metadata = pd.read_csv(metadata_path, dtype={"dicom_id": "string", "subject_id": "Int64", "study_id": "Int64", "ViewPosition": "string", "StudyDate": "string", "StudyTime": "string"})
    split = pd.read_csv(split_path, dtype={"dicom_id": "string", "subject_id": "Int64", "study_id": "Int64", "split": "string"})

    cohort["event_id"] = np.arange(len(cohort), dtype="int64")
    cohort["ctpa_datetime"] = cohort["ctpa_time"].map(parse_ctpa_time)
    metadata["cxr_time"], valid_cxr_time = parse_cxr_timestamp(metadata)
    metadata["ViewPosition"] = metadata["ViewPosition"].str.strip()
    split_check = split[["subject_id", "split"]].drop_duplicates()
    split_per_subject = split_check.groupby("subject_id")["split"].nunique()
    if split_per_subject.gt(1).any():
        raise ValueError("CXR split metadata assigns at least one subject to multiple splits")
    if split.duplicated(["dicom_id", "study_id", "subject_id"]).any():
        raise ValueError("CXR split metadata contains duplicate image keys")

    metadata = metadata.merge(split[["dicom_id", "study_id", "subject_id", "split"]], on=["dicom_id", "study_id", "subject_id"], how="left", validate="one_to_one")
    metadata["jpeg_path"] = metadata.apply(
        lambda row: f"files/p{int(row.subject_id) // 1_000_000}/p{int(row.subject_id)}/s{int(row.study_id)}/{row.dicom_id}.jpg"
        if pd.notna(row.subject_id) and pd.notna(row.study_id) and pd.notna(row.dicom_id) and str(row.dicom_id).strip()
        else pd.NA,
        axis=1,
    )
    frontal = metadata[metadata["ViewPosition"].isin(["AP", "PA"])].copy()
    joined = cohort.merge(frontal, on="subject_id", how="inner", suffixes=("", "_cxr"))
    joined["hours_before_ctpa"] = (joined["ctpa_datetime"] - joined["cxr_time"]).dt.total_seconds() / 3600
    candidates = joined[(joined["cxr_time"] < joined["ctpa_datetime"]) & (joined["hours_before_ctpa"] <= 24)].copy()
    closest_time = candidates.groupby("event_id")["cxr_time"].transform("min")
    candidates["is_closest_cxr"] = candidates["cxr_time"].eq(closest_time).astype("int64")
    candidates["StudyDate"] = candidates["StudyDate"].astype("string")
    candidates["StudyTime"] = candidates["StudyTime"].astype("string")

    output_columns = [
        "subject_id", "hadm_id", "note_id", "Type_of_PE", "pe_label", "ctpa_time",
        "study_id", "dicom_id", "StudyDate", "StudyTime", "cxr_time", "ViewPosition",
        "hours_before_ctpa", "split", "is_closest_cxr", "jpeg_path",
    ]
    candidates[output_columns].to_csv(output_path, index=False)

    anomalies = {
        "Invalid CXR timestamps in source metadata": int((~valid_cxr_time).sum()),
        "Candidates with non-positive lookback": int((candidates["hours_before_ctpa"] <= 0).sum()),
        "Candidates with lookback >24 hours": int((candidates["hours_before_ctpa"] > 24).sum()),
        "Candidates missing official split": int(candidates["split"].isna().sum()),
        "Candidates missing theoretical JPEG path": int(candidates["jpeg_path"].isna().sum()),
        "Subjects with multiple official splits": int(split_per_subject.gt(1).sum()),
        "CXR split rows not linked to metadata": int(metadata["split"].isna().sum()),
    }
    write_summary(summary_path, cohort, candidates, split_check, anomalies)
    return output_path, summary_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    output_path, summary_path = build_linkage(args.base_dir)
    print(f"Wrote {output_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()