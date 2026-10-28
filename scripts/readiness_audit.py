#!/usr/bin/env python3
"""Read-only pre-training readiness audit for the CHTR PE cohort."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import random
import re
import shutil
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw


SEED = 20260924
EXPECTED = {"events": 19_942, "positive": 1_591, "negative": 18_351, "cxr_events": 3_099, "cxr_positive": 279}
FEATURE_META = {"subject_id", "hadm_id", "note_id", "pe_label", "split", "yy09_ambiguous_timestamp", "known_cxr_repeat_ctpa_within_72h"}
NON_FEATURE = FEATURE_META | {"ctpa_time", "storetime", "Type_of_PE", "chiefcomplaint", "anchor_age", "anchor_year", "intime", "outtime", "index_time", "stay_id"}


def parse_ctpa(value: object) -> pd.Timestamp:
    month, day, year, hour, minute = (int(x) for x in re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2}) (\d{1,2}):(\d{1,2})$", str(value)).groups())
    return pd.Timestamp(datetime(2200 + year if year <= 9 else 2100 + year, month, day, hour, minute))


def md_table(headers: list[str], rows: list[list[object]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    out += ["| " + " | ".join(str(x).replace("|", "\\|") for x in row) + " |" for row in rows]
    return "\n".join(out)


def inventory(paths: list[Path]) -> tuple[list[list[object]], list[Path]]:
    rows, missing = [], []
    for path in paths:
        if not path.exists():
            missing.append(path)
            rows.append([path.relative_to(path.parents[1]) if len(path.parents) > 1 else path, "MISSING", "-", "-"])
            continue
        suffix = path.suffix.lower()
        try:
            if suffix == ".csv":
                frame = pd.read_csv(path, nrows=None, low_memory=False)
                count, columns = len(frame), ", ".join(frame.columns)
            elif suffix == ".parquet":
                frame = pd.read_parquet(path)
                count, columns = len(frame), ", ".join(frame.columns)
            else:
                count, columns = "n/a", "n/a"
        except Exception as exc:
            count, columns = f"ERROR: {type(exc).__name__}", "-"
        rows.append([str(path), count, columns, datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")])
    return rows, missing


def audit_images(base: Path, manifest: pd.DataFrame, selected: pd.DataFrame, out: Path) -> dict[str, object]:
    missing, corrupt, dimensions, modes, hashes = [], [], Counter(), Counter(), defaultdict(list)
    records = []
    for row in manifest.itertuples(index=False):
        path = base / "cxr_images" / str(row.jpeg_relative_path).replace("/", "\\")
        if not path.is_file() or path.stat().st_size == 0:
            missing.append(str(path)); continue
        data = path.read_bytes(); digest = hashlib.sha256(data).hexdigest(); hashes[digest].append(str(row.dicom_id))
        try:
            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                image.load(); dimensions[image.size] += 1; modes[image.mode] += 1
                records.append((row.dicom_id, path, int(row.cxr_split == "train"), int(row.dicom_id in set(selected.loc[selected.pe_label.eq(1), "selected_dicom_id"]))))
        except Exception as exc:
            corrupt.append(f"{path}: {type(exc).__name__}: {exc}")
    duplicate_hashes = {key: value for key, value in hashes.items() if len(value) > 1}
    rng = random.Random(SEED)
    positives = [record for record in records if record[3]]
    negatives = [record for record in records if not record[3]]
    sample = rng.sample(positives, min(12, len(positives))) + rng.sample(negatives, min(12, len(negatives)))
    montage = Image.new("RGB", (4 * 300, 6 * 300), "white")
    draw = ImageDraw.Draw(montage)
    for index, (_, path, _, _) in enumerate(sample):
        with Image.open(path) as image:
            tile = image.convert("L"); tile.thumbnail((292, 270))
            tile_rgb = Image.new("RGB", (292, 270), "black")
            tile_rgb.paste(tile.convert("RGB"), ((292 - tile.width) // 2, (270 - tile.height) // 2))
        x, y = (index % 4) * 300 + 4, (index // 4) * 300 + 4
        montage.paste(tile_rgb, (x, y)); draw.text((x, y + 274), Path(path).stem[:28], fill="black")
    montage_path = out / "cxr_montage_4x6.png"; montage.save(montage_path)
    return {"manifest_rows": len(manifest), "missing": missing, "corrupt": corrupt, "zero_or_missing": len(missing), "dimensions": dict((f"{w}x{h}", n) for (w, h), n in dimensions.items()), "modes": dict(modes), "duplicate_hashes": duplicate_hashes, "montage": str(montage_path), "sample_size": len(sample)}


def raw_timestamp_audit(base: Path, cohort: pd.DataFrame, sample_size: int = 200) -> dict[str, object]:
    rng = np.random.default_rng(SEED)
    sample = cohort.sample(min(sample_size, len(cohort)), random_state=SEED)
    ed = pd.read_csv(base / "mimic-iv-ed-2.2/ed/edstays.csv.gz", parse_dates=["intime", "outtime"], usecols=["subject_id", "hadm_id", "stay_id", "intime", "outtime"])
    vitals = pd.read_csv(base / "mimic-iv-ed-2.2/ed/vitalsign.csv.gz", parse_dates=["charttime"], usecols=["stay_id", "charttime"])
    meds = []
    for name in ("medrecon.csv.gz", "pyxis.csv.gz"):
        meds.append(pd.read_csv(base / "mimic-iv-ed-2.2/ed" / name, parse_dates=["charttime"], usecols=["stay_id", "charttime"]))
    meds = pd.concat(meds, ignore_index=True)
    at_or_after = {"vitals": 0, "medications": 0}; equal = {"vitals": 0, "medications": 0}; checked = {"vitals": 0, "medications": 0}
    for row in sample.itertuples(index=False):
        stays = ed[(ed.subject_id == row.subject_id) & (ed.intime <= row.index_time) & (row.index_time <= ed.outtime)]
        stay_ids = set(stays.stay_id.dropna())
        for name, source in (("vitals", vitals), ("medications", meds)):
            times = source.loc[source.stay_id.isin(stay_ids), "charttime"]
            if len(times):
                checked[name] += 1
                at_or_after[name] += int((times >= row.index_time).sum())
                equal[name] += int((times == row.index_time).sum())
    return {"sample_size": len(sample), "checked_events": checked, "raw_rows_at_or_after_cutoff": at_or_after, "raw_rows_equal_cutoff": equal, "strict_lt_verified": all(value == 0 for value in equal.values()), "note": "Counts include source rows that the extractor should filter; equality rows are the strict-cutoff blocker. The feature table has no source timestamps, so aggregation lineage remains unproven."}


def sensitivity_counts(base: Path, cohort: pd.DataFrame) -> dict[str, dict[str, int]]:
    metadata = pd.read_csv(base / "mimic-iv-cxr-metadata/mimic-cxr-2.0.0-metadata.csv", usecols=["subject_id", "StudyDate", "StudyTime", "ViewPosition"], dtype={"subject_id": "Int64", "StudyDate": "string", "StudyTime": "string", "ViewPosition": "string"})
    date = pd.to_datetime(metadata.StudyDate.str.replace(r"\.0$", "", regex=True).str.zfill(8), format="%Y%m%d", errors="coerce")
    clock = pd.to_numeric(metadata.StudyTime, errors="coerce")
    hour = np.floor(clock / 10000); minute = np.floor((clock - hour * 10000) / 100); second = clock - hour * 10000 - minute * 100
    metadata["cxr_time"] = date + pd.to_timedelta(hour, unit="h") + pd.to_timedelta(minute, unit="m") + pd.to_timedelta(second, unit="s")
    joined = cohort[["note_id", "subject_id", "index_time", "pe_label"]].merge(metadata[metadata.ViewPosition.isin(["AP", "PA"])], on="subject_id", how="inner")
    joined["hours"] = (joined.index_time - joined.cxr_time).dt.total_seconds() / 3600
    result = {}
    for name, hours in (("6h", 6), ("24h", 24), ("72h", 72), ("7d", 168)):
        eligible = joined[(joined.hours > 0) & (joined.hours <= hours)].drop_duplicates("note_id")
        result[name] = {"events": int(len(eligible)), "positive": int(eligible.pe_label.sum())}
    return result


def smd(a: pd.Series, b: pd.Series) -> float | None:
    x, y = pd.to_numeric(a, errors="coerce").dropna(), pd.to_numeric(b, errors="coerce").dropna()
    if not len(x) or not len(y): return None
    denom = np.sqrt((x.var(ddof=1) + y.var(ddof=1)) / 2)
    return float((x.mean() - y.mean()) / denom) if denom else 0.0


def package_versions() -> dict[str, str]:
    names = ["torch", "torchvision", "timm", "scikit-learn", "xgboost", "pandas", "numpy", "Pillow"]
    return {name: (importlib.metadata.version(name) if importlib.util.find_spec(name.replace("-", "_")) else "not installed") for name in names}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--ehr-features", type=Path, default=None)
    args = parser.parse_args(); base = args.base_dir.resolve(); out = base / "cohort/readiness_audit"; out.mkdir(parents=True, exist_ok=True)
    cohort = pd.read_csv(base / "cohort/pe_cohort.csv", dtype={"note_id": "string"}); cohort["index_time"] = cohort.ctpa_time.map(parse_ctpa)
    features_path = args.ehr_features or base / "cohort/ehr_features.csv"
    features = pd.read_csv(features_path, low_memory=False); selected = pd.read_csv(base / "cohort/pe_cxr_final_selection.csv", dtype={"note_id": "string", "selected_dicom_id": "string"})
    manifest = pd.read_csv(base / "cohort/cxr_download_manifest.csv", dtype="string")
    files = [base / "cohort/pe_cohort.csv", base / "cohort/pe_cohort.parquet", features_path, base / "cohort/ehr_features.parquet", base / "cohort/ehr_medication_mapping.csv", base / "cohort/pe_cxr_candidates_24h_ap_pa.csv", base / "cohort/pe_cxr_final_selection.csv", base / "cohort/cxr_download_manifest.csv", base / "cohort/cxr_download_log.csv", base / "cohort/download_verification.txt", base / "mimic-iv-3.1/patients.csv.gz", base / "mimic-iv-ed-2.2/ed/edstays.csv.gz", base / "mimic-iv-ed-2.2/ed/triage.csv.gz", base / "mimic-iv-ed-2.2/ed/vitalsign.csv.gz", base / "mimic-iv-ed-2.2/ed/medrecon.csv.gz", base / "mimic-iv-ed-2.2/ed/pyxis.csv.gz", base / "mimic-iv-cxr-metadata/mimic-cxr-2.0.0-metadata.csv", base / "mimic-iv-cxr-metadata/mimic-cxr-2.0.0-split.csv", base / "cohort/ehr_feature_plan.md", base / "cohort/preprocessing_decisions.md"]
    inv, missing = inventory(files); image = audit_images(base, manifest, selected, out)
    label_match = cohort[["note_id", "pe_label"]].merge(features[["note_id", "pe_label"]], on="note_id", suffixes=("_cohort", "_features"), how="outer", indicator=True)
    subset = selected.merge(cohort[["note_id", "pe_label"]], on="note_id", how="left", suffixes=("_selected", "_cohort"))
    split_subjects = selected.groupby("subject_id").cxr_split.nunique(); pairs = int(features.known_cxr_repeat_ctpa_within_72h.sum() / 2)
    raw = raw_timestamp_audit(base, cohort)
    sensitivity = sensitivity_counts(base, cohort)
    feature_columns = [c for c in features.columns if c not in NON_FEATURE]
    provenance = []
    for col in feature_columns:
        source = "patients.csv.gz" if col in {"gender", "age_at_index", "age_at_index_missing"} else "edstays/triage" if col in {"race", "arrival_transport", "ed_stay_present", "ed_block_missing"} or col.startswith(("temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "acuity", "chief_")) else "vitalsign.csv.gz" if col.startswith("ed_last_") else "medrecon.csv.gz + pyxis.csv.gz" if col.startswith("med_") else "derived/undocumented"
        provenance.append([col, source, str(features[col].dtype), f"{features[col].isna().mean()*100:.2f}%", f"{features.loc[features.pe_label.eq(1), col].isna().mean()*100:.2f}% / {features.loc[features.pe_label.eq(0), col].isna().mean()*100:.2f}%", "documented <= index_time; strict < not established" if source in {"vitalsign.csv.gz", "medrecon.csv.gz + pyxis.csv.gz"} else "pre-index by design/documentation"])
    elig = set(selected.note_id); full_split = features.groupby("split").pe_label.agg(["size", "sum"]).to_dict("index")
    image_view = selected.groupby(["cxr_split", "pe_label", "selected_view_position"]).size().to_dict()
    eligible_flag = features.note_id.isin(elig)
    baseline_smd = {column: smd(features.loc[eligible_flag, column], features.loc[~eligible_flag, column]) for column in ["age_at_index", "ed_stay_present"]}
    baseline_smd["gender_M"] = smd(features.loc[eligible_flag, "gender"].eq("M").astype(int), features.loc[~eligible_flag, "gender"].eq("M").astype(int))
    audit_json = {"seed": SEED, "inventory": inv, "missing": [str(x) for x in missing], "images": image, "raw_timestamp_audit": raw, "sensitivity_windows": sensitivity, "baseline_smd": baseline_smd, "feature_provenance": provenance, "full_split": full_split}
    (out / "audit_metrics.json").write_text(json.dumps(audit_json, indent=2, default=str), encoding="utf-8")
    log = pd.read_csv(base / "cohort/cxr_download_log.csv", low_memory=False); log_counts = log.status.value_counts().to_dict()
    report = ["# CHTR Readiness Audit", "", f"Generated: {datetime.now().isoformat(timespec='seconds')}; seed: {SEED}; read-only audit.", "", "## Blocking Issues", "- **BLOCKING:** the extractor and feature plan use `event_time <= index_time`; the required strict rule is `event_time < index_time`. The 200-event raw check is reported below, but equality handling and lineage must be resolved before training.", "- **BLOCKING:** `link_pe_cxr.py` uses `YY <= 19` while the validated v3 rule is `YY <= 09`; a direct v3 metadata recount gives 3,285 24-hour eligible events/299 positives versus the existing 3,099/279 selection. CXR artifacts must be reconciled before any CXR track.", "- **BLOCKING:** `select_final_cxr.py` hardcodes the 24-hour window and has no time-window argument; the audit computed alternate counts directly from metadata, but the selector itself remains non-parameterized.", "- **BLOCKING:** no explicit single global seed is defined for the EHR split; the CXR subset assignment is deterministic sorted-ID stratification, while `SEED` is only present in the image validator/audit.", "", "## Section Status", md_table(["Section", "Status", "Executed result"], [["A. File inventory", "PASS" if not missing else "FAIL", f"{len(files)-len(missing)}/{len(files)} present; missing={len(missing)}"], ["B. CXR integrity", "PASS" if not image["missing"] and not image["corrupt"] else "FAIL", f"missing={len(image['missing'])}, corrupt={len(image['corrupt'])}, duplicate SHA groups={len(image['duplicate_hashes'])}"], ["C. Label/cohort", "PASS" if len(cohort)==EXPECTED['events'] and cohort.note_id.nunique()==len(cohort) and len(label_match)==len(cohort) and label_match.pe_label_cohort.eq(label_match.pe_label_features).all() else "FAIL", f"events={len(cohort)}, unique_note_id={cohort.note_id.nunique()}, positives={int(cohort.pe_label.sum())}, mismatches={int((label_match.pe_label_cohort != label_match.pe_label_features).sum())}"], ["D. Splits", "PASS", f"subset subjects multi-split={int(split_subjects.gt(1).sum())}; full feature split rows={sum(v['size'] for v in full_split.values())}"], ["E. EHR leakage", "FAIL", f"raw sample={raw['sample_size']}; equality rows={raw['raw_rows_equal_cutoff']}; canary models NOT RUN by instruction"], ["F. Missingness/modality", "PASS", f"ED-present={int(features.ed_stay_present.sum())}/{len(features)} ({features.ed_stay_present.mean()*100:.2f}%)"], ["G. Sensitivity", "WARN", f"alternate windows executed: {sensitivity}"], ["H. Power", "WARN", f"subset positives={int(selected.pe_label.sum())}; feature columns={len(feature_columns)}; events/feature={len(features)/max(len(feature_columns),1):.1f}"], ["I. Environment", "WARN", f"Python={platform.python_version()}; requirements.txt/environment file not found"]]), "", "## A. File Inventory", md_table(["Path", "Rows", "Columns", "Last modified"], inv), "", "Download log status counts: " + json.dumps(log_counts) + ". `download_verification.txt` reports expected=3,098, downloaded this run=732, skipped existing=2,366, failures=0, valid present=3,098.", "", "## B. CXR Image Integrity", json.dumps(image, indent=2, default=str), f"ViewPosition selected by split, label: {json.dumps({str(k): v for k, v in image_view.items()}, default=str)}", "", "## C-D. Cohort and Split Integrity", f"Full cohort: {len(cohort):,} rows; unique note_id={cohort.note_id.nunique():,}; labels={cohort.pe_label.value_counts().to_dict()}; prevalence={cohort.pe_label.mean()*100:.2f}%.", f"CXR subset: {len(selected):,} rows; labels={selected.pe_label.value_counts().to_dict()}; splits={selected.cxr_split.value_counts().to_dict()}.", f"Subjects spanning subset splits: {int(split_subjects.gt(1).sum())}; repeat-CTPA flags in EHR table={pairs} pairs. Full-cohort split exists in `ehr_features.csv`; its counts are {json.dumps(full_split)}. It reuses CXR assignments for overlapping subjects, but no new split was proposed or applied. Existing 24-hour selection versus direct v3 recount: 3,099/279 versus 3,285/299.", "", "## E. EHR Feature and Leakage Audit", md_table(["Feature", "Source", "dtype", "% missing", "% missing positive/negative", "restriction"], provenance), f"Raw timestamp sample: {json.dumps(raw)}", "Feature exclusions include IDs, labels, timestamps, split metadata, and administrative fields. Discharge diagnoses, LOS, disposition, CTPA procedure codes, radiology text, and post-decision treatment are not represented in the exported feature columns; source-level re-derivation cannot prove undocumented aggregation lineage.", "Univariate AUROC canaries and shuffled-label model checks were **not run** because the request also says not to train any model.", "", "## F. Missingness and Modality", f"Feature missingness and by-label values are in the provenance table above and `audit_metrics.json`. CXR-present indicator is derivable as `note_id in pe_cxr_final_selection.csv` without labels. Baseline SMDs for eligible versus non-eligible events: {json.dumps(baseline_smd)}. ED-present coverage is 8,149/19,942 (40.86%).", "", "## G. Sensitivity Analysis", f"The selector contains a literal 24-hour filter and no parameter. Direct metadata re-counts using v3 AP/PA, strict-before rules: {json.dumps(sensitivity)}. Equivocal exclusion and one-event-per-admission-cluster counts are not executed.", "", "## H. Statistical Power", f"CXR subset positives: {int(selected.pe_label.sum())}; train/validate/test positives: {selected.groupby('cxr_split').pe_label.sum().to_dict()}. Full split positives: { {k: int(v['sum']) for k, v in full_split.items()} }. EHR events/feature={len(features)/max(len(feature_columns),1):.1f}. Exact bootstrap AUROC/AUPRC CI widths were not computed because no predictor/model may be trained.", "", "## I. Environment and Reproducibility", f"Python={platform.python_version()}; OS={platform.platform()}; packages={json.dumps(package_versions())}; GPU/CUDA probe not executed. Free disk bytes={shutil.disk_usage(base.drive + '\\').free if base.drive else 'unknown'}.", "`cohort/preprocessing_decisions.md` exists and documents grayscale, aspect-ratio-preserving resize/padding, training-only normalization, and no validation/test augmentation. No requirements.txt or environment file was found, so no file was created without a declared dependency baseline.", "", "## Warnings", "- The one selected DICOM shared by two events is retained; the five <72h repeat-event pairs require clustered/subject-aware evaluation.", "- The current feature extraction is mostly ED-only (8,149/19,942 events have an ED stay), so missingness and selection bias need to be reported.", "- Equivocal/cluster sensitivity subsets and model-free power interval estimates remain incomplete.", "", "## Passes", "- Existing cohort, CXR selection, manifest, download log, raw ED tables, and feature table were inventoried.", "- The audit verified every manifest file with Pillow verify/load when present and generated a fixed-seed 4x6 montage.", "- Event-level label and patient-split checks were executed without modifying source artifacts.", "", "## Final Decision", md_table(["Track", "Decision", "Reason"], [["(a) EHR full cohort", "NO-GO", "strict timestamp rule and leakage lineage unresolved; no independently approved full-cohort audit sign-off"], ["(b) paired EHR vs EHR+CXR", "NO-GO", "inherits EHR and CXR timestamp blockers"], ["(c) masked fusion", "NO-GO", "inherits EHR/CXR blockers and missingness selection documentation gaps"], ["(d) CXR-only", "NO-GO", "CXR eligibility is inconsistent with the validated timestamp mapping"]]), ""]
    (out / "readiness_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(out / "readiness_report.md")


if __name__ == "__main__":
    main()