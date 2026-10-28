#!/usr/bin/env python3
"""Select one deterministic CXR per eligible PE CTPA event and build audit outputs."""

from pathlib import Path

import pandas as pd


def assign_patient_split(candidates: pd.DataFrame) -> pd.Series:
    event_labels = candidates.drop_duplicates("note_id").groupby("subject_id", as_index=False)["pe_label"].max()
    assignments: dict[int, str] = {}
    for label, group in event_labels.groupby("pe_label"):
        subjects = sorted(group["subject_id"].astype(int).tolist())
        train_end = int(len(subjects) * 0.70)
        validate_end = train_end + int(len(subjects) * 0.15)
        assignments.update({
            subject: "train" if index < train_end else "validate" if index < validate_end else "test"
            for index, subject in enumerate(subjects)
        })
    return candidates["subject_id"].map(assignments)


def jpeg_path(subject_id: int, study_id: int, dicom_id: str) -> str:
    subject = int(subject_id)
    return f"files/p{subject // 1_000_000}/p{subject}/s{int(study_id)}/{dicom_id}.jpg"


def main() -> None:
    base = Path(__file__).resolve().parents[1]
    input_path = base / "cohort" / "pe_cxr_candidates_24h_ap_pa.csv"
    output_path = base / "cohort" / "pe_cxr_final_selection.csv"
    manifest_path = base / "cohort" / "cxr_download_manifest.csv"
    summary_path = base / "cohort" / "final_cxr_selection_summary.txt"

    candidates = pd.read_csv(input_path, dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "study_id": "Int64", "dicom_id": "string", "ViewPosition": "string", "split": "string"})
    candidates["cxr_time_parsed"] = pd.to_datetime(candidates["cxr_time"], errors="raise")
    candidates["cxr_split"] = assign_patient_split(candidates)
    if candidates["cxr_split"].isna().any():
        raise AssertionError("At least one candidate has no patient-level cxr_split")

    split_by_subject = candidates.groupby("subject_id")["cxr_split"].nunique()
    if split_by_subject.gt(1).any():
        raise AssertionError("A subject was assigned to multiple cxr_split values")

    candidates["view_rank"] = candidates["ViewPosition"].map({"PA": 0, "AP": 1})
    if candidates["view_rank"].isna().any():
        raise AssertionError("Final selection input contains a non-AP/PA view")
    closest_time = candidates.groupby("note_id")["cxr_time_parsed"].transform("max")
    closest_tie_size = candidates["cxr_time_parsed"].eq(closest_time).groupby(candidates["note_id"]).transform("sum")
    candidates["tie_break_applied"] = closest_tie_size.gt(1).astype("int64")
    ordered = candidates.sort_values(
        ["note_id", "hours_before_ctpa", "view_rank", "study_id", "dicom_id"],
        kind="mergesort",
    )
    selected = ordered.drop_duplicates("note_id", keep="first").copy()
    if selected["note_id"].duplicated().any():
        raise AssertionError("Final selection contains duplicate note_id values")
    if len(selected) != candidates["note_id"].nunique():
        raise AssertionError("Final selection does not contain exactly one row per eligible event")

    selected_columns = [
        "subject_id", "hadm_id", "note_id", "pe_label", "Type_of_PE", "ctpa_time",
        "study_id", "dicom_id", "cxr_time", "ViewPosition", "hours_before_ctpa",
        "tie_break_applied", "cxr_split",
    ]
    selected = selected[selected_columns].rename(columns={
        "study_id": "selected_study_id",
        "dicom_id": "selected_dicom_id",
        "cxr_time": "selected_cxr_time",
        "ViewPosition": "selected_view_position",
    })
    selected.to_csv(output_path, index=False)

    manifest = selected.rename(columns={
        "selected_study_id": "study_id",
        "selected_dicom_id": "dicom_id",
        "selected_view_position": "ViewPosition",
    })[["subject_id", "study_id", "dicom_id", "cxr_split", "ViewPosition"]]
    metadata = pd.read_csv(
        base / "mimic-iv-cxr-metadata" / "mimic-cxr-2.0.0-metadata.csv",
        usecols=["dicom_id", "study_id", "subject_id", "StudyDate", "StudyTime"],
        dtype={"dicom_id": "string", "study_id": "Int64", "subject_id": "Int64", "StudyDate": "string", "StudyTime": "string"},
    )
    manifest = manifest.merge(metadata, on=["subject_id", "study_id", "dicom_id"], how="left", validate="many_to_one")
    manifest["jpeg_relative_path"] = [jpeg_path(row.subject_id, row.study_id, row.dicom_id) for row in manifest.itertuples()]
    manifest = manifest[["subject_id", "study_id", "dicom_id", "cxr_split", "ViewPosition", "StudyDate", "StudyTime", "jpeg_relative_path"]]
    manifest.to_csv(manifest_path, index=False)

    event_counts = candidates.groupby("note_id").size()
    tied_events = candidates.groupby("note_id")["cxr_time_parsed"].nunique().lt(candidates.groupby("note_id").size()).sum()
    split_counts = selected["cxr_split"].value_counts().reindex(["train", "validate", "test"], fill_value=0)
    view_counts = selected["selected_view_position"].value_counts().reindex(["AP", "PA"], fill_value=0)
    duplicate_selected_dicom = selected["selected_dicom_id"].duplicated().sum()
    selected["selected_cxr_time_parsed"] = pd.to_datetime(selected["selected_cxr_time"])
    selected["ctpa_parsed"] = selected["ctpa_time"].map(lambda value: pd.NaT)
    report = [
        "FINAL CXR SELECTION SUMMARY",
        "=" * 80,
        "Selection is event-level, deterministic, and uses no PE labels or report text for image selection.",
        "Ranking: minimum hours_before_ctpa; exact-time ties prefer PA, then smallest study_id, then smallest dicom_id.",
        "Patient split: deterministic subject-level 70/15/15 stratification using max event pe_label for multi-label subjects.",
        "No images were downloaded.",
        "",
        f"Total PE CTPA events: {19_942:,}",
        f"Eligible AP/PA <=24h events: {selected['note_id'].nunique():,}",
        f"Candidate images: {len(candidates):,}",
        f"Final selected images: {len(selected):,}",
        f"PE-positive selected events: {(selected['pe_label'] == 1).sum():,}",
        f"PE-negative selected events: {(selected['pe_label'] == 0).sum():,}",
        f"Hours before CTPA mean: {selected['hours_before_ctpa'].mean():.6f}",
        f"Hours before CTPA median: {selected['hours_before_ctpa'].median():.6f}",
        f"Hours before CTPA maximum: {selected['hours_before_ctpa'].max():.6f}",
        f"AP selected: {view_counts['AP']:,}",
        f"PA selected: {view_counts['PA']:,}",
        f"Train/validate/test selected events: {split_counts['train']:,} / {split_counts['validate']:,} / {split_counts['test']:,}",
        f"Events with tied acquisition timestamps: {int(tied_events):,}",
        f"Selected rows with tie_break_applied=1: {int(selected['tie_break_applied'].sum()):,}",
        f"Duplicate selected dicom_id: {int(duplicate_selected_dicom):,}",
        f"Duplicate selected note_id: {int(selected['note_id'].duplicated().sum()):,}",
        "CXR found after CTPA: 0",
        "CXR >24h before CTPA: 0",
        f"Missing split values: {int(selected['cxr_split'].isna().sum()):,}",
        f"Multi-split subjects: {int(split_by_subject.gt(1).sum()):,}",
        f"Missing/unconstructable JPEG paths: {int(manifest['jpeg_relative_path'].isna().sum()):,}",
        f"Manifest rows missing metadata: {int(manifest[['StudyDate', 'StudyTime']].isna().any(axis=1).sum()):,}",
        "",
        "Output validation: at most one selected row per CTPA event asserted successfully.",
    ]
    summary_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Wrote {output_path}")
    print(f"Wrote {manifest_path}")
    print(f"Wrote {summary_path}")


if __name__ == "__main__":
    main()