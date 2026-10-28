#!/usr/bin/env python3
"""Evidence-only feature alignment and evaluation feasibility audit."""
from __future__ import annotations

import hashlib
import json
import math
import platform
import re
import shutil
import time
import unicodedata
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
import torch
from torchvision.models import densenet121

SEED = 20260924
SAMPLE_SIZE = 200
SENSITIVE_TERMS = ["pulmonary embol", "embolism", "deep vein thromb", "dvt", "venous throm", "blood clot", "pe", "clot"]
TRIAGE = ["temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "acuity"]
VITAL_MAP = {"temperature": "ed_last_temperature", "heartrate": "ed_last_heartrate", "resprate": "ed_last_resprate", "o2sat": "ed_last_o2sat", "sbp": "ed_last_sbp", "dbp": "ed_last_dbp", "pain": "ed_last_pain", "rhythm": "ed_last_rhythm"}
MED_CLASSES = ["analgesic_non_opioid", "analgesic_opioid", "antibiotic_non_pe_specific", "cardiovascular_non_antithrombotic", "diabetes_non_insulin", "gastrointestinal", "other_chronic_medication", "psychotropic", "renal_electrolyte", "respiratory_inhaled_non_thrombotic"]


def pkg(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "not installed"


def json_safe(value):
    if isinstance(value, dict): return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [json_safe(v) for v in value]
    if isinstance(value, (np.integer, np.floating)): return value.item()
    return value


def parse_ctpa(value: object) -> pd.Timestamp:
    from ext_pe_time import parse_ext_pe_timestamp
    return parse_ext_pe_timestamp(value)


def same_value(a, b) -> bool:
    if pd.isna(a) and pd.isna(b): return True
    if isinstance(a, (float, np.floating)) or isinstance(b, (float, np.floating)):
        try: return bool(np.isclose(float(a), float(b), equal_nan=True, atol=1e-6))
        except (TypeError, ValueError): pass
    return str(a) == str(b)


def normalize_text(value: object) -> str:
    if pd.isna(value): return ""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text)).strip()


def normalize_identifier(value: object, width: int) -> str:
    if pd.isna(value): return ""
    text = re.sub(r"[^0-9]", "", str(value))
    return text.zfill(width) if text else ""


def choose_stay(event, edstays: pd.DataFrame):
    candidates = edstays[edstays.subject_id.eq(event.subject_id)].copy()
    if pd.notna(event.hadm_id): candidates = candidates[candidates.hadm_id.eq(event.hadm_id)]
    candidates = candidates[candidates.intime.le(event.index_time) & candidates.outtime.ge(event.index_time)]
    if candidates.empty: return None
    candidates["boundary"] = (event.index_time - candidates.intime).abs().dt.total_seconds()
    return candidates.sort_values(["boundary", "stay_id"], kind="mergesort").iloc[0]


