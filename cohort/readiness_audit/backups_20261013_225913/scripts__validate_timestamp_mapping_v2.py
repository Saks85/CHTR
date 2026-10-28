#!/usr/bin/env python3
"""Validate the uniform 2100 + YY Ext-PE timestamp mapping without altering prior outputs."""

import re
from datetime import datetime
from pathlib import Path

import pandas as pd


PATTERN = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}) (\d{1,2}):(\d{1,2})$")
BUCKETS = [0, 6, 24, 72, 168, 720, float("inf")]
BUCKET_LABELS = ["0-6h", "6-24h", "24-72h", "72h-7d", "7d-30d", "30d+"]


def parse_ctpa(value: object) -> pd.Timestamp:
    match = PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid ctpa_time: {value!r}")
    month, day, year, hour, minute = (int(part) for part in match.groups())
    return pd.Timestamp(datetime(2100 + year, month, day, hour, minute))


def count(value: int) -> str:
    return f"{int(value):,}"


def percentage(numerator: int, denominator: int) -> str:
    return f"{100 * numerator / denominator:.2f}%" if denominator else "n/a"


def main() -> None:
    base = Path(__file__).resolve().parents[1]
    cohort = pd.read_csv(base / "cohort" / "pe_cohort.csv", dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "ctpa_time": "string"})
    patients = pd.read_csv(base / "mimic-iv-3.1" / "patients.csv.gz", dtype={"subject_id": "Int64", "anchor_year": "Int64", "anchor_year_group": "string"})
    ed = pd.read_csv(base / "mimic-iv-ed-2.2" / "ed" / "edstays.csv.gz", dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])

    cohort["mapped_ctpa_time"] = cohort["ctpa_time"].map(parse_ctpa)
    cohort["mapped_ctpa_year"] = cohort["mapped_ctpa_time"].dt.year
    matched = cohort.merge(patients, on="subject_id", how="inner", validate="many_to_one")
    shifted_min = int(patients["anchor_year"].min())
    shifted_max = int(patients["anchor_year"].max())
    matched["anchor_space_agreement"] = matched["mapped_ctpa_year"].between(shifted_min, shifted_max)
    mismatches = matched[~matched["anchor_space_agreement"]].copy()
    agreement = int(matched["anchor_space_agreement"].sum())
    agreement_rate = agreement / len(matched)

    overlap = cohort[cohort["hadm_id"].notna()].merge(ed, on=["subject_id", "hadm_id"], how="inner")
    overlap["inside"] = overlap["mapped_ctpa_time"].between(overlap["intime"], overlap["outtime"], inclusive="both")
    event_inside = overlap.groupby("note_id")["inside"].any()
    exact_events = overlap["note_id"].nunique()
    inside_events = int(event_inside.sum())
    outside = overlap[~overlap["note_id"].isin(event_inside[event_inside].index)].copy()
    outside["direction"] = outside.apply(lambda row: "after_outtime" if row["mapped_ctpa_time"] > row["outtime"] else "before_intime", axis=1)
    outside["hours_from_boundary"] = outside.apply(
        lambda row: (row["mapped_ctpa_time"] - row["outtime"]).total_seconds() / 3600
        if row["direction"] == "after_outtime"
        else (row["intime"] - row["mapped_ctpa_time"]).total_seconds() / 3600,
        axis=1,
    )
    # A hadm_id may have multiple ED stays. Assign each outside event to its nearest boundary.
    outside = outside.sort_values("hours_from_boundary").drop_duplicates("note_id")

    patient_order = cohort.sort_values(["subject_id", "mapped_ctpa_time"]).groupby("subject_id")["mapped_ctpa_time"].apply(lambda values: values.is_monotonic_increasing)

    report = [
        "MIMIC-IV-Ext-PE TIMESTAMP MAPPING VALIDATION V2",
        "=" * 80,
        "MAPPING FORMULA: mapped_year = 2100 + YY for every YY=00-99.",
        "This v2 report is separate from timestamp_mapping_validation.txt, which records the rejected split-century hypothesis.",
        "",
        "1. Independent anchor_year cross-check",
        f"  Patients rows: {count(len(patients))}",
        f"  PE events matched to patients.csv: {count(len(matched))} / {count(len(cohort))}",
        f"  PE subjects matched to patients.csv: {count(matched['subject_id'].nunique())} / {count(cohort['subject_id'].nunique())}",
        f"  Observed patients anchor_year shifted space: {shifted_min}-{shifted_max}",
        f"  Agreement: {count(agreement)} / {count(len(matched))} ({agreement_rate:.2%})",
        f"  Mismatches: {count(len(mismatches))}",
        "  Agreement rule: mapped CTPA year falls within the observed shifted anchor_year range; anchor_year_group is retained for manual inspection.",
        "",
        "  Mismatch summary by mapped year / anchor_year_group:",
        "    mapped_year | anchor_year_group | count",
    ]
    mismatch_summary = mismatches.groupby(["mapped_ctpa_year", "anchor_year_group"]).size().sort_index()
    report.extend(f"    {int(year)} | {group} | {count(n)}" for (year, group), n in mismatch_summary.items())
    report.extend([
        "",
        "  Full mismatch breakdown:",
        "    subject_id | mapped_year | anchor_year | anchor_year_group | ctpa_time",
    ])
    for row in mismatches.sort_values(["mapped_ctpa_year", "subject_id", "note_id"])[["subject_id", "mapped_ctpa_year", "anchor_year", "anchor_year_group", "ctpa_time"]].itertuples(index=False):
        report.append(f"    {row.subject_id} | {row.mapped_ctpa_year} | {row.anchor_year} | {row.anchor_year_group} | {row.ctpa_time}")

    report.extend([
        "",
        "2. ED interval cross-validation under uniform mapping",
        f"  Exact subject+hadm_id matched events: {count(exact_events)}",
        f"  Inside ED interval: {count(inside_events)} ({percentage(inside_events, exact_events)})",
        f"  Outside ED interval: {count(len(outside))} ({percentage(len(outside), exact_events)})",
        f"  Before intime: {count((outside['direction'] == 'before_intime').sum())}",
        f"  After outtime: {count((outside['direction'] == 'after_outtime').sum())}",
        "  Outside-event assignment uses the nearest matching ED-stay boundary when a hadm_id has multiple ED stay rows.",
        "",
        "  A) ctpa_time > outtime",
        "    Bucket | Count | Percent",
    ])
    for direction in ["after_outtime", "before_intime"]:
        subset = outside[outside["direction"] == direction]
        categories = pd.cut(subset["hours_from_boundary"], bins=BUCKETS, labels=BUCKET_LABELS, include_lowest=True)
        report.append(f"  {'A' if direction == 'after_outtime' else 'B'}) {'ctpa_time > outtime' if direction == 'after_outtime' else 'ctpa_time < intime'} (n={count(len(subset))})")
        report.append("    Bucket | Count | Percent")
        for label, value in categories.value_counts(sort=False).items():
            report.append(f"    {label} | {count(value)} | {percentage(value, len(subset))}")
        if direction == "after_outtime":
            report.append("")

    report.extend([
        "",
        "3. Internal patient-timeline monotonicity",
        f"  Subjects with multiple Ext-PE timestamps: {count((cohort.groupby('subject_id').size() > 1).sum())}",
        f"  Non-monotonic subjects under uniform mapping: {count((~patient_order).sum())}",
        "",
        "4. Conclusion",
    ])
    if agreement_rate > 0.99:
        report.append("MAPPING VALIDATED - proceed to Step 1")
    else:
        report.append("MAPPING STILL UNRESOLVED - do not proceed")
        report.append("  Residual mismatches remain outside the observed anchor_year shifted-year space; inspect the full mismatch breakdown above before any final CXR selection.")
    report.append("  Step 1 was intentionally not run in this pass, regardless of outcome.")

    output = base / "cohort" / "timestamp_mapping_validation_v2.txt"
    output.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Wrote {output}")
    print(f"Anchor agreement: {agreement}/{len(matched)} ({agreement_rate:.2%}); mismatches: {len(mismatches)}")
    print(f"ED exact matches: {exact_events}; inside: {inside_events}; outside: {len(outside)}")
    print(f"Non-monotonic subjects: {(~patient_order).sum()}")


if __name__ == "__main__":
    main()