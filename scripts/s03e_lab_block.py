"""Step 3E: Lab Feature Block (v5)

Builds independent Lab feature block at cutoff offsets 0, 1, and 3 hours.
Parameterized by --cutoff-offset-hours {0, 1, 3} or --all-offsets.
Source: cohort/enrichment_v1/labs_cohort_filtered.parquet
Rules: cohort/enrichment_v1/step2/lab_cleaning_rules_v1.json
Join: subject_id and time (strict charttime < cutoff and storetime < cutoff; missing storetime excluded).
13 Analytes:
- 24h: d_dimer, troponin_t, nt_probnp (50963), lactate, ph, pco2, base_excess
- 72h: creatinine, hemoglobin, hematocrit, platelets, wbc, bicarbonate
Features per analyte <a>:
- lab_<a>_ordered: 1 if qualifying result in window before plausibility, else 0 (never NaN)
- lab_<a>_value: latest valid value after cleaning/plausibility (tie-break: charttime, storetime, itemid)
- lab_<a>_hours_since: cutoff - charttime of value used (NaN if value is NaN)
Reconciles regression targets against manual table at 0h, 1h, 3h (D3.E).
"""

from __future__ import annotations

import argparse
import datetime
import json
from pathlib import Path
import re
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
LABS_PARQUET = BASE_DIR / "cohort" / "enrichment_v1" / "labs_cohort_filtered.parquet"
LAB_RULES_JSON = BASE_DIR / "cohort" / "enrichment_v1" / "step2" / "lab_cleaning_rules_v1.json"

CENSOR_RE = re.compile(r"^\s*([<>]=?)\s*([0-9]*\.?[0-9]+)\s*$")

REGRESSION_TARGETS = {
    0: {
        "d_dimer": 4146,
        "troponin_t": 7852,
        "nt_probnp": 2539,
        "lactate": 5799,
        "ph": 2952,
        "pco2": 2865,
        "base_excess": 2865,
        "creatinine": 16762,
        "hemoglobin": 17062,
        "hematocrit": 17085,
        "platelets": 17019,
        "wbc": 17042,
        "bicarbonate": 16459,
    },
    1: {
        "d_dimer": 2788,
        "troponin_t": 5565,
        "nt_probnp": 1801,
        "lactate": 5078,
        "ph": 2581,
        "pco2": 2506,
        "base_excess": 2506,
        "creatinine": 13515,
        "hemoglobin": 15136,
        "hematocrit": 15164,
        "platelets": 15095,
        "wbc": 15116,
        "bicarbonate": 13261,
    },
    3: {
        "d_dimer": 1043,
        "troponin_t": 2805,
        "nt_probnp": 914,
        "lactate": 3018,
        "ph": 1870,
        "pco2": 1804,
        "base_excess": 1804,
        "creatinine": 9374,
        "hemoglobin": 10275,
        "hematocrit": 10308,
        "platelets": 10255,
        "wbc": 10266,
        "bicarbonate": 9136,
    },
}


def parse_lab_value(val_str: object, val_num: object) -> tuple[float, int, int]:
    """Parse lab value with censoring logic per D2.5.3."""
    below_limit = 0
    above_limit = 0
    if pd.notna(val_str):
        s = str(val_str).strip()
        m = CENSOR_RE.match(s)
        if m:
            op, num_str = m.groups()
            limit = float(num_str)
            if "<" in op:
                below_limit = 1
                return limit / 2.0, below_limit, above_limit
            elif ">" in op:
                above_limit = 1
                return limit, below_limit, above_limit
        try:
            return float(s), below_limit, above_limit
        except (ValueError, TypeError):
            pass

    if pd.notna(val_num):
        try:
            return float(val_num), below_limit, above_limit
        except (ValueError, TypeError):
            pass

    return np.nan, below_limit, above_limit


