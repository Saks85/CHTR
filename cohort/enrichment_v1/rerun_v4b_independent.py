#!/usr/bin/env python3
"""Independent seeded v4b ED re-derivation; does not import the v4b builder."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd


BASE = Path(__file__).resolve().parents[2]
ED = BASE / "mimic-iv-ed-2.2" / "ed"
OUT = BASE / "cohort" / "enrichment_v1" / "ehr_features_v4b.csv"
sys.path.insert(0, str(BASE / "scripts"))
from complaint_rules_v2 import is_sensitive
from ext_pe_time import parse_ext_pe_timestamp


def main() -> None:
    seed = 91357
    result = pd.read_csv(OUT, dtype={"note_id": "string", "subject_id": "Int64", "hadm_id": "Int64"})
    cohort = pd.read_csv(BASE / "cohort" / "pe_cohort.csv", dtype={"note_id": "string", "subject_id": "Int64", "hadm_id": "Int64", "ctpa_time": "string"})
    cohort["index_time"] = cohort["ctpa_time"].map(parse_ext_pe_timestamp)
    sample = cohort.sample(n=200, random_state=seed)
    ed = pd.read_csv(ED / "edstays.csv.gz", dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"}, parse_dates=["intime", "outtime"])
    triage = pd.read_csv(ED / "triage.csv.gz", dtype={"stay_id": "Int64", "chiefcomplaint": "string"})[["stay_id", "chiefcomplaint"]].drop_duplicates("stay_id")
    medrecon = pd.read_csv(ED / "medrecon.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    pyxis = pd.read_csv(ED / "pyxis.csv.gz", dtype={"stay_id": "Int64"}, parse_dates=["charttime"])
    mismatches = 0
    for row in sample.itertuples(index=False):
        stays = ed[(ed["subject_id"] == row.subject_id) & (ed["intime"] <= row.index_time)]
        selected = None
        for mask, link_type in (
            ((stays["intime"] <= row.index_time) & (row.index_time <= stays["outtime"]), "containing"),
            (stays["hadm_id"].eq(row.hadm_id) & (stays["outtime"] < row.index_time), "same_hadm_prior"),
            ((stays["outtime"] < row.index_time) & ((row.index_time - stays["outtime"]) <= pd.Timedelta(hours=24)), "same_subject_24h_24h"),
        ):
            candidates = stays[mask]
            if not candidates.empty:
                selected = candidates.sort_values(["intime", "outtime", "stay_id"], ascending=False).iloc[0]
                break
        actual = result[result["note_id"].eq(row.note_id)]
        if selected is None:
            mismatches += int(not actual.empty and actual.iloc[0]["ed_stay_present"] == 1)
            continue
        triage_row = triage[triage["stay_id"].eq(selected.stay_id)]
        med_rows = medrecon[(medrecon["stay_id"] == selected.stay_id) & (medrecon["charttime"] < row.index_time)]
        pyxis_rows = pyxis[(pyxis["stay_id"] == selected.stay_id) & (pyxis["charttime"] < row.index_time)]
        expected_sensitive = bool(not triage_row.empty and is_sensitive(triage_row.iloc[0]["chiefcomplaint"]))
        actual_row = actual.iloc[0]
        checks = [
            actual_row["ed_link_type"] == link_type,
            abs(float(actual_row["hours_since_ed_arrival"]) - (row.index_time - selected.intime).total_seconds() / 3600) < 1e-9,
            actual_row["race"] == selected["race"],
            actual_row["arrival_transport"] == selected["arrival_transport"],
            (pd.isna(actual_row["home_med_analgesic_opioid"]) == (len(med_rows) == 0)),
            (float(actual_row["ed_med_analgesic_opioid"]) == 0 if len(pyxis_rows) == 0 else True),
            (actual_row["chief_complaint_other"] == 1 if expected_sensitive else True),
            (float(actual_row["n_pyxis_pre_index"]) == len(pyxis_rows)),
        ]
        mismatches += int(actual.empty or not all(checks))
    print(f"seed={seed}; sample=200; mismatch_count={mismatches}")


if __name__ == "__main__":
    main()