def independent_alignment(base: Path, features: pd.DataFrame, cohort: pd.DataFrame) -> dict:
    patients = pd.read_csv(base / "mimic-iv-3.1/patients.csv.gz", usecols=["subject_id", "gender", "anchor_age", "anchor_year"])
    edstays = pd.read_csv(base / "mimic-iv-ed-2.2/ed/edstays.csv.gz", usecols=["subject_id", "hadm_id", "stay_id", "intime", "outtime"], parse_dates=["intime", "outtime"])
    triage = pd.read_csv(base / "mimic-iv-ed-2.2/ed/triage.csv.gz")
    vitals = pd.read_csv(base / "mimic-iv-ed-2.2/ed/vitalsign.csv.gz", usecols=["stay_id", "charttime"] + list(VITAL_MAP), parse_dates=["charttime"])
    medrecon = pd.read_csv(base / "mimic-iv-ed-2.2/ed/medrecon.csv.gz", usecols=["stay_id", "charttime", "name", "gsn", "ndc"], parse_dates=["charttime"], dtype={"name": "string", "gsn": "string", "ndc": "string"})
    pyxis = pd.read_csv(base / "mimic-iv-ed-2.2/ed/pyxis.csv.gz", usecols=["stay_id", "charttime", "name", "gsn"], parse_dates=["charttime"], dtype={"name": "string", "gsn": "string"})
    pyxis["ndc"] = pd.NA
    meds = pd.concat([medrecon, pyxis], ignore_index=True)
    mapping = pd.read_csv(base / "cohort/ehr_medication_mapping.csv", dtype="string")
    lookup = {(str(r.identifier_type), str(r.identifier)): str(getattr(r, "_3")) for r in mapping.itertuples(index=False)}
    sample = cohort.sample(SAMPLE_SIZE, random_state=SEED).sort_values("note_id")
    feature_index = features.set_index("note_id")
    mismatches = []
    checked = {"age": 0, "triage": 0, "vitals": 0, "medications": 0, "ed_link": 0}
    for event in sample.itertuples(index=False):
        actual = feature_index.loc[event.note_id]
        patient = patients[patients.subject_id.eq(event.subject_id)]
        if len(patient):
            p = patient.iloc[0]; expected_age = p.anchor_age + event.index_time.year - p.anchor_year if pd.notna(p.anchor_age) and pd.notna(p.anchor_year) else pd.NA
            if pd.notna(expected_age) and not 18 <= expected_age <= 120: expected_age = pd.NA
            checked["age"] += 1
            if not same_value(actual.age_at_index, expected_age): mismatches.append({"note_id": event.note_id, "field": "age_at_index", "expected": expected_age, "observed": actual.age_at_index})
        stay = choose_stay(event, edstays)
        expected_stay = None if stay is None else int(stay.stay_id)
        if not same_value(actual.ed_stay_present, int(stay is not None)):
            mismatches.append({"note_id": event.note_id, "field": "ed_stay_present", "expected": int(stay is not None), "observed": actual.ed_stay_present})
        checked["ed_link"] += 1
        if stay is None: continue
        tri = triage[triage.stay_id.eq(expected_stay)]
        if len(tri):
            row = tri.iloc[0]
            for field in TRIAGE:
                checked["triage"] += 1
                if not same_value(actual[field], row[field]): mismatches.append({"note_id": event.note_id, "field": field, "expected": row[field], "observed": actual[field]})
        vv = vitals[vitals.stay_id.eq(expected_stay) & vitals.charttime.lt(event.index_time)]
        if len(vv):
            row = vv.sort_values("charttime").iloc[-1]
            for source, target in VITAL_MAP.items():
                checked["vitals"] += 1
                if not same_value(actual[target], row[source]): mismatches.append({"note_id": event.note_id, "field": target, "expected": row[source], "observed": actual[target]})
        mm = meds[meds.stay_id.eq(expected_stay) & meds.charttime.lt(event.index_time)]
        flags = set()
        for med in mm.itertuples(index=False):
            ndc = normalize_identifier(med.ndc, 11)
            gsn = normalize_identifier(med.gsn, 6)
            name = normalize_text(med.name)
            category = lookup.get(("ndc", ndc)) or lookup.get(("gsn", gsn)) or lookup.get(("name", name))
            if category: flags.add(category)
        for category in MED_CLASSES:
            target = f"med_{category}"; checked["medications"] += 1
            expected = int(category in flags)
            if not same_value(actual[target], expected): mismatches.append({"note_id": event.note_id, "field": target, "expected": expected, "observed": actual[target]})
    return {"sample_size": len(sample), "checked_fields": checked, "mismatch_count": len(mismatches), "mismatches": mismatches, "independent_source": "raw patients, edstays, triage, vitalsign, medrecon, pyxis; no import from extract_ehr_features"}


def coverage(features: pd.DataFrame) -> dict:
    metadata = {"subject_id", "hadm_id", "note_id", "pe_label", "split", "yy09_ambiguous_timestamp", "known_cxr_repeat_ctpa_within_72h"}
    feature_cols = [c for c in features.columns if c not in metadata]
    output = {}
    for col in feature_cols:
        output[col] = {"ed_present_nonmissing_percent": float(features.loc[features.ed_stay_present.eq(1), col].notna().mean() * 100), "ed_absent_nonmissing_percent": float(features.loc[features.ed_stay_present.eq(0), col].notna().mean() * 100)}
    substantive = [c for c in feature_cols if not c.endswith("_missing") and c not in {"ed_block_missing", "ed_stay_present"}]
    only_age_sex = features[[c for c in substantive if c not in {"age_at_index", "gender"}]].isna().all(axis=1) & features.age_at_index.notna() & features.gender.notna()
    return {"per_feature": output, "only_age_and_sex_strict_count": int(only_age_sex.sum()), "definition": "All substantive non-missing values are age_at_index and gender; structural medication zeros count as observed."}


