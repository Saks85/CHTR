#!/usr/bin/env python3
"""Validate the v3 de-identified Ext-PE year mapping without prior-output changes."""

import re
from datetime import datetime
from pathlib import Path

import pandas as pd


PATTERN = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}) (\d{1,2}):(\d{1,2})$")
BUCKETS = [0, 6, 24, 72, 168, 720, float("inf")]
LABELS = ["0-6h", "6-24h", "24-72h", "72h-7d", "7d-30d", "30d+"]


def parse_ctpa(value: object) -> pd.Timestamp:
    match = PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid ctpa_time: {value!r}")
    month, day, year, hour, minute = (int(part) for part in match.groups())
    mapped_year = 2200 + year if year <= 9 else 2100 + year
    return pd.Timestamp(datetime(mapped_year, month, day, hour, minute))


def n(value: int) -> str:
    return f"{int(value):,}"


def pct(value: int, total: int) -> str:
    return f"{100 * value / total:.2f}%" if total else "n/a"


def main() -> None:
    base = Path(__file__).resolve().parents[1]
    cohort = pd.read_csv(base / "cohort" / "pe_cohort.csv", dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "ctpa_time": "string"})
    patients = pd.read_csv(base / "mimic-iv-3.1" / "patients.csv.gz", dtype={"subject_id": "Int64", "anchor_year": "Int64", "anchor_year_group": "string"})
    ed = pd.read_csv(base / "mimic-iv-ed-2.2" / "ed" / "edstays.csv.gz", dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])

    cohort["mapped_ctpa_time"] = cohort["ctpa_time"].map(parse_ctpa)
    cohort["mapped_year"] = cohort["mapped_ctpa_time"].dt.year
    cohort["raw_yy"] = cohort["ctpa_time"].str.extract(PATTERN)[2].astype(int)

    matched = cohort.merge(patients, on="subject_id", how="inner", validate="many_to_one")
    shifted_min = int(patients["anchor_year"].min())
    shifted_max = int(patients["anchor_year"].max())
    matched["agreement"] = matched["mapped_year"].between(shifted_min, shifted_max)
    mismatches = matched[~matched["agreement"]].copy()
    agreement_count = int(matched["agreement"].sum())
    agreement_rate = agreement_count / len(matched)

    exact = cohort[cohort["hadm_id"].notna()].merge(ed, on=["subject_id", "hadm_id"], how="inner")
    exact["inside"] = exact["mapped_ctpa_time"].between(exact["intime"], exact["outtime"], inclusive="both")
    event_inside = exact.groupby("note_id")["inside"].any()
    exact_event_count = exact["note_id"].nunique()
    inside_count = int(event_inside.sum())
    outside = exact[~exact["note_id"].isin(event_inside[event_inside].index)].copy()
    outside["direction"] = outside.apply(lambda row: "after_outtime" if row["mapped_ctpa_time"] > row["outtime"] else "before_intime", axis=1)
    outside["hours_from_boundary"] = outside.apply(
        lambda row: (row["mapped_ctpa_time"] - row["outtime"]).total_seconds() / 3600
        if row["direction"] == "after_outtime"
        else (row["intime"] - row["mapped_ctpa_time"]).total_seconds() / 3600,
        axis=1,
    )
    outside = outside.sort_values("hours_from_boundary").drop_duplicates("note_id")

    order_check = cohort.sort_values(["subject_id", "mapped_ctpa_time"]).groupby("subject_id")["mapped_ctpa_time"].apply(lambda values: values.is_monotonic_increasing)

    report = [
        "MIMIC-IV-Ext-PE TIMESTAMP MAPPING VALIDATION V3",
        "=" * 80,
        "MAPPING FORMULA: YY 00-09 -> 2200-2209; YY 10-99 -> 2110-2199 (mapped_year = 2200 + YY for YY <= 09, otherwise 2100 + YY).",
        "This v3 report is isolated from the v1 and v2 audit reports and does not modify prior outputs.",
        "",
        "1. Independent anchor_year cross-check",
        f"  Patients rows: {n(len(patients))}",
        f"  PE events matched to patients.csv: {n(len(matched))} / {n(len(cohort))}",
        f"  PE subjects matched to patients.csv: {n(matched['subject_id'].nunique())} / {n(cohort['subject_id'].nunique())}",
        f"  Observed anchor_year shifted space: {shifted_min}-{shifted_max}",
        f"  Agreement: {n(agreement_count)} / {n(len(matched))} ({agreement_rate:.2%})",
        f"  Mismatches: {n(len(mismatches))}",
        "  Agreement rule: mapped CTPA year falls within the observed shifted anchor_year range.",
        "",
        "  Boundary-specific counts:",
    ]
    for raw_yy in [9, 10]:
        subset = matched[matched["raw_yy"] == raw_yy]
        report.append(f"    YY={raw_yy:02d}: {n(len(subset))} matched events; agreement {n(subset['agreement'].sum())}; mismatches {n((~subset['agreement']).sum())}")
    report.extend([
        "",
        "  Mismatch summary by raw YY / mapped year / anchor_year_group:",
        "    raw_yy | mapped_year | anchor_year_group | count",
    ])
    summary = mismatches.groupby(["raw_yy", "mapped_year", "anchor_year_group"]).size().sort_index()
    report.extend(f"    {int(raw_yy):02d} | {int(year)} | {group} | {n(value)}" for (raw_yy, year, group), value in summary.items())
    report.extend([
        "",
        "  Full mismatch breakdown:",
        "    subject_id | mapped_year | anchor_year | anchor_year_group | ctpa_time",
    ])
    for row in mismatches.sort_values(["raw_yy", "subject_id", "note_id"])[["subject_id", "mapped_year", "anchor_year", "anchor_year_group", "ctpa_time"]].itertuples(index=False):
        report.append(f"    {row.subject_id} | {row.mapped_year} | {row.anchor_year} | {row.anchor_year_group} | {row.ctpa_time}")

    report.extend([
        "",
        "2. ED interval cross-validation under v3",
        f"  Exact subject+hadm_id matched events: {n(exact_event_count)}",
        f"  Inside ED interval: {n(inside_count)} ({pct(inside_count, exact_event_count)})",
        f"  Outside ED interval: {n(len(outside))} ({pct(len(outside), exact_event_count)})",
        f"  Before intime: {n((outside['direction'] == 'before_intime').sum())}",
        f"  After outtime: {n((outside['direction'] == 'after_outtime').sum())}",
        "  Outside events are deduplicated by note_id; for multiple matching ED stays, the nearest boundary is used.",
        "",
    ])
    for direction, title in [("after_outtime", "A) ctpa_time > outtime"), ("before_intime", "B) ctpa_time < intime")]:
        subset = outside[outside["direction"] == direction]
        categories = pd.cut(subset["hours_from_boundary"], bins=BUCKETS, labels=LABELS, include_lowest=True)
        report.extend([title + f" (n={n(len(subset))})", "  Bucket | Count | Percent"])
        for label, value in categories.value_counts(sort=False).items():
            report.append(f"  {label} | {n(value)} | {pct(value, len(subset))}")
        report.append("")

    report.extend([
        "3. Internal patient-timeline monotonicity",
        f"  Subjects with multiple Ext-PE timestamps: {n((cohort.groupby('subject_id').size() > 1).sum())}",
        f"  Non-monotonic subjects under v3: {n((~order_check).sum())}",
        "",
        "4. Conclusion",
    ])
    if agreement_rate > 0.99:
        report.append("MAPPING VALIDATED - proceed to Step 1")
    else:
        report.append("MAPPING STILL UNRESOLVED - do not proceed")
        report.append("  Residual mismatches remain; inspect the boundary-specific counts and full mismatch breakdown above.")
    report.append("  Step 1 was intentionally not run in this pass, regardless of outcome.")

    output = base / "cohort" / "timestamp_mapping_validation_v3.txt"
    output.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Wrote {output}")
    print(f"Anchor agreement: {agreement_count}/{len(matched)} ({agreement_rate:.2%}); mismatches: {len(mismatches)}")
    print(f"ED exact matches: {exact_event_count}; inside: {inside_count}; outside: {len(outside)}")
    print(f"Non-monotonic subjects: {(~order_check).sum()}")


if __name__ == "__main__":
    main()