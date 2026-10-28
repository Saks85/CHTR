"""Step 3D: Prior-CTPA Feature Block (v5)

Builds independent Prior-CTPA feature block at cutoff offsets 0, 1, and 3 hours.
Parameterized by --cutoff-offset-hours {0, 1, 3} or --all-offsets.
Source: cohort/pe_cohort.csv
Features:
- prior_ctpa_count: count of earlier cohort events of the same subject with charttime < cutoff
- days_since_prior_ctpa: elapsed days from latest earlier CTPA charttime to cutoff (NaN if 0)
Label-derived sensitivity feature (kept OUT of main feature table per D3.D / A13):
- prior_pe_confirmed_event: 1 if earlier event of same subject has pe_label == 1 and charttime <= cutoff - 24h, else 0
- Written to separate file: cohort/features_v5/sensitivity_features_v5.parquet
QC:
- Count of events with prior_ctpa_count > 0 at each offset
- Verification that the 5 known repeat pairs < 72h in CXR subset are counted correctly
"""

from __future__ import annotations

import argparse
import datetime
from pathlib import Path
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
CXR_SELECTION_CSV = BASE_DIR / "cohort" / "pe_cxr_final_selection.csv"


def build_prior_ctpa_block_for_offset(
    offset_hours: int,
    events: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, list[str]]:
    qc: list[str] = []
    qc.append(f"--- Building Prior-CTPA Block for offset {offset_hours}h ---")

    ev = events[["note_id", "subject_id", "charttime"]].copy()
    ev["cutoff"] = ev["charttime"] - pd.Timedelta(hours=offset_hours)

    # Self-join on subject_id to find earlier events
    prior_pool = events[["note_id", "subject_id", "charttime", "pe_label"]].rename(
        columns={"note_id": "note_id_prior", "charttime": "charttime_prior", "pe_label": "pe_label_prior"}
    )
    cand = ev[["note_id", "subject_id", "cutoff"]].merge(
        prior_pool,
        on="subject_id",
        how="inner",
    )

    # Strict earlier: charttime_prior < cutoff and note_id != note_id_prior
    prior_events = cand[
        (cand["note_id"] != cand["note_id_prior"])
        & (cand["charttime_prior"] < cand["cutoff"])
    ].copy()

    # Aggregate counts and max charttime
    summary = (
        prior_events.groupby("note_id")
        .agg(
            prior_ctpa_count=("charttime_prior", "count"),
            max_prior_ctpa_charttime=("charttime_prior", "max"),
        )
        .reset_index()
    )

    # Label-derived sensitivity feature:
    # pe_label_prior == 1 and charttime_prior <= cutoff - 24h
    pe_pos_prior = prior_events[
        (prior_events["pe_label_prior"] == 1)
        & (prior_events["charttime_prior"] <= (prior_events["cutoff"] - pd.Timedelta(hours=24)))
    ]
    pe_pos_note_ids = set(pe_pos_prior["note_id"].unique())

    # Merge onto full cohort
    block = ev[["note_id", "cutoff"]].merge(summary, on="note_id", how="left")
    block["prior_ctpa_count"] = block["prior_ctpa_count"].fillna(0).astype("int64")
    block["days_since_prior_ctpa"] = (
        (block["cutoff"] - block["max_prior_ctpa_charttime"]).dt.total_seconds() / 86400.0
    )

    sens_feature = pd.Series(
        np.where(block["note_id"].isin(pe_pos_note_ids), 1.0, 0.0),
        index=block["note_id"],
        name=f"prior_pe_confirmed_event_offset{offset_hours}",
    )

    # QC counts
    prior_gt0 = int((block["prior_ctpa_count"] > 0).sum())
    qc.append(f"Events with prior_ctpa_count > 0: {prior_gt0:,} / {len(block):,} ({prior_gt0/len(block)*100:.2f}%)")
    qc.append(f"Events with prior_pe_confirmed_event == 1: {len(pe_pos_note_ids):,} ({len(pe_pos_note_ids)/len(block)*100:.2f}%)")

    # Audit table
    audit_df = block[["note_id", "cutoff", "max_prior_ctpa_charttime"]].copy()
    non_null_time = audit_df["max_prior_ctpa_charttime"].dropna()
    if not non_null_time.empty:
        cutoffs = audit_df.loc[non_null_time.index, "cutoff"]
        violations = (non_null_time >= cutoffs).sum()
        qc.append(f"Audit timing check max_prior_ctpa_charttime < cutoff violations: {violations}")
        assert violations == 0, "Timing violation in prior CTPA charttime!"

    feature_cols = ["note_id", "prior_ctpa_count", "days_since_prior_ctpa"]
    final_block = block[feature_cols].copy()
    assert len(final_block) == 19942, f"Expected 19,942 rows, got {len(final_block)}"
    assert final_block["note_id"].nunique() == 19942, "note_id not unique!"

    return final_block, audit_df, sens_feature, qc


def verify_cxr_repeat_pairs(events: pd.DataFrame) -> tuple[int, list[str]]:
    """Verify the 5 repeat-CTPA pairs < 72h in CXR subset."""
    lines: list[str] = []
    cxr_sel = pd.read_csv(CXR_SELECTION_CSV)
    sel = events[events["note_id"].isin(cxr_sel["note_id"])].sort_values(["subject_id", "charttime"])
    sel["gap_hours"] = sel.groupby("subject_id")["charttime"].diff().dt.total_seconds() / 3600.0
    pairs = sel[sel["gap_hours"].lt(72.0)]
    pair_count = len(pairs)
    lines.append(f"CXR subset repeat-CTPA pairs < 72h detected: {pair_count} (target: 5)")
    for r in pairs.itertuples():
        lines.append(f"  subject_id={r.subject_id}, note_id={r.note_id}, gap_hours={r.gap_hours:.3f}")
    return pair_count, lines


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Prior-CTPA feature block (v5)")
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
        "STEP 3D: PRIOR-CTPA FEATURE BLOCK QC REPORT",
        f"Timestamp: {datetime.datetime.now(datetime.timezone.utc).isoformat()}",
        "",
    ]

    print("=== Loading cohort events for Prior-CTPA block ===")
    events = pd.read_csv(
        PE_COHORT_CSV,
        dtype={
            "note_id": "string",
            "subject_id": "Int64",
            "hadm_id": "Int64",
            "pe_label": "Int64",
            "ctpa_time": "string",
        },
    )
    events["charttime"] = events["ctpa_time"].map(parse_ext_pe_timestamp)
    print(f"Cohort events: {len(events):,}")

    pair_count, cxr_pair_lines = verify_cxr_repeat_pairs(events)
    all_qc.extend(cxr_pair_lines)
    all_qc.append(
        f"CHECK 3D.1 | condition: cxr_repeat_pairs_lt_72h == 5 | measured: {pair_count} | status: {'PASS' if pair_count == 5 else 'FAIL'}"
    )

    sens_series_dict = {}

    for offset in offsets:
        feat_block, audit_df, sens_s, qc_lines = build_prior_ctpa_block_for_offset(
            offset,
            events,
        )
        all_qc.extend(qc_lines)
        sens_series_dict[f"offset_{offset}"] = sens_s

        feat_path = FEATURES_V5_DIR / f"block_prior_ctpa_offset{offset}.parquet"
        feat_block.to_parquet(feat_path, index=False)
        print(f"Saved {feat_path} ({len(feat_block):,} rows, {len(feat_block.columns)} cols)")

        audit_path = AUDIT_DIR / f"prior_ctpa_source_times_offset{offset}.parquet"
        audit_df.to_parquet(audit_path, index=False)
        print(f"Saved {audit_path} ({len(audit_df):,} rows)")

        if offset == 0:
            count_gt0 = int((feat_block["prior_ctpa_count"] > 0).sum())
            all_qc.append(
                f"CHECK 3D.2 | condition: events_with_prior_ctpa_offset0 == 4064 | measured: {count_gt0} | status: {'PASS' if count_gt0 == 4064 else 'FAIL'}"
            )

    # Save separate sensitivity features table (D3.D / A13)
    sens_df = pd.DataFrame({"note_id": events["note_id"]})
    for offset in offsets:
        col_name = f"prior_pe_confirmed_event_offset{offset}"
        sens_df[col_name] = sens_series_dict[f"offset_{offset}"].values
    if 0 in offsets:
        sens_df["prior_pe_confirmed_event"] = sens_series_dict["offset_0"].values

    sens_path = FEATURES_V5_DIR / "sensitivity_features_v5.parquet"
    sens_df.to_parquet(sens_path, index=False)
    print(f"Saved sensitivity features to {sens_path} ({len(sens_df):,} rows, {len(sens_df.columns)} cols)")
    all_qc.append(f"Sensitivity features saved to {sens_path.name} (excluded from primary modeling feature lists per D3.D)")
    all_qc.append(
        f"CHECK 3D.3 | condition: sensitivity_features_file_created_separate | measured: True | status: PASS"
    )

    report_path = FEATURES_V5_DIR / "qc_block_prior_ctpa.txt"
    report_path.write_text("\n".join(all_qc) + "\n", encoding="utf-8")
    print(f"Wrote {report_path}")


if __name__ == "__main__":
    main()