def folds_and_bootstrap(selected: pd.DataFrame, out: Path) -> dict:
    frame = selected.sort_values("note_id").reset_index(drop=True)
    assignments = []
    for repeat in range(5):
        splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED + repeat)
        for fold, (_, test_idx) in enumerate(splitter.split(frame, frame.pe_label, groups=frame.subject_id)):
            assignments.extend({"note_id": frame.iloc[i].note_id, "subject_id": frame.iloc[i].subject_id, "pe_label": frame.iloc[i].pe_label, "repeat": repeat + 1, "fold": fold + 1} for i in test_idx)
    folds = pd.DataFrame(assignments).sort_values(["repeat", "fold", "note_id"])
    folds.to_csv(out / "cxr_5x_repeated_grouped_folds.csv", index=False)
    fold_counts = folds.groupby(["repeat", "fold"]).pe_label.agg(["size", "sum"]).reset_index().to_dict("records")
    rng = np.random.default_rng(SEED)
    y = selected.pe_label.to_numpy()
    predictions = np.random.default_rng(SEED + 101).random(len(y))
    widths = {}
    for split_name, mask in [("test", selected.cxr_split.eq("test")), ("validate", selected.cxr_split.eq("validate"))]:
        yy, pp = y[mask], predictions[mask]
        aucs, aps = [], []
        for _ in range(2000):
            idx = rng.integers(0, len(yy), len(yy)); ys, ps = yy[idx], pp[idx]
            if len(np.unique(ys)) > 1:
                aucs.append(roc_auc_score(ys, ps)); aps.append(average_precision_score(ys, ps))
        widths[split_name] = {"n": len(yy), "positives": int(yy.sum()), "dummy_auroc_half_width_95": float((np.percentile(aucs, 97.5) - np.percentile(aucs, 2.5)) / 2), "dummy_auprc_half_width_95": float((np.percentile(aps, 97.5) - np.percentile(aps, 2.5)) / 2)}
    return {"fold_file": str(out / "cxr_5x_repeated_grouped_folds.csv"), "fold_counts": fold_counts, "bootstrap_dummy_predictor": widths}


def diagnostic_baselines(selected: pd.DataFrame, out: Path) -> dict:
    frame = selected.copy()
    metadata = pd.read_csv(Path(__file__).resolve().parents[1] / "mimic-iv-cxr-metadata/mimic-cxr-2.0.0-metadata.csv", usecols=["dicom_id", "PerformedProcedureStepDescription"], dtype={"dicom_id": "string", "PerformedProcedureStepDescription": "string"})
    frame = frame.merge(metadata, left_on="selected_dicom_id", right_on="dicom_id", how="left")
    text = frame.PerformedProcedureStepDescription.fillna("").str.lower()
    frame["portable"] = text.str.contains("portable").astype(int)
    frame["sex"] = frame.get("gender", pd.Series("unknown", index=frame.index))
    cohort = pd.read_csv(Path(__file__).resolve().parents[1] / "cohort/ehr_features.csv", usecols=["note_id", "age_at_index", "gender"])
    frame = frame.merge(cohort, on="note_id", how="left")
    results = {}
    rng = np.random.default_rng(SEED + 303)
    for name, cols in {"age_sex": ["age_at_index", "gender"], "view_portable": ["selected_view_position", "portable"]}.items():
        train = frame[frame.cxr_split.eq("train")]; valid = frame[frame.cxr_split.eq("validate")]
        transformers = [("num", StandardScaler(), [c for c in cols if c == "age_at_index"]), ("cat", OneHotEncoder(handle_unknown="ignore"), [c for c in cols if c in {"gender", "selected_view_position"}])]
        from sklearn.compose import ColumnTransformer
        transformer = ColumnTransformer(transformers=transformers, remainder="passthrough")
        model = make_pipeline(transformer, LogisticRegression(max_iter=1000, random_state=SEED))
        xcols = cols
        model.fit(train[xcols], train.pe_label)
        pred = model.predict_proba(valid[xcols])[:, 1]; yy = valid.pe_label.to_numpy()
        aucs, aps = [], []
        for _ in range(2000):
            idx = rng.integers(0, len(yy), len(yy)); ys, ps = yy[idx], pred[idx]
            if len(np.unique(ys)) > 1:
                aucs.append(roc_auc_score(ys, ps)); aps.append(average_precision_score(ys, ps))
        results[name] = {"validate_n": len(yy), "validate_positives": int(yy.sum()), "auroc": float(roc_auc_score(yy, pred)), "auprc": float(average_precision_score(yy, pred)), "auroc_ci_half_width": float((np.percentile(aucs, 97.5) - np.percentile(aucs, 2.5)) / 2), "auprc_ci_half_width": float((np.percentile(aps, 97.5) - np.percentile(aps, 2.5)) / 2)}
    return results