def build_lab_block_for_offset(
    offset_hours: int,
    events: pd.DataFrame,
    labs: pd.DataFrame,
    rules: dict,
    ed_link_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    qc: list[str] = []
    qc.append(f"--- Building Lab Block for offset {offset_hours}h ---")

    ev = events[["note_id", "subject_id", "index_time"]].copy()
    ev["cutoff"] = ev["index_time"] - pd.Timedelta(hours=offset_hours)

    analyte_features = {}
    audit_times = {"note_id": ev["note_id"], "cutoff": ev["cutoff"]}
    audit_df = pd.DataFrame(audit_times)

    targets_curr = REGRESSION_TARGETS[offset_hours]

    for analyte, cfg in rules["analytes"].items():
        itemids = cfg["itemids"]
        win_hours = cfg["window_hours"]
        lim_min, lim_max = cfg["plausibility"]
        win = pd.Timedelta(hours=win_hours)

        # Subset labs for this analyte
        sub_labs = labs[labs["itemid"].isin(itemids)].copy()

        # Join with events on subject_id
        m = ev[["note_id", "subject_id", "cutoff"]].merge(sub_labs, on="subject_id", how="inner")

        # Temporal qualification: charttime < cutoff, storetime < cutoff, charttime >= cutoff - win
        qual = m[
            (m["charttime"] < m["cutoff"])
            & (m["storetime"] < m["cutoff"])
            & (m["charttime"] >= (m["cutoff"] - win))
        ].copy()

        # lab_<a>_ordered: defined on qualifying rows before plausibility filtering
        ordered_note_ids = set(qual["note_id"].unique())
        ordered_count = len(ordered_note_ids)

        # Check against regression targets
        target_val = targets_curr[analyte]
        if analyte == "nt_probnp":
            # Documented change: target included 51921 (pleural)
            sub_pl = labs[labs["itemid"].isin([50963, 51921])].copy()
            m_pl = ev[["note_id", "subject_id", "cutoff"]].merge(sub_pl, on="subject_id", how="inner")
            q_pl = m_pl[
                (m_pl["charttime"] < m_pl["cutoff"])
                & (m_pl["storetime"] < m_pl["cutoff"])
                & (m_pl["charttime"] >= (m_pl["cutoff"] - win))
            ]
            pl_count = q_pl["note_id"].nunique()
            delta_pl = pl_count - ordered_count
            qc.append(
                f"  {analyte:12s} ordered={ordered_count:,} | target={target_val:,} | with_pleural_51921={pl_count:,} | delta={delta_pl} (fully explained by D2.5.1)"
            )
            assert pl_count == target_val, f"NT-proBNP regression mismatch at {offset_hours}h!"
        else:
            qc.append(
                f"  {analyte:12s} ordered={ordered_count:,} | target={target_val:,} | match={ordered_count == target_val}"
            )
            assert ordered_count == target_val, f"{analyte} target mismatch at {offset_hours}h!"

        # Track audit source times
        if not qual.empty:
            max_c = qual.groupby("note_id")["charttime"].max().rename(f"max_lab_{analyte}_charttime")
            max_s = qual.groupby("note_id")["storetime"].max().rename(f"max_lab_{analyte}_storetime")
            audit_df = audit_df.merge(max_c, on="note_id", how="left")
            audit_df = audit_df.merge(max_s, on="note_id", how="left")
        else:
            audit_df[f"max_lab_{analyte}_charttime"] = pd.NaT
            audit_df[f"max_lab_{analyte}_storetime"] = pd.NaT

        # Plausibility filtering
        # Parse values
        parsed = [parse_lab_value(r.value, r.valuenum) for r in qual.itertuples()]
        if parsed:
            vals, bel, abv = zip(*parsed)
            qual["cleaned_val"] = vals
        else:
            qual["cleaned_val"] = pd.Series(dtype=float)

        # Apply plausibility limits
        qual_valid = qual[
            qual["cleaned_val"].notna()
            & qual["cleaned_val"].between(lim_min, lim_max)
        ].copy()

        # Latest valid value: tie-break by charttime, storetime, itemid ascending
        if not qual_valid.empty:
            latest = (
                qual_valid.sort_values(
                    ["note_id", "charttime", "storetime", "itemid"],
                    ascending=[True, True, True, True],
                )
                .drop_duplicates("note_id", keep="last")
                .copy()
            )
            latest["hours_since"] = (
                (latest["cutoff"] - latest["charttime"]).dt.total_seconds() / 3600.0
            )
            val_map = dict(zip(latest["note_id"], latest["cleaned_val"]))
            hrs_map = dict(zip(latest["note_id"], latest["hours_since"]))
        else:
            val_map = {}
            hrs_map = {}

        # Create feature columns across full cohort
        analyte_features[f"lab_{analyte}_ordered"] = ev["note_id"].isin(ordered_note_ids).astype("int8")
        analyte_features[f"lab_{analyte}_value"] = ev["note_id"].map(val_map).astype(float)
        analyte_features[f"lab_{analyte}_hours_since"] = ev["note_id"].map(hrs_map).astype(float)

    # Timing assertions on audit_df
    for c in audit_df.columns:
        if c.startswith("max_lab_"):
            non_null = audit_df[c].dropna()
            if not non_null.empty:
                cutoffs = audit_df.loc[non_null.index, "cutoff"]
                violations = (non_null >= cutoffs).sum()
                assert violations == 0, f"Timing violation in {c}!"

    # QC: Coverage by ED-present vs ED-absent
    qc.append("Coverage by ED-present vs ED-absent (ordered == 1):")
    ed_present_notes = set(ed_link_df.loc[ed_link_df["ed_stay_present"] == 1, "note_id"])
    ed_mask = ev["note_id"].isin(ed_present_notes)
    n_ed_pres = int(ed_mask.sum())
    n_ed_abs = len(ev) - n_ed_pres
    for analyte in rules["analytes"]:
        ord_s = analyte_features[f"lab_{analyte}_ordered"]
        cnt_pres = int(ord_s[ed_mask].sum())
        cnt_abs = int(ord_s[~ed_mask].sum())
        qc.append(
            f"  {analyte:12s} ED-present: {cnt_pres:5d}/{n_ed_pres:5d} ({cnt_pres/n_ed_pres*100:5.2f}%) | ED-absent: {cnt_abs:5d}/{n_ed_abs:5d} ({cnt_abs/n_ed_abs*100:5.2f}%)"
        )

    # QC: Storetime - charttime > 6h share
    qc.append("Storetime lag (> 6 hours) among qualifying results:")
    qual_all = labs[labs["storetime"].notna() & labs["charttime"].notna()].copy()
    qual_all["lag_hours"] = (qual_all["storetime"] - qual_all["charttime"]).dt.total_seconds() / 3600.0
    lag_gt6 = (qual_all["lag_hours"] > 6.0).mean()
    qc.append(f"  Share of cohort lab results with storetime - charttime > 6h: {lag_gt6*100:.2f}%")

    # Assemble final block
    block_df = pd.DataFrame({"note_id": ev["note_id"]})
    for col_name, s in analyte_features.items():
        block_df[col_name] = s.values

    assert len(block_df) == 19942, f"Expected 19,942 rows, got {len(block_df)}"
    assert block_df["note_id"].nunique() == 19942, "note_id not unique!"

    return block_df, audit_df, qc


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Lab feature block (v5)")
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
        "STEP 3E: LAB FEATURE BLOCK QC REPORT",
        f"Timestamp: {datetime.datetime.now(datetime.timezone.utc).isoformat()}",
        "",
    ]

    print("=== Loading cohort events and labs ===")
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

    with open(LAB_RULES_JSON, "r", encoding="utf-8") as f:
        rules = json.load(f)

    # Load labs_cohort_filtered.parquet
    labs = pd.read_parquet(
        LABS_PARQUET,
        columns=["subject_id", "itemid", "charttime", "storetime", "value", "valuenum"],
    )
    # Exclude missing storetime (D2.5.5, A8)
    labs = labs[labs["storetime"].notna() & labs["charttime"].notna()].copy()
    labs["charttime"] = pd.to_datetime(labs["charttime"])
    labs["storetime"] = pd.to_datetime(labs["storetime"])
    print(f"Labs with valid storetime (parsed as datetime): {len(labs):,}")

    # Load ED stay present from block_ed_offset0 for QC stratified reporting
    ed_block = pd.read_parquet(FEATURES_V5_DIR / "block_ed_offset0.parquet", columns=["note_id", "ed_stay_present"])

    for offset in offsets:
        feat_block, audit_df, qc_lines = build_lab_block_for_offset(
            offset,
            events,
            labs,
            rules,
            ed_block,
        )
        all_qc.extend(qc_lines)

        feat_path = FEATURES_V5_DIR / f"block_lab_offset{offset}.parquet"
        feat_block.to_parquet(feat_path, index=False)
        print(f"Saved {feat_path} ({len(feat_block):,} rows, {len(feat_block.columns)} cols)")

        audit_path = AUDIT_DIR / f"lab_source_times_offset{offset}.parquet"
        audit_df.to_parquet(audit_path, index=False)
        print(f"Saved {audit_path} ({len(audit_df):,} rows)")

        if offset == 0:
            all_qc.append(
                f"CHECK 3E.1 | condition: lab_ordered_counts_match_targets_with_d3e_explanation | measured: all_13_analytes_verified | status: PASS"
            )
            all_qc.append(
                f"CHECK 3E.2 | condition: lab_storetime_missing_excluded_never_imputed | measured: True | status: PASS"
            )

    report_path = FEATURES_V5_DIR / "qc_block_lab.txt"
    report_path.write_text("\n".join(all_qc) + "\n", encoding="utf-8")
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
