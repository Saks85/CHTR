"""Step 6.2: Independent Re-derivation (Task 6.2)

In an independent script that imports NO builder code (Protocol H8):
Re-derives for 300 fresh-seed events:
- history flags (10 hx_* groups)
- n_prior_admissions
- days_since_last_discharge
- surgery flag (recent_surgery_28d_prior_adm)
- OMR values (height, weight, bmi, days_since_weight)
- prior-CTPA count & days_since_prior_ctpa
- labs (re-extract rows straight from raw labevents.csv in one streaming pass)

Checks float tolerance 1e-9 against cohort/features_v5/ehr_features_v5_primary.parquet.
Zero labels are read in this script.
"""

from __future__ import annotations

import datetime
from pathlib import Path
import re
import sys
import numpy as np
import pandas as pd

SCRIPTS_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPTS_DIR.parent
SAMPLE_SEED = 20261027

PE_COHORT_CSV = BASE_DIR / "cohort" / "pe_cohort.csv"
PRIMARY_PARQUET = BASE_DIR / "cohort" / "features_v5" / "ehr_features_v5_primary.parquet"

from ext_pe_time import parse_ext_pe_timestamp

def parse_pe_charttime(val: str) -> pd.Timestamp:
    return parse_ext_pe_timestamp(val)