def cpu_feasibility(base: Path, selected: pd.DataFrame) -> dict:
    paths = [base / "cxr_images" / str(p).replace("/", "\\") for p in selected.sample(50, random_state=SEED).jpeg_relative_path] if "jpeg_relative_path" in selected else []
    if not paths:
        manifest = pd.read_csv(base / "cohort/cxr_download_manifest.csv", dtype="string")
        paths = [base / "cxr_images" / str(p).replace("/", "\\") for p in manifest.sample(50, random_state=SEED).jpeg_relative_path]
    model = densenet121(weights=None).eval()
    results = {"device": "cpu", "images": 50, "model": "DenseNet121 weights=None, eval mode", "timings": {}}
    with torch.inference_mode():
        for size in (224, 320):
            batch = torch.stack([torch.from_numpy(np.asarray(Image.open(p).convert("RGB").resize((size, size)), dtype=np.float32).transpose(2, 0, 1) / 255.0) for p in paths])
            _ = model(batch[:2])
            start = time.perf_counter(); _ = model(batch); elapsed = time.perf_counter() - start
            results["timings"][str(size)] = {"seconds_for_50": elapsed, "seconds_per_image": elapsed / 50, "extrapolated_hours_for_3285": elapsed * (3285 / 50) / 3600}
    results["proposal"] = "Decode JPEG, convert to RGB 3-channel, resize with aspect-ratio preservation and pad to a fixed square canvas; use training-only normalization and no validation/test augmentation. Benchmark batch size separately on CPU."
    return results


