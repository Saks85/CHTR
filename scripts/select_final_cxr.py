#!/usr/bin/env python3
"""Select one deterministic CXR per event using the frozen EHR subject split."""

import argparse
from pathlib import Path

import pandas as pd


def jpeg_path(subject_id: int, study_id: int, dicom_id: str) -> str:
    subject = int(subject_id)
    return f"files/p{subject // 1_000_000}/p{subject}/s{int(study_id)}/{dicom_id}.jpg"


def select_final(base: Path, window_hours: float = 24, input_path: Path | None = None, output_path: Path | None = None, manifest_path: Path | None = None, summary_path: Path | None = None) -> tuple[Path, Path, Path]:
    cohort_dir = base / "cohort"
    input_path = input_path or cohort_dir / "pe_cxr_candidates_24h_ap_pa.csv"
    output_path = output_path or cohort_dir / "pe_cxr_final_selection.csv"
    manifest_path = manifest_path or cohort_dir / "cxr_download_manifest.csv"
    summary_path = summary_path or cohort_dir / "final_cxr_selection_summary.txt"
    candidates = pd.read_csv(input_path, dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "study_id": "Int64", "dicom_id": "string", "ViewPosition": "string"})
    candidates = candidates.drop(columns=["split"], errors="ignore")
    frozen = pd.read_csv(cohort_dir / "ehr_features.csv", usecols=["subject_id", "split"], dtype={"subject_id": "Int64", "split": "string"}).drop_duplicates("subject_id")
    candidates = candidates.merge(frozen, on="subject_id", how="left", validate="many_to_one")
    if candidates["split"].isna().any():
        raise AssertionError("Frozen EHR split is missing candidate subjects")
    candidates["cxr_time_parsed"] = pd.to_datetime(candidates["cxr_time"], errors="raise")
    candidates["view_rank"] = candidates["ViewPosition"].map({"PA": 0, "AP": 1})
    if candidates["view_rank"].isna().any():
        raise AssertionError("Final selection input contains a non-AP/PA view")
    closest_time = candidates.groupby("note_id")["cxr_time_parsed"].transform("min")
    tie_size = candidates["cxr_time_parsed"].eq(closest_time).groupby(candidates["note_id"]).transform("sum")
    candidates["tie_break_applied"] = tie_size.gt(1).astype("int64")
    ordered = candidates.sort_values(["note_id", "hours_before_ctpa", "view_rank", "study_id", "dicom_id"], kind="mergesort")
    selected = ordered.drop_duplicates("note_id", keep="first").copy()
    if len(selected) != candidates["note_id"].nunique() or selected["note_id"].duplicated().any():
        raise AssertionError("Selection must contain exactly one row per candidate event")
    selected = selected[["subject_id", "hadm_id", "note_id", "pe_label", "Type_of_PE", "ctpa_time", "study_id", "dicom_id", "cxr_time", "ViewPosition", "hours_before_ctpa", "tie_break_applied", "split"]].rename(columns={"study_id": "selected_study_id", "dicom_id": "selected_dicom_id", "cxr_time": "selected_cxr_time", "ViewPosition": "selected_view_position", "split": "cxr_split"})
    selected.to_csv(output_path, index=False)
    manifest = selected.rename(columns={"selected_study_id": "study_id", "selected_dicom_id": "dicom_id", "selected_view_position": "ViewPosition"})[["subject_id", "study_id", "dicom_id", "cxr_split", "ViewPosition"]]
    metadata = pd.read_csv(base / "mimic-iv-cxr-metadata/mimic-cxr-2.0.0-metadata.csv", usecols=["dicom_id", "study_id", "subject_id", "StudyDate", "StudyTime"], dtype={"dicom_id": "string", "study_id": "Int64", "subject_id": "Int64", "StudyDate": "string", "StudyTime": "string"})
    manifest = manifest.merge(metadata, on=["subject_id", "study_id", "dicom_id"], how="left", validate="many_to_one")
    manifest["jpeg_relative_path"] = [jpeg_path(row.subject_id, row.study_id, row.dicom_id) for row in manifest.itertuples()]
    manifest[["subject_id", "study_id", "dicom_id", "cxr_split", "ViewPosition", "StudyDate", "StudyTime", "jpeg_relative_path"]].to_csv(manifest_path, index=False)
    split_counts = selected["cxr_split"].value_counts().reindex(["train", "validate", "test"], fill_value=0)
    positive_counts = selected.groupby("cxr_split")["pe_label"].sum().reindex(["train", "validate", "test"], fill_value=0)
    report = ["FINAL CXR SELECTION SUMMARY", "=" * 80, f"Window: {window_hours:g} hours; split source: cohort/ehr_features.csv subject_id -> split.", "Ranking: minimum hours_before_ctpa; exact-time ties prefer PA, then smallest study_id, then smallest dicom_id.", f"Eligible events: {len(selected):,}", f"Candidate images: {len(candidates):,}", f"Positive/negative: {int(selected.pe_label.sum()):,}/{int((selected.pe_label == 0).sum()):,}", f"Train/validate/test events: {split_counts.to_dict()}", f"Train/validate/test positives: {positive_counts.to_dict()}", f"Duplicate selected dicom_id: {int(selected.selected_dicom_id.duplicated().sum()):,}", f"Multi-split subjects: {int(candidates.groupby('subject_id')['split'].nunique().gt(1).sum()):,}", f"Output: {output_path}", f"Manifest: {manifest_path}"]
    summary_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    return output_path, manifest_path, summary_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--window-hours", type=float, default=24)
    parser.add_argument("--input-path", type=Path)
    parser.add_argument("--output-path", type=Path)
    parser.add_argument("--manifest-path", type=Path)
    parser.add_argument("--summary-path", type=Path)
    args = parser.parse_args()
    for path in select_final(args.base_dir, args.window_hours, args.input_path, args.output_path, args.manifest_path, args.summary_path):
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
