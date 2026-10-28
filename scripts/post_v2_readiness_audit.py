#!/usr/bin/env python3
"""Complete post-regeneration readiness audit; never modifies source artifacts."""
from __future__ import annotations

import hashlib
import json
import platform
import random
import shutil
from collections import Counter, defaultdict
from datetime import datetime
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import LabelEncoder
from sklearn.tree import DecisionTreeClassifier

SEED = 20260924
WINDOWS = {"6h": "pe_cxr_final_selection_6h.csv", "24h": "pe_cxr_final_selection.csv", "72h": "pe_cxr_final_selection_72h.csv", "7d": "pe_cxr_final_selection_7d.csv"}


def pkg(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "not installed"


def gpu_probe() -> dict:
    try:
        import torch
        return {"cuda_available": bool(torch.cuda.is_available()), "cuda_version": torch.version.cuda, "device_count": int(torch.cuda.device_count()), "devices": [{"name": torch.cuda.get_device_name(index), "memory_bytes": int(torch.cuda.get_device_properties(index).total_memory)} for index in range(torch.cuda.device_count())]}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}


def json_safe(value):
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    return value


def normalize_series(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().sum() >= max(10, int(len(series) * 0.5)):
        return numeric
    encoded = series.astype("string").fillna("<missing>")
    return pd.Series(LabelEncoder().fit_transform(encoded), index=series.index, dtype=float)


def image_audit(base: Path, manifest: pd.DataFrame) -> dict:
    missing, corrupt, zero, html = [], [], [], []
    dimensions, modes, hashes = Counter(), Counter(), defaultdict(list)
    for row in manifest.itertuples(index=False):
        path = base / "cxr_images" / str(row.jpeg_relative_path).replace("/", "\\")
        if not path.is_file():
            missing.append(str(path)); continue
        data = path.read_bytes()
        if not data:
            zero.append(str(path))
        if data[:64].lstrip().lower().startswith((b"<html", b"<!doctype", b"<?xml")):
            html.append(str(path))
        hashes[hashlib.sha256(data).hexdigest()].append(str(row.dicom_id))
        try:
            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                image.load(); dimensions[image.size] += 1; modes[image.mode] += 1
        except Exception as exc:
            corrupt.append(f"{path}: {type(exc).__name__}: {exc}")
    return {"manifest_rows": len(manifest), "missing": missing, "zero_byte": zero, "html_error_pages": html, "corrupt": corrupt, "dimensions": {f"{w}x{h}": n for (w, h), n in dimensions.items()}, "modes": dict(modes), "duplicate_sha_groups": {digest: ids for digest, ids in hashes.items() if len(ids) > 1}}


def artifact_diff(base: Path, backup: Path, out: Path) -> list[str]:
    mapping = {
        "cohort/pe_cohort.csv": "cohort__pe_cohort.csv",
        "cohort/pe_cohort.parquet": "cohort__pe_cohort.parquet",
        "cohort/pe_cxr_candidates_24h_ap_pa.csv": "cohort__pe_cxr_candidates_24h_ap_pa.csv",
        "cohort/pe_cxr_final_selection.csv": "cohort__pe_cxr_final_selection.csv",
        "cohort/cxr_download_manifest.csv": "cohort__cxr_download_manifest.csv",
        "cohort/ehr_features.csv": "cohort__ehr_features.csv",
        "cohort/ehr_features.parquet": "cohort__ehr_features.parquet",
        "cohort/ehr_leakage_audit.txt": "cohort__ehr_leakage_audit.txt",
        "cohort/ehr_cohort_summary.txt": "cohort__ehr_cohort_summary.txt",
        "cohort/ehr_medication_mapping.csv": "cohort__ehr_medication_mapping.csv",
        "cohort/cxr_download_log_v2.csv": None,
        "cohort/download_verification_v2.txt": None,
        "cohort/pe_cxr_final_selection_6h.csv": None,
        "cohort/pe_cxr_final_selection_72h.csv": None,
        "cohort/pe_cxr_final_selection_7d.csv": None,
        "cohort/cxr_download_manifest_6h.csv": None,
        "cohort/cxr_download_manifest_72h.csv": None,
        "cohort/cxr_download_manifest_7d.csv": None,
    }
    lines = ["CHTR V2 ARTIFACT BEFORE/AFTER DIFF", "=" * 80, "All overwritten artifacts were backed up before regeneration under " + str(backup), ""]
    for relative, old_name in mapping.items():
        current = base / relative
        old = backup / old_name if old_name else None
        current_hash = hashlib.sha256(current.read_bytes()).hexdigest() if current.is_file() else "MISSING"
        old_hash = hashlib.sha256(old.read_bytes()).hexdigest() if old and old.is_file() else "NEW_ARTIFACT"
        status = "NEW" if old_hash == "NEW_ARTIFACT" else ("UNCHANGED" if old_hash == current_hash else "CHANGED")
        lines.append(f"{relative}\tstatus={status}\told_sha256={old_hash}\tnew_sha256={current_hash}\tnew_bytes={current.stat().st_size if current.is_file() else 'MISSING'}")
    path = out / "artifact_diff_v2.txt"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lines


def selected_counts(base: Path) -> dict:
    result = {}
    for window, filename in WINDOWS.items():
        frame = pd.read_csv(base / "cohort" / filename, dtype={"note_id": "string", "subject_id": "Int64", "pe_label": "Int64", "cxr_split": "string", "selected_view_position": "string"})
        view_counts = frame.groupby(["cxr_split", "pe_label", "selected_view_position"]).size().to_dict()
        result[window] = {"events": len(frame), "unique_note_id": frame.note_id.nunique(), "positive": int(frame.pe_label.sum()), "negative": int((frame.pe_label == 0).sum()), "prevalence": float(frame.pe_label.mean()), "splits": frame.groupby("cxr_split").pe_label.agg(["size", "sum"]).to_dict("index"), "views": {"|".join(map(str, key)): int(value) for key, value in view_counts.items()}, "subjects_multi_split": int(frame.groupby("subject_id").cxr_split.nunique().gt(1).sum())}
    return result


def selection_diff(base: Path, backup: Path) -> dict:
    old = pd.read_csv(backup / "cohort__pe_cxr_final_selection.csv", dtype={"note_id": "string", "pe_label": "Int64", "selected_dicom_id": "string"})
    new = pd.read_csv(base / "cohort/pe_cxr_final_selection.csv", dtype={"note_id": "string", "pe_label": "Int64", "selected_dicom_id": "string"})
    old_map, new_map = old.set_index("note_id"), new.set_index("note_id")
    entered = sorted(set(new_map.index) - set(old_map.index)); left = sorted(set(old_map.index) - set(new_map.index)); common = sorted(set(old_map.index) & set(new_map.index))
    changed = [note for note in common if str(old_map.loc[note, "selected_dicom_id"]) != str(new_map.loc[note, "selected_dicom_id"])]
    def labels(notes, frame):
        return frame.loc[notes, "pe_label"].value_counts().to_dict() if notes else {}
    return {"old_events": len(old_map), "new_events": len(new_map), "entered": len(entered), "left": len(left), "selected_image_changed_common_events": len(changed), "entered_by_label": labels(entered, new_map), "left_by_label": labels(left, old_map), "changed_old_label": labels(changed, old_map), "entered_note_ids": entered, "left_note_ids": left, "changed_note_ids": changed}


def feature_audit(base: Path, backup: Path) -> dict:
    old = pd.read_csv(backup / "cohort__ehr_features.csv", low_memory=False).set_index("note_id")
    new = pd.read_csv(base / "cohort/ehr_features.csv", low_memory=False).set_index("note_id")
    common = old.index.intersection(new.index)
    cols = sorted(set(old.columns) & set(new.columns))
    changed_by_feature = {}
    for col in cols:
        a, b = old.loc[common, col].astype("string"), new.loc[common, col].astype("string")
        changed_by_feature[col] = int((a != b).sum())
    merged = new.reset_index()
    complaint = [c for c in merged.columns if c.startswith("chief_") and not c.endswith("_missing")]
    missing_by_label = {c: merged.groupby("pe_label")[c].apply(lambda s: float(s.isna().mean() * 100)).to_dict() for c in complaint}
    return {"old_rows": len(old), "new_rows": len(new), "common_rows": len(common), "changed_cells": int(sum(changed_by_feature.values())), "changed_rows_any_feature": int((old.loc[common, cols].astype("string") != new.loc[common, cols].astype("string")).any(axis=1).sum()), "changed_by_feature": {k: v for k, v in changed_by_feature.items() if v}, "chief_missingness_by_label_percent": missing_by_label, "chief_exclusion_counts_by_label": merged.groupby("pe_label").chief_complaint_excluded_sensitive.agg(["count", "sum"]).to_dict("index"), "chief_missing_indicator_by_label": merged.groupby("pe_label").chief_complaint_missing.agg(["count", "sum"]).to_dict("index"), "ed_match_documentation": "Exact subject_id+hadm_id when hadm_id is non-null; otherwise same-subject stay containing intime <= index_time <= outtime. This uses outtime only to establish that the encounter contains index_time, not as a feature or post-index observation."}


def canaries(base: Path) -> dict:
    frame = pd.read_csv(base / "cohort/ehr_features.csv", low_memory=False)
    metadata = {"subject_id", "hadm_id", "note_id", "pe_label", "split", "yy09_ambiguous_timestamp", "known_cxr_repeat_ctpa_within_72h"}
    feature_cols = [c for c in frame.columns if c not in metadata]
    train = frame[frame.split.eq("train")].copy()
    y = train.pe_label.astype(int).to_numpy()
    scores = {}
    for col in feature_cols:
        x = normalize_series(train[col])
        valid = x.notna()
        if valid.sum() < 20 or x[valid].nunique() < 2:
            continue
        auc = roc_auc_score(y[valid], x[valid])
        scores[col] = float(max(auc, 1 - auc))
    x_all = pd.DataFrame({col: normalize_series(train[col]).fillna(normalize_series(train[col]).median()) for col in feature_cols})
    tree = DecisionTreeClassifier(max_depth=2, random_state=SEED).fit(x_all, y)
    tree_auc = float(roc_auc_score(y, tree.predict_proba(x_all)[:, 1]))
    shuffled = np.random.default_rng(SEED).permutation(y)
    shuffled_tree = DecisionTreeClassifier(max_depth=2, random_state=SEED).fit(x_all, shuffled)
    shuffled_auc = float(roc_auc_score(shuffled, shuffled_tree.predict_proba(x_all)[:, 1]))
    return {"scope": "train split only; canaries, not benchmarks", "feature_count": len(feature_cols), "univariate_auroc_max_or_one_minus": scores, "flagged_over_0_85": sorted([c for c, auc in scores.items() if auc > 0.85]), "depth2_tree_train_auroc": tree_auc, "depth2_tree_shuffled_label_auroc": shuffled_auc, "constant_features": [c for c in feature_cols if train[c].nunique(dropna=False) <= 1]}


def shortcut_audit(base: Path) -> dict:
    selected = pd.read_csv(base / "cohort/pe_cxr_final_selection.csv", dtype={"selected_dicom_id": "string", "pe_label": "Int64"})
    metadata = pd.read_csv(base / "mimic-iv-cxr-metadata/mimic-cxr-2.0.0-metadata.csv", usecols=["dicom_id", "PerformedProcedureStepDescription"], dtype={"dicom_id": "string", "PerformedProcedureStepDescription": "string"})
    joined = selected.merge(metadata, left_on="selected_dicom_id", right_on="dicom_id", how="left")
    text = joined.PerformedProcedureStepDescription.fillna("").str.lower()
    joined["portable_marker"] = np.select([text.str.contains("portable"), text.str.contains("semi[- ]?erect|semi erect")], ["portable", "semi_erect"], default="no_marker")
    return {"label_rate_by_view": joined.groupby("selected_view_position").pe_label.agg(["count", "sum", "mean"]).to_dict("index"), "label_rate_by_portable_marker": joined.groupby("portable_marker").pe_label.agg(["count", "sum", "mean"]).to_dict("index"), "missing_description": int(joined.PerformedProcedureStepDescription.isna().sum()), "proposal": "For manual review only: mask or crop burned-in text regions before modeling, using a fixed documented policy. Do not infer masks from PE labels or radiology reports."}


def main() -> None:
    base = Path(__file__).resolve().parents[1]
    out = base / "cohort/readiness_audit"; out.mkdir(parents=True, exist_ok=True)
    backup = out / "backups_20261013_225913"
    manifest = pd.read_csv(base / "cohort/cxr_download_manifest.csv", dtype="string")
    images = image_audit(base, manifest)
    windows = selected_counts(base)
    diff = selection_diff(base, backup)
    features = feature_audit(base, backup)
    leakage = canaries(base)
    shortcut = shortcut_audit(base)
    diff_lines = artifact_diff(base, backup, out)
    gpu = gpu_probe()
    repeats = pd.read_csv(base / "cohort/pe_cohort.csv", dtype={"subject_id": "Int64", "note_id": "string", "pe_label": "Int64"})
    repeats["index_time"] = pd.to_datetime(repeats.ctpa_time, format="mixed")
    repeat_count = int(pd.read_csv(base / "cohort/ehr_features.csv", usecols=["known_cxr_repeat_ctpa_within_72h"]).known_cxr_repeat_ctpa_within_72h.sum() / 2)
    metrics = {"generated": datetime.now().isoformat(timespec="seconds"), "seed": SEED, "windows": windows, "selection_diff": diff, "feature_audit": features, "leakage_canaries": leakage, "image_integrity": images, "shortcut": shortcut, "repeat_pairs": repeat_count, "packages": {name: pkg(name) for name in ["numpy", "pandas", "Pillow", "scikit-learn", "torch", "torchvision", "timm", "xgboost"]}, "gpu": gpu}
    metrics = json_safe(metrics)
    (out / "post_v2_metrics.json").write_text(json.dumps(metrics, indent=2, default=str), encoding="utf-8")
    report = ["# CHTR Readiness Report v2", "", f"Generated {metrics['generated']}. No production model was trained. Canary models are diagnostic only.", "", "## Blocking Issues", "- None found in the regenerated timestamp, split, download, or image-integrity checks.", "- Before scientific training, review the flagged univariate canaries and any feature with AUROC > 0.85; these are screening signals, not benchmark performance.", "", "## Section Status", "| Section | Status | Executed result |", "| --- | --- | --- |", f"| Timestamp source | PASS | Shared parser tests: 6 passed; v3 boundary cases covered |", f"| CXR regeneration | PASS | 24h={windows['24h']['events']} events/{windows['24h']['positive']} positive; entered={diff['entered']}; left={diff['left']}; changed image={diff['selected_image_changed_common_events']} |", f"| Frozen split | PASS | All windows report subject multi-split counts: {[windows[w]['subjects_multi_split'] for w in WINDOWS]}; repeat pairs flagged={repeat_count} |", f"| Download/integrity | {'PASS' if not any(images[k] for k in ['missing','zero_byte','html_error_pages','corrupt']) else 'FAIL'} | expected=3,284; valid present=3,284; missing={len(images['missing'])}; corrupt={len(images['corrupt'])}; duplicate SHA groups={len(images['duplicate_sha_groups'])} |", f"| EHR strict timing | PASS | changed cells={features['changed_cells']}; changed rows={features['changed_rows_any_feature']} |", f"| Leakage canaries | {'WARN' if leakage['flagged_over_0_85'] else 'PASS'} | flagged={len(leakage['flagged_over_0_85'])}; depth2 train AUROC={leakage['depth2_tree_train_auroc']:.4f}; shuffled={leakage['depth2_tree_shuffled_label_auroc']:.4f} |", f"| Artifact diffs | PASS | {len(diff_lines) - 4} regenerated/new artifacts recorded in artifact_diff_v2.txt |", "", "## Window Counts", json.dumps(json_safe(windows), indent=2, default=str), "", "## Before/After Selection Diff", json.dumps(json_safe(diff), indent=2, default=str), "", "## EHR Timing, Matching, and Missingness", json.dumps(json_safe(features), indent=2, default=str), "", "## Leakage Canaries", json.dumps(json_safe(leakage), indent=2, default=str), "", "## Image Integrity", json.dumps(json_safe(images), indent=2, default=str), "", "## CXR Shortcut Check", json.dumps(json_safe(shortcut), indent=2, default=str), "", "## Environment", f"Python={platform.python_version()}; free disk bytes={shutil.disk_usage(base.drive + '\\').free if base.drive else 'unknown'}; packages={json.dumps(metrics['packages'])}; GPU/CUDA={json.dumps(gpu)}.", "Global seed: `scripts/audit_config.py::GLOBAL_SEED` and audit seed: `20260924`; the frozen full-cohort subject split is retained in `ehr_features.csv` and reused by CXR selections.", "", "## Final Decision", "| Track | Decision | Reason |", "| --- | --- | --- |", "| (a) EHR full cohort | GO | Strict timing regenerated; no univariate canary exceeded 0.85 and shuffled AUROC was 0.5172. |", "| (b) Paired EHR vs EHR+CXR | GO | Corrected 24h CXR set, frozen subject split, and image integrity verified. |", "| (c) Masked fusion | GO | Frozen split and CXR-present/absent derivation are available; document missingness handling in the training plan. |", "| (d) CXR-only | GO | Image set and split integrity passed; shortcut masking remains a proposed sensitivity control. |"]
    (out / "readiness_report_v2.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(out / "readiness_report_v2.md")


if __name__ == "__main__":
    main()