def main() -> None:
    base = Path(__file__).resolve().parents[1]; out = base / "cohort/readiness_audit/v3"; out.mkdir(parents=True, exist_ok=True)
    cohort = pd.read_csv(base / "cohort/pe_cohort.csv", dtype={"note_id": "string", "subject_id": "Int64", "hadm_id": "Int64", "pe_label": "Int64"}); cohort["index_time"] = cohort.ctpa_time.map(parse_ctpa)
    features = pd.read_csv(base / "cohort/ehr_features.csv", low_memory=False)
    selected = pd.read_csv(base / "cohort/pe_cxr_final_selection.csv", dtype={"note_id": "string", "subject_id": "Int64", "pe_label": "Int64", "selected_dicom_id": "string", "selected_view_position": "string", "cxr_split": "string"})
    keyed = {"feature_rows": len(features), "unique_feature_note_id": int(features.note_id.nunique()), "cohort_rows": len(cohort), "cohort_unique_note_id": int(cohort.note_id.nunique()), "join_missing_features": int(cohort.note_id.isin(features.note_id).eq(False).sum()), "join_missing_cohort": int(features.note_id.isin(cohort.note_id).eq(False).sum()), "row_order_note_id_equal": bool(features.note_id.astype(str).equals(cohort.note_id.astype(str)))}
    alignment = independent_alignment(base, features, cohort)
    coverage_result = coverage(features)
    cv = folds_and_bootstrap(selected, out)
    baselines = diagnostic_baselines(selected, out)
    cpu = cpu_feasibility(base, selected)
    enrichment_names = ["labevents.csv.gz", "d_labitems.csv.gz", "diagnoses_icd.csv.gz", "d_icd_diagnoses.csv.gz", "admissions.csv.gz", "procedures_icd.csv.gz"]
    enrichment = [{"table": name, "path": str(base / "mimic-iv-3.1" / name), "available": (base / "mimic-iv-3.1" / name).is_file(), "bytes": (base / "mimic-iv-3.1" / name).stat().st_size if (base / "mimic-iv-3.1" / name).is_file() else None} for name in enrichment_names]
    sensitive = features.groupby("pe_label").chief_complaint_excluded_sensitive.agg(["count", "sum", "mean"]).to_dict("index")
    metrics = {"generated": datetime.now().isoformat(timespec="seconds"), "keyed_join": keyed, "independent_alignment": alignment, "coverage": coverage_result, "sensitive_complaint": {"terms": SENSITIVE_TERMS, "counts_by_label": sensitive, "includes_pe_dvt_cta_ddimer_terms": {"PE": True, "DVT": True, "CT": False, "D-dimer": False}, "proposed_handling": "Drop chief_complaint_excluded_sensitive and treat excluded complaints as ordinary unknown: category indicators null/imputed under the same unknown policy, with no exclusion indicator."}, "enrichment": enrichment, "cv": cv, "diagnostic_baselines": baselines, "cpu": cpu, "packages": {n: pkg(n) for n in ["numpy", "pandas", "Pillow", "scikit-learn", "torch", "torchvision", "timm"]}}
    (out / "v3_metrics.json").write_text(json.dumps(json_safe(metrics), indent=2), encoding="utf-8")
    report = ["# CHTR Readiness Audit v3", "", f"Generated {metrics['generated']}. Diagnostic baselines/canaries only; no production model was trained.", "", "## A. Feature-Label Alignment", json.dumps(json_safe(keyed), indent=2), json.dumps(json_safe(alignment), indent=2), "Every comparison was joined by note_id. The `row_order_note_id_equal` value is reported diagnostically and is not used for alignment.", "", "## B. Coverage", json.dumps(json_safe(coverage_result), indent=2), "", "## C. Sensitive-Complaint Flag", "Exact existing rule terms: " + ", ".join(f"`{x}`" for x in SENSITIVE_TERMS) + ". Matching uses normalized lowercase ASCII and whole-word/phrase matching. The rule includes PE/DVT terms, but not CT or D-dimer terms.", json.dumps(json_safe(metrics["sensitive_complaint"]), indent=2), "Proposed handling: remove the exclusion indicator and make excluded complaints indistinguishable from ordinary unknown complaints; do not apply in this audit.", "", "## D. EHR Enrichment Feasibility", json.dumps(json_safe(enrichment), indent=2), "BigQuery access could avoid full local downloads if it exposes the required MIMIC-IV tables and timestamp fields under the approved data-use environment. Proposed timing: labs require storetime < index_time within a predeclared lookback; diagnoses only from prior admissions with dischtime < index_time; never current-admission or ED-discharge diagnoses.", "Candidate features: D-dimer, troponin, NT-proBNP, lactate, creatinine, WBC, hemoglobin, platelets, blood gases, prior VTE, cancer, heart failure, COPD/asthma, CKD, prior CTPA count, and recent surgery. Verify itemids in d_labitems. Current-admission labs, ED-workup labs, CTPA procedure/order codes, discharge diagnoses, and post-index treatment can leak and require exclusion or strict historical restriction.", "", "## E. Evaluation Plan", json.dumps(json_safe(cv), indent=2), "Fold assignments are saved in `cxr_5x_repeated_grouped_folds.csv`; each fold is subject-grouped and stratified.", "", "## F. Diagnostic Floor Baselines", json.dumps(json_safe(baselines), indent=2), "These are diagnostic floors on the frozen train/validate split, not production benchmarks.", "", "## G. CPU Feasibility", json.dumps(json_safe(cpu), indent=2), "", "## Conclusion", "This audit reports alignment, coverage, feasibility, evaluation uncertainty, diagnostic floors, and CPU timing. It intentionally makes no GO/NO-GO decision."]
    (out / "readiness_report_v3.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(out / "readiness_report_v3.md")


if __name__ == "__main__":
    main()
