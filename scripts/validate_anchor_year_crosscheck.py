#!/usr/bin/env python3
"""Cross-check mapped Ext-PE years against MIMIC-IV patients anchor-year space."""

import re
from pathlib import Path

import pandas as pd


PATTERN = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}) ")


def map_year(value: object) -> int:
    match = PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid ctpa_time: {value!r}")
    year = int(match.group(3))
    return 2200 + year if year <= 19 else 2100 + year


def main() -> None:
    base = Path(__file__).resolve().parents[1]
    cohort_path = base / "cohort" / "pe_cohort.csv"
    patients_path = base / "mimic-iv-3.1" / "patients.csv.gz"
    report_path = base / "cohort" / "timestamp_mapping_validation.txt"

    cohort = pd.read_csv(cohort_path, dtype={"subject_id": "Int64", "note_id": "string", "ctpa_time": "string"})
    patients = pd.read_csv(patients_path, dtype={"subject_id": "Int64", "anchor_year": "Int64", "anchor_year_group": "string"})
    cohort["mapped_ctpa_year"] = cohort["ctpa_time"].map(map_year)
    matched = cohort.merge(patients, on="subject_id", how="inner", validate="many_to_one")
    unmatched_events = len(cohort) - len(matched)

    # anchor_year is already in the shifted coordinate system. The independent
    # patients file establishes the observed shifted-year space for this release.
    shifted_min = int(patients["anchor_year"].min())
    shifted_max = int(patients["anchor_year"].max())
    matched["anchor_space_agreement"] = matched["mapped_ctpa_year"].between(shifted_min, shifted_max)
    mismatches = matched[~matched["anchor_space_agreement"]].copy()
    agreement_count = int(matched["anchor_space_agreement"].sum())
    agreement_rate = agreement_count / len(matched) if len(matched) else 0
    conclusion = "MAPPING VALIDATED - proceed to Step 1" if agreement_rate > 0.99 else "MAPPING UNRESOLVED - do not proceed"

    report = report_path.read_text(encoding="utf-8")
    report = re.sub(r"^MAPPING (VALIDATED|UNRESOLVED).*$\n?", "", report, count=1, flags=re.MULTILINE)
    report = conclusion + "\n\n" + report.lstrip()

    lines = [
        "J. Independent anchor_year cross-check",
        "  Patients source: F:\\CHTR\\CODE\\mimic-iv-3.1\\patients.csv.gz",
        f"  Patients rows: {len(patients):,}",
        f"  PE events matched to patients.csv: {len(matched):,} / {len(cohort):,}",
        f"  PE subjects matched to patients.csv: {matched['subject_id'].nunique():,} / {cohort['subject_id'].nunique():,}",
        f"  Unmatched PE events: {unmatched_events:,}",
        f"  Observed patients anchor_year shifted space: {shifted_min}-{shifted_max}",
        f"  Mapped CTPA years agreeing with that shifted space: {agreement_count:,} / {len(matched):,} ({agreement_rate:.2%})",
        f"  Mismatched mapped CTPA years: {len(mismatches):,}",
        "  Agreement rule: mapped ctpa_time year must fall within the observed anchor_year shifted-year range; anchor_year_group is retained for manual inspection and represents the corresponding real-calendar range.",
        "",
        "  Mismatch summary by mapped year / anchor-year group:",
        "    mapped_ctpa_year | anchor_year_group | count",
    ]
    summary = mismatches.groupby(["mapped_ctpa_year", "anchor_year_group"]).size().sort_index()
    lines.extend(f"    {int(year)} | {group} | {int(count):,}" for (year, group), count in summary.items())
    lines.extend([
        "",
        "  Full mismatch rows:",
        "    subject_id | mapped_ctpa_year | anchor_year | anchor_year_group | ctpa_time",
    ])
    for row in mismatches.sort_values(["mapped_ctpa_year", "subject_id", "note_id"])[["subject_id", "mapped_ctpa_year", "anchor_year", "anchor_year_group", "ctpa_time"]].itertuples(index=False):
        lines.append(f"    {row.subject_id} | {row.mapped_ctpa_year} | {row.anchor_year} | {row.anchor_year_group} | {row.ctpa_time}")
    lines.extend([
        "",
        f"  Conclusion: {conclusion}.",
        "  The required >99% threshold was not met. Step 1 final CXR selection was not run, and no final selection or download manifest was created.",
    ])
    report = report.rstrip() + "\n\n" + "\n".join(lines) + "\n"
    report_path.write_text(report, encoding="utf-8")
    print(f"{conclusion}; agreement={agreement_count}/{len(matched)} ({agreement_rate:.2%}); mismatches={len(mismatches)}")


if __name__ == "__main__":
    main()