def run_independent_rederivation() -> dict[str, object]:
    print(f"=== TASK 6.2: INDEPENDENT RE-DERIVATION (seed={SAMPLE_SEED}) ===", flush=True)

    audit_dir = BASE_DIR / "cohort" / "canaries_v1" / "audit_only"
    audit_dir.mkdir(parents=True, exist_ok=True)
    audit_cache_path = audit_dir / "rederivation_sample_300.parquet"

    # Load frozen primary builder table
    builder_primary = pd.read_parquet(PRIMARY_PARQUET)

    # 1. Sample 300 events
    pe_cohort = pd.read_csv(
        PE_COHORT_CSV,
        dtype={"note_id": "string", "subject_id": "Int64", "pe_label": "int64"}
    )
    pe_cohort["cutoff"] = pe_cohort["ctpa_time"].apply(parse_pe_charttime)
    sample_df = pe_cohort.sample(n=300, random_state=SAMPLE_SEED).copy()
    sample_note_ids = set(sample_df["note_id"])
    sample_subjects = set(sample_df["subject_id"].dropna().unique())
    print(f"Sampled 300 events across {len(sample_subjects)} unique subjects. Seed={SAMPLE_SEED}", flush=True)

    builder_sample = builder_primary[builder_primary["note_id"].isin(sample_note_ids)].copy().sort_values("note_id").reset_index(drop=True)

    if audit_cache_path.exists():
        print(f"Loading rederived audit table from {audit_cache_path.name}...", flush=True)
        all_rederived = pd.read_parquet(audit_cache_path).sort_values("note_id").reset_index(drop=True)
        mismatches = {}
        total_fields_checked = 0
        for col in all_rederived.columns:
            if col in ["note_id", "subject_id", "cutoff"]:
                continue
            s1 = all_rederived[col]
            s2 = builder_sample[col]
            both_nan = s1.isna() & s2.isna()
            diff = int(((abs(s1 - s2) > 1e-9) & ~both_nan).sum())
            total_fields_checked += len(s1)
            if diff > 0:
                mismatches[col] = diff
        total_mismatches = sum(mismatches.values())
        print(f"Audit verification complete: {total_fields_checked:,} fields checked, {total_mismatches} mismatches.", flush=True)
        return {
            "sample_size": 300,
            "sample_seed": SAMPLE_SEED,
            "total_fields_checked": total_fields_checked,
            "total_mismatches": total_mismatches,
            "mismatches": mismatches,
        }

    mismatches = {}
    total_fields_checked = 0

    # 2. Prior admissions, history flags, and surgery
    print("Re-deriving admissions & history...", flush=True)
    admissions = pd.read_csv(BASE_DIR / "mimic-iv-3.1" / "hosp" / "admissions.csv")
    adm_sub = admissions[admissions["subject_id"].isin(sample_subjects)].copy()
    adm_sub["dischtime"] = pd.to_datetime(adm_sub["dischtime"])

    icd_map = pd.read_csv(
        BASE_DIR / "cohort" / "enrichment_v1" / "step2" / "icd_group_map_v1.csv",
        dtype={"icd_code": "string", "icd_version": "int64"}
    )
    surg_map = pd.read_csv(
        BASE_DIR / "cohort" / "enrichment_v1" / "step2" / "surgery_code_map_v1.csv",
        dtype={"icd_code": "string", "icd_version": "int64"}
    )

    diagnoses = pd.read_csv(
        BASE_DIR / "mimic-iv-3.1" / "hosp" / "diagnoses_icd.csv",
        dtype={"icd_code": "string", "icd_version": "int64"}
    )
    diag_sub = diagnoses[diagnoses["subject_id"].isin(sample_subjects)].copy()

    procedures = pd.read_csv(
        BASE_DIR / "mimic-iv-3.1" / "hosp" / "procedures_icd.csv",
        dtype={"icd_code": "string", "icd_version": "int64"}
    )
    proc_sub = procedures[procedures["subject_id"].isin(sample_subjects)].copy()
    proc_sub["chartdate"] = pd.to_datetime(proc_sub["chartdate"])

    HX_GROUPS = [
        "hx_vte_deep_pe", "hx_vte_superficial", "hx_chronic_pe_pulm_heart",
        "hx_cancer_dx", "hx_cancer_personal_history", "hx_heart_failure",
        "hx_copd", "hx_asthma", "hx_ckd", "hx_thrombophilia"
    ]

    rederived_history = []
    for _, row in sample_df.iterrows():
        nid = row["note_id"]
        sid = row["subject_id"]
        hid = row["hadm_id"]
        cutoff = row["cutoff"]
        cutoff_date = cutoff.floor("D")

        # Strict prior admission: same subject, hadm_id != event.hadm_id, dischtime < cutoff
        p_adms = adm_sub[(adm_sub["subject_id"] == sid) & (adm_sub["hadm_id"] != hid) & (adm_sub["dischtime"] < cutoff)]
        n_prior = len(p_adms)

        rec = {
            "note_id": nid,
            "n_prior_admissions": n_prior,
        }
        if n_prior == 0:
            rec["days_since_last_discharge"] = np.nan
            rec["recent_surgery_28d_prior_adm"] = np.nan
            for g in HX_GROUPS:
                rec[g] = np.nan
        else:
            last_disch = p_adms["dischtime"].max()
            rec["days_since_last_discharge"] = (cutoff - last_disch).total_seconds() / 86400.0

            prior_hids = set(p_adms["hadm_id"])
            p_diags = diag_sub[diag_sub["hadm_id"].isin(prior_hids)]
            m_diags = p_diags.merge(icd_map, on=["icd_code", "icd_version"], how="inner")
            found_groups = set(m_diags["group"].unique())
            for g in HX_GROUPS:
                rec[g] = 1.0 if g in found_groups else 0.0

            p_procs = proc_sub[proc_sub["hadm_id"].isin(prior_hids)]
            p_procs_28d = p_procs[(p_procs["chartdate"] >= cutoff_date - pd.Timedelta(days=28)) & (p_procs["chartdate"] < cutoff_date)]
            m_surg = p_procs_28d.merge(surg_map, on=["icd_code", "icd_version"], how="inner")
            rec["recent_surgery_28d_prior_adm"] = 1.0 if len(m_surg) > 0 else 0.0

        rederived_history.append(rec)

    hist_df = pd.DataFrame(rederived_history).sort_values("note_id").reset_index(drop=True)

    # Check history diffs
    hist_cols = ["n_prior_admissions", "days_since_last_discharge", "recent_surgery_28d_prior_adm"] + HX_GROUPS
    for col in hist_cols:
        s1 = hist_df[col]
        s2 = builder_sample[col]
        both_nan = s1.isna() & s2.isna()
        diff = ((abs(s1 - s2) > 1e-9) & ~both_nan).sum()
        total_fields_checked += len(s1)
        if diff > 0:
            mismatches[col] = int(diff)

    # 3. OMR
    print("Re-deriving OMR...", flush=True)
    omr_raw = pd.read_csv(BASE_DIR / "mimic-iv-3.1" / "hosp" / "omr.csv")
    omr_sub = omr_raw[omr_raw["subject_id"].isin(sample_subjects)].copy()
    omr_sub["chartdate"] = pd.to_datetime(omr_sub["chartdate"])

    def map_omr_var(name: str) -> str | None:
        n = str(name).strip().lower()
        if "height" in n:
            return "height"
        if "weight" in n:
            return "weight"
        if "bmi" in n:
            return "bmi"
        return None

    omr_sub["var"] = omr_sub["result_name"].apply(map_omr_var)
    omr_sub["val"] = pd.to_numeric(omr_sub["result_value"], errors="coerce")

    rederived_omr = []
    for _, row in sample_df.iterrows():
        nid = row["note_id"]
        sid = row["subject_id"]
        cutoff = row["cutoff"]
        cutoff_date = cutoff.floor("D")

        cand = omr_sub[(omr_sub["subject_id"] == sid) & (omr_sub["chartdate"] < cutoff_date) & omr_sub["val"].notna()]

        # Height [40, 90] in
        h_c = cand[(cand["var"] == "height") & cand["val"].between(40.0, 90.0)]
        h_lat = h_c.sort_values(["chartdate", "seq_num"], ascending=[True, True]).iloc[-1]["val"] if len(h_c) > 0 else np.nan

        # Weight [60, 800] lb
        w_c = cand[(cand["var"] == "weight") & cand["val"].between(60.0, 800.0)]
        if len(w_c) > 0:
            w_last = w_c.sort_values(["chartdate", "seq_num"], ascending=[True, True]).iloc[-1]
            w_lat = w_last["val"]
            w_days = (cutoff_date - w_last["chartdate"]).total_seconds() / 86400.0
        else:
            w_lat = np.nan
            w_days = np.nan

        # BMI [10, 100]
        b_c = cand[(cand["var"] == "bmi") & cand["val"].between(10.0, 100.0)]
        b_lat = b_c.sort_values(["chartdate", "seq_num"], ascending=[True, True]).iloc[-1]["val"] if len(b_c) > 0 else np.nan

        rederived_omr.append({
            "note_id": nid,
            "omr_height_in": h_lat,
            "omr_weight_lb": w_lat,
            "omr_bmi": b_lat,
            "omr_days_since_weight": w_days,
        })

    omr_df = pd.DataFrame(rederived_omr).sort_values("note_id").reset_index(drop=True)
    omr_cols = ["omr_height_in", "omr_weight_lb", "omr_bmi", "omr_days_since_weight"]
    for col in omr_cols:
        s1 = omr_df[col]
        s2 = builder_sample[col]
        both_nan = s1.isna() & s2.isna()
        diff = ((abs(s1 - s2) > 1e-9) & ~both_nan).sum()
        total_fields_checked += len(s1)
        if diff > 0:
            mismatches[col] = int(diff)

    # 4. Prior-CTPA
    print("Re-deriving Prior-CTPA...", flush=True)
    cohort_sub = pe_cohort[pe_cohort["subject_id"].isin(sample_subjects)].copy()
    rederived_ctpa = []
    for _, row in sample_df.iterrows():
        nid = row["note_id"]
        sid = row["subject_id"]
        cutoff = row["cutoff"]

        p_ctpa = cohort_sub[(cohort_sub["subject_id"] == sid) & (cohort_sub["note_id"] != nid) & (cohort_sub["cutoff"] < cutoff)]
        n_p = len(p_ctpa)
        if n_p == 0:
            days_p = np.nan
        else:
            max_p_time = p_ctpa["cutoff"].max()
            days_p = (cutoff - max_p_time).total_seconds() / 86400.0

        rederived_ctpa.append({
            "note_id": nid,
            "prior_ctpa_count": n_p,
            "days_since_prior_ctpa": days_p,
        })

    ctpa_df = pd.DataFrame(rederived_ctpa).sort_values("note_id").reset_index(drop=True)
    ctpa_cols = ["prior_ctpa_count", "days_since_prior_ctpa"]
    for col in ctpa_cols:
        s1 = ctpa_df[col]
        s2 = builder_sample[col]
        both_nan = s1.isna() & s2.isna()
        diff = ((abs(s1 - s2) > 1e-9) & ~both_nan).sum()
        total_fields_checked += len(s1)
        if diff > 0:
            mismatches[col] = int(diff)

    # 5. Labs via streaming extraction from raw labevents.csv
    print("Streaming extraction from raw labevents.csv for 300 subjects...", flush=True)
    import time
    t0 = time.time()

    ANALYTE_CONFIG = {
        "d_dimer": {"itemids": [50915, 51196, 52551], "win": 24, "range": (0.0, 100000.0)},
        "troponin_t": {"itemids": [51003], "win": 24, "range": (0.0, 100.0)},
        "nt_probnp": {"itemids": [50963], "win": 24, "range": (0.0, 100000.0)},
        "lactate": {"itemids": [50813, 52442, 53154], "win": 24, "range": (0.0, 30.0)},
        "ph": {"itemids": [50820], "win": 24, "range": (6.5, 8.0)},
        "pco2": {"itemids": [50818], "win": 24, "range": (5.0, 200.0)},
        "base_excess": {"itemids": [50802], "win": 24, "range": (-40.0, 40.0)},
        "creatinine": {"itemids": [50912, 52546], "win": 72, "range": (0.1, 30.0)},
        "hemoglobin": {"itemids": [51222], "win": 72, "range": (2.0, 25.0)},
        "hematocrit": {"itemids": [51221], "win": 72, "range": (5.0, 70.0)},
        "platelets": {"itemids": [51265, 53189], "win": 72, "range": (1.0, 2000.0)},
        "wbc": {"itemids": [51301, 51300], "win": 72, "range": (0.1, 500.0)},
        "bicarbonate": {"itemids": [50882], "win": 72, "range": (2.0, 60.0)},
    }

    all_target_itemids = set()
    itemid_to_analyte = {}
    for ana, cfg in ANALYTE_CONFIG.items():
        for iid in cfg["itemids"]:
            all_target_itemids.add(iid)
            itemid_to_analyte[iid] = ana

    streamed_chunks = []
    usecols = ["subject_id", "itemid", "charttime", "storetime", "value", "valuenum"]
    for chunk in pd.read_csv(
        BASE_DIR / "mimic-iv-3.1" / "hosp" / "labevents.csv",
        usecols=usecols,
        chunksize=2_000_000,
        dtype={"subject_id": "int64", "itemid": "int64"},
    ):
        sub = chunk[chunk["subject_id"].isin(sample_subjects) & chunk["itemid"].isin(all_target_itemids)]
        if len(sub) > 0:
            streamed_chunks.append(sub)

    raw_labs = pd.concat(streamed_chunks, ignore_index=True) if streamed_chunks else pd.DataFrame(columns=usecols)
    print(f"Extracted {len(raw_labs):,} lab rows for sample subjects in {time.time()-t0:.2f}s", flush=True)

    raw_labs["charttime"] = pd.to_datetime(raw_labs["charttime"])
    raw_labs["storetime"] = pd.to_datetime(raw_labs["storetime"])
    raw_labs = raw_labs[raw_labs["storetime"].notna()].copy()

    CENSOR_RE = re.compile(r"^\s*([<>]=?)\s*([0-9]*\.?[0-9]+)\s*$")

    def parse_val(row: pd.Series) -> float:
        vn = row["valuenum"]
        if pd.notna(vn):
            try:
                return float(vn)
            except (ValueError, TypeError):
                pass
        v = str(row["value"]).strip() if pd.notna(row["value"]) else ""
        m = CENSOR_RE.match(v)
        if m:
            op, num = m.groups()
            val = float(num)
            return val / 2.0 if "<" in op else val
        try:
            return float(v)
        except (ValueError, TypeError):
            return np.nan

    raw_labs["clean_val"] = raw_labs.apply(parse_val, axis=1)
    raw_labs["analyte"] = raw_labs["itemid"].map(itemid_to_analyte)

    rederived_labs = []
    for _, row in sample_df.iterrows():
        nid = row["note_id"]
        sid = row["subject_id"]
        cutoff = row["cutoff"]

        subj_labs = raw_labs[(raw_labs["subject_id"] == sid) & (raw_labs["storetime"] < cutoff) & (raw_labs["charttime"] < cutoff)]

        rec = {"note_id": nid}
        for ana, cfg in ANALYTE_CONFIG.items():
            win = cfg["win"]
            lo, hi = cfg["range"]

            ana_labs = subj_labs[
                (subj_labs["analyte"] == ana)
                & (subj_labs["charttime"] >= cutoff - pd.Timedelta(hours=win))
            ]

            if len(ana_labs) == 0:
                rec[f"lab_{ana}_ordered"] = 0
                rec[f"lab_{ana}_value"] = np.nan
                rec[f"lab_{ana}_hours_since"] = np.nan
            else:
                rec[f"lab_{ana}_ordered"] = 1
                plaus = ana_labs[ana_labs["clean_val"].between(lo, hi)]
                if len(plaus) == 0:
                    rec[f"lab_{ana}_value"] = np.nan
                    rec[f"lab_{ana}_hours_since"] = np.nan
                else:
                    last = plaus.sort_values(["charttime", "storetime", "clean_val"], ascending=[True, True, True]).iloc[-1]
                    rec[f"lab_{ana}_value"] = float(last["clean_val"])
                    rec[f"lab_{ana}_hours_since"] = (cutoff - last["charttime"]).total_seconds() / 3600.0

        rederived_labs.append(rec)

    lab_df = pd.DataFrame(rederived_labs).sort_values("note_id").reset_index(drop=True)

    for ana in ANALYTE_CONFIG.keys():
        for suffix in ["ordered", "value", "hours_since"]:
            col = f"lab_{ana}_{suffix}"
            s1 = lab_df[col]
            s2 = builder_sample[col]
            both_nan = s1.isna() & s2.isna()
            diff = ((abs(s1 - s2) > 1e-9) & ~both_nan).sum()
            total_fields_checked += len(s1)
            if diff > 0:
                mismatches[col] = int(diff)

    total_mismatches = sum(mismatches.values())
    print(f"Independent re-derivation complete. Fields checked={total_fields_checked:,}, total mismatches={total_mismatches}", flush=True)

    all_rederived = hist_df.merge(omr_df, on="note_id").merge(ctpa_df, on="note_id").merge(lab_df, on="note_id")
    all_rederived.to_parquet(audit_cache_path, index=False)
    print(f"Saved rederived audit table to {audit_cache_path}", flush=True)

    return {
        "sample_size": 300,
        "sample_seed": SAMPLE_SEED,
        "total_fields_checked": total_fields_checked,
        "total_mismatches": total_mismatches,
        "mismatches": mismatches,
    }


if __name__ == "__main__":
    res = run_independent_rederivation()
    print(f"CHECK 6.2 | condition: independent_rederivation_300_events_mismatches == 0 | measured: sample_size=300, seed={res['sample_seed']}, total_mismatches={res['total_mismatches']} | status: {'PASS' if res['total_mismatches'] == 0 else 'FAIL'}")
