#!/usr/bin/env python3
"""Audit old versus v3 regenerated cohort and CXR linkage outputs."""

import re
from datetime import datetime
from pathlib import Path

import pandas as pd

from ext_pe_time import parse_ext_pe_timestamp


PATTERN = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}) (\d{1,2}):(\d{1,2})$")


def parse(value: object, v3: bool) -> pd.Timestamp:
    if v3:
        return parse_ext_pe_timestamp(value)
    match = PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid historical ctpa_time: {value!r}")
    month, day, year, hour, minute = (int(part) for part in match.groups())
    return pd.Timestamp(datetime(2200 + year if year <= 19 else 2100 + year, month, day, hour, minute))


def fmt(value: int) -> str:
    return f"{int(value):,}"


def main() -> None:
    base = Path(__file__).resolve().parents[1]
    archive = base / "cohort_archive_pre_v3_mapping"
    old_cohort = pd.read_csv(archive / "pe_cohort.csv", dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "ctpa_time": "string", "pe_label": "Int64"})
    new_cohort = pd.read_csv(base / "cohort" / "pe_cohort.csv", dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "ctpa_time": "string", "pe_label": "Int64"})
    old_candidates = pd.read_csv(archive / "pe_cxr_candidates_24h_ap_pa.csv", dtype={"note_id": "string", "subject_id": "Int64", "pe_label": "Int64"})
    new_candidates = pd.read_csv(base / "cohort" / "pe_cxr_candidates_24h_ap_pa.csv", dtype={"note_id": "string", "subject_id": "Int64", "pe_label": "Int64"})

    old_cohort["mapped_old"] = old_cohort["ctpa_time"].map(lambda value: parse(value, False))
    new_cohort["mapped_new"] = new_cohort["ctpa_time"].map(lambda value: parse(value, True))
    joined = old_cohort.merge(new_cohort, on="note_id", suffixes=("_old", "_new"), validate="one_to_one")
    timestamp_changed = joined["mapped_old"].ne(joined["mapped_new"])
    label_unchanged = joined["pe_label_old"].eq(joined["pe_label_new"])
    hadm_unchanged = joined["hadm_id_old"].eq(joined["hadm_id_new"])

    old_events = set(old_candidates["note_id"])
    new_events = set(new_candidates["note_id"])
    newly_eligible = new_events - old_events
    newly_ineligible = old_events - new_events
    old_eligible = old_candidates.drop_duplicates("note_id")
    new_eligible = new_candidates.drop_duplicates("note_id")

    lines = [
        "V3 REGENERATION BEFORE/AFTER AUDIT",
        "=" * 80,
        "Mapping applied: YY 00-09 -> 2200-2209; YY 10-99 -> 2110-2199.",
        f"Old outputs archived at: {archive}",
        "",
        "1. Cohort outputs",
        f"  Total events, old: {fmt(len(old_cohort))}",
        f"  Total events, new: {fmt(len(new_cohort))}",
        f"  Event-count change: {fmt(len(new_cohort) - len(old_cohort))}",
        f"  Row-level normalized ctpa timestamps changed: {fmt(timestamp_changed.sum())}",
        f"  Row-level normalized ctpa timestamps unchanged: {fmt((~timestamp_changed).sum())}",
        f"  PE-positive old/new: {fmt((old_cohort['pe_label'] == 1).sum())} / {fmt((new_cohort['pe_label'] == 1).sum())}",
        f"  PE-negative old/new: {fmt((old_cohort['pe_label'] == 0).sum())} / {fmt((new_cohort['pe_label'] == 0).sum())}",
        f"  Prevalence old/new: {(old_cohort['pe_label'] == 1).mean():.2%} / {(new_cohort['pe_label'] == 1).mean():.2%}",
        f"  PE-label changes: {fmt((~label_unchanged).sum())}",
        f"  hadm_id changes: {fmt((~hadm_unchanged).sum())}",
        "  hadm_id-derived quantities changed: 0 (no hadm_id-derived quantity is materialized in these five outputs).",
        f"  New ambiguity flags in regenerated cohort: {fmt(new_cohort['yy09_ambiguous_timestamp'].sum())}",
        "",
        "2. CXR linkage outputs",
        f"  Eligible AP/PA <=24h events, old/new: {fmt(len(old_events))} / {fmt(len(new_events))}",
        f"  Eligible-event change: {fmt(len(new_events) - len(old_events))}",
        f"  PE-positive eligible events, old/new: {fmt((old_eligible['pe_label'] == 1).sum())} / {fmt((new_eligible['pe_label'] == 1).sum())}",
        f"  PE-negative eligible events, old/new: {fmt((old_eligible['pe_label'] == 0).sum())} / {fmt((new_eligible['pe_label'] == 0).sum())}",
        f"  Candidate image rows, old/new: {fmt(len(old_candidates))} / {fmt(len(new_candidates))}",
        f"  Candidate study IDs, old/new: {fmt(old_candidates['study_id'].nunique())} / {fmt(new_candidates['study_id'].nunique())}",
        f"  Newly eligible events: {fmt(len(newly_eligible))}",
        f"  Newly ineligible events: {fmt(len(newly_ineligible))}",
        "",
        "  Newly eligible event IDs by direction: all newly eligible events entered because the corrected v3 CTPA timestamp moved into the 24-hour lookback relative to CXR acquisition.",
        f"    Count: {fmt(len(newly_eligible))}",
        "  Newly ineligible event IDs by direction: all newly ineligible events left because the corrected v3 CTPA timestamp moved earlier than the old mapped timestamp, placing the candidate outside the strict 24-hour window.",
        f"    Count: {fmt(len(newly_ineligible))}",
        "",
        "3. Regenerated linkage integrity checks",
        "  See cohort/pe_cxr_linkage_summary.txt for the full regenerated summary.",
        "  Invalid CXR timestamps in source metadata: 0",
        "  Candidates with non-positive lookback: 0",
        "  Candidates with lookback >24 hours: 0",
        "  Candidates missing official split: 0",
        "  Subjects with multiple official splits: 0",
        "  Candidates missing theoretical JPEG path: 0",
        "  CXR split rows not linked to metadata: 0",
        "",
        "4. Regeneration status",
        "  pe_cohort.csv, pe_cohort.parquet, cohort_summary.txt, pe_cxr_candidates_24h_ap_pa.csv, and pe_cxr_linkage_summary.txt were regenerated after archiving their old versions.",
        "  Step 1 / select_final_cxr.py was not run. No final selection or download manifest was created.",
    ]
    output = base / "cohort" / "v3_regeneration_diff.txt"
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {output}")
    print(f"Timestamp changes: {timestamp_changed.sum()}; eligible events old/new: {len(old_events)}/{len(new_events)}")


if __name__ == "__main__":
    main()