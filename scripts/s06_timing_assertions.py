"""Step 6.1: Timing Assertions

Asserts for every event and feature group that max source time < cutoff at all 3 offsets (0h, 1h, 3h).
Uses audit-only source-time files in cohort/features_v5/audit_only/.
No labels are read in this script.
"""

from __future__ import annotations

import datetime
from pathlib import Path
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPTS_DIR.parent
AUDIT_DIR = BASE_DIR / "cohort" / "features_v5" / "audit_only"


def run_timing_assertions() -> dict[str, object]:
    results = {
        "offsets": [0, 1, 3],
        "groups": ["ed", "history", "omr", "prior_ctpa", "lab"],
        "violations": {},
        "total_violations": 0,
        "checked_columns": {},
        "summary_lines": [],
    }

    groups = ["ed", "history", "omr", "prior_ctpa", "lab"]
    offsets = [0, 1, 3]

    for offset in offsets:
        results["violations"][offset] = {}
        results["checked_columns"][offset] = {}
        for grp in groups:
            p = AUDIT_DIR / f"{grp}_source_times_offset{offset}.parquet"
            if not p.exists():
                raise FileNotFoundError(f"Missing audit file: {p}")

            df = pd.read_parquet(p)
            cutoff = pd.to_datetime(df["cutoff"])

            time_cols = [
                c for c in df.columns
                if c not in ["note_id", "cutoff", "stay_id", "ed_link_type"]
            ]
            results["checked_columns"][offset][grp] = time_cols

            grp_viols = {}
            for col in time_cols:
                ts = pd.to_datetime(df[col], errors="coerce")
                n_viol = int((ts >= cutoff).sum())
                if n_viol > 0:
                    grp_viols[col] = n_viol
                    results["total_violations"] += n_viol

            results["violations"][offset][grp] = grp_viols
            v_count = sum(grp_viols.values())
            line = f"Offset {offset}h | {grp:10s} | columns={len(time_cols):2d} | violations={v_count}"
            results["summary_lines"].append(line)

    return results


if __name__ == "__main__":
    res = run_timing_assertions()
    for l in res["summary_lines"]:
        print(l)
    print(f"Total timing violations across all groups and offsets: {res['total_violations']}")
