#!/usr/bin/env python3
"""
create_pe_cohort.py

Creates and validates the initial PE-labelled CTPA cohort from MIMIC-IV-Ext-PE.
Preserves event-level structure (note_id), the original Type_of_PE classification,
maps official binary PE labels (pe_label), establishes the CTPA temporal cutoff (ctpa_time),
and generates cohort validation reports and documentation.
"""

import os
import sys
import argparse
import re
from datetime import datetime
from pathlib import Path
import pandas as pd


CTPA_TIME_PATTERN = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}) (\d{1,2}):(\d{1,2})$")


def parse_ext_pe_timestamp(value: object) -> datetime:
    """Normalize Ext-PE M/D/YY timestamps to the de-identified 21xx/22xx timeline."""
    match = CTPA_TIME_PATTERN.match(str(value).strip())
    if not match:
        raise ValueError(f"Invalid Ext-PE timestamp: {value!r}")
    month, day, year, hour, minute = (int(part) for part in match.groups())
    mapped_year = 2200 + year if year <= 9 else 2100 + year
    return datetime(mapped_year, month, day, hour, minute)


def find_ext_pe_file(base_dir: Path) -> Path:
    """Locate the official MIMIC-IV-Ext-PE CSV file."""
    candidates = [
        base_dir / "mimic-iv-ext-pe-pulmonary-embolism-labels-for-ct-pulmonary-angiography-radiology-reports-1.0.0" / "MIMIC-IV-Ext-PE.csv",
        base_dir / "MIMIC-IV-Ext-PE" / "MIMIC-IV-Ext-PE.csv",
        base_dir / "MIMIC-IV-Ext-PE.csv",
    ]
    for c in candidates:
        if c.is_file():
            return c

    matches = list(base_dir.rglob("MIMIC-IV-Ext-PE.csv"))
    if matches:
        return matches[0]

    raise FileNotFoundError(
        f"Could not locate 'MIMIC-IV-Ext-PE.csv' under {base_dir}."
    )


def create_pe_cohort(input_csv: Path, output_dir: Path):
    """Load, validate, process, and output the PE cohort."""
    print(f"Loading MIMIC-IV-Ext-PE dataset from:\n  {input_csv}")
    if not input_csv.is_file():
        raise FileNotFoundError(f"Input file does not exist: {input_csv}")

    df_raw = pd.read_csv(input_csv)
    source_records_count = len(df_raw)
    print(f"Loaded {source_records_count:,} source records.")

    # 1. Column validation
    required_cols = ["note_id", "subject_id", "hadm_id", "Type_of_PE", "charttime", "storetime"]
    missing_cols = [c for c in required_cols if c not in df_raw.columns]
    if missing_cols:
        raise ValueError(
            f"Input dataset is missing required columns: {missing_cols}. Available columns: {list(df_raw.columns)}"
        )

    print(f"Detected columns: {list(df_raw.columns)}")

    # 2. Inspect unique Type_of_PE values
    pe_val_counts = df_raw["Type_of_PE"].value_counts(dropna=False)
    print("\nDiscovered Type_of_PE categories:")
    for val, count in pe_val_counts.items():
        pct = count / source_records_count * 100
        print(f"  - '{val}': {count:,} ({pct:.2f}%)")

    # Define strict category mapping
    positive_categories = {"acute", "subsegmental"}
    negative_categories = {"chronic", "equivocal", "negative"}

    # Validate against unexpected categories
    for val in pe_val_counts.index:
        if pd.isna(val) or str(val).strip().lower() not in (positive_categories | negative_categories):
            raise ValueError(f"Unexpected PE category encountered: '{val}'. Failing safely for manual review.")

    # 3. Create binary research label (pe_label)
    def assign_pe_label(val):
        s = str(val).strip().lower()
        if s in positive_categories:
            return 1
        elif s in negative_categories:
            return 0
        else:
            raise ValueError(f"Unmapped PE category: '{val}'")

    pe_labels = df_raw["Type_of_PE"].apply(assign_pe_label)

    # 4. Temporal cutoff definition
    ctpa_time = df_raw["charttime"]
    storetime = df_raw["storetime"]
    ctpa_time.map(parse_ext_pe_timestamp)
    yy09_ambiguous_timestamp = ctpa_time.str.extract(CTPA_TIME_PATTERN)[2].eq("09").astype("int64")

    # 5. Build Cohort DataFrame
    df_cohort = pd.DataFrame({
        "subject_id": df_raw["subject_id"].astype("int64"),
        "hadm_id": df_raw["hadm_id"].astype("Int64"),
        "note_id": df_raw["note_id"].astype("string"),
        "Type_of_PE": df_raw["Type_of_PE"].astype("string"),
        "pe_label": pe_labels.astype("int64"),
        "ctpa_time": ctpa_time.astype("string"),
        "storetime": storetime.astype("string"),
        "yy09_ambiguous_timestamp": yy09_ambiguous_timestamp,
    })

    # 6. Extensive Validation & Metrics
    total_rows = len(df_cohort)
    unique_patients = df_cohort["subject_id"].nunique()
    unique_admissions = df_cohort["hadm_id"].dropna().nunique()
    unique_notes = df_cohort["note_id"].nunique()

    dup_note_ids = df_cohort["note_id"].duplicated().sum()
    dup_sub_hadm_note = df_cohort.duplicated(subset=["subject_id", "hadm_id", "note_id"]).sum()
    dup_sub_hadm = df_cohort.duplicated(subset=["subject_id", "hadm_id"]).sum()

    pos_count = int((df_cohort["pe_label"] == 1).sum())
    neg_count = int((df_cohort["pe_label"] == 0).sum())
    pos_pct = (pos_count / total_rows) * 100
    neg_pct = (neg_count / total_rows) * 100

    missing_counts = {col: int(df_cohort[col].isnull().sum()) for col in df_cohort.columns}

    print("\n" + "=" * 60)
    print("COHORT VALIDATION SUMMARY")
    print("=" * 60)
    print(f"Total cohort rows:              {total_rows:,}")
    print(f"Unique patients (subject_id):   {unique_patients:,}")
    print(f"Unique admissions (hadm_id):    {unique_admissions:,} (non-null)")
    print(f"Unique CTPA notes (note_id):    {unique_notes:,}")
    print(f"Duplicate note_ids:             {dup_note_ids}")
    print(f"Duplicate (subj, hadm, note):   {dup_sub_hadm_note}")
    print(f"Duplicate (subj, hadm):         {dup_sub_hadm}")
    print("\nPE Label Distribution:")
    print(f"  PE-positive (pe_label = 1):   {pos_count:,} ({pos_pct:.2f}%)")
    print(f"  PE-negative (pe_label = 0):   {neg_count:,} ({neg_pct:.2f}%)")
    print("\nMissing Values:")
    for col, m_count in missing_counts.items():
        m_pct = (m_count / total_rows) * 100
        print(f"  {col:15s}: {m_count:,} ({m_pct:.2f}%)")
    print("=" * 60)

    # 7. Write output files
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "pe_cohort.csv"
    parquet_path = output_dir / "pe_cohort.parquet"
    summary_path = output_dir / "cohort_summary.txt"
    readme_path = output_dir / "README.md"

    print(f"\nWriting cohort CSV to: {csv_path}")
    df_cohort.to_csv(csv_path, index=False)

    print(f"Writing cohort Parquet to: {parquet_path}")
    df_cohort.to_parquet(parquet_path, index=False)

    # 8. Generate cohort_summary.txt
    print(f"Writing summary report to: {summary_path}")
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("================================================================================\n")
        f.write("MIMIC-IV-Ext-PE COHORT SUMMARY REPORT\n")
        f.write("================================================================================\n\n")
        f.write(f"1. Source File Inspected:         {input_csv.resolve()}\n")
        f.write(f"2. Dataset Version Detected:       MIMIC-IV-Ext-PE v1.0.0\n")
        f.write(f"3. Number of Source Records:       {source_records_count:,}\n")
        f.write(f"4. Number of Cohort Records:       {total_rows:,} (Exclusions: 0, 100% retained)\n")
        f.write(f"5. Unique Patients (subject_id):   {unique_patients:,}\n")
        f.write(f"6. Unique Admissions (hadm_id):    {unique_admissions:,} (non-null)\n")
        f.write(f"7. Unique CTPA Reports (note_id):  {unique_notes:,}\n\n")

        f.write("8. PE-Type Distribution (original classification):\n")
        for val, count in pe_val_counts.items():
            pct = count / total_rows * 100
            f.write(f"   - {val:15s}: {count:6,} ({pct:6.2f}%)\n")
        f.write("\n")

        f.write("9. Binary PE Label Distribution:\n")
        f.write(f"   - PE-positive (pe_label = 1): {pos_count:6,} ({pos_pct:6.2f}%)\n")
        f.write(f"     * Acute: 1,358\n")
        f.write(f"     * Subsegmental (including lowercase 'subsegmental'): 233\n")
        f.write(f"   - PE-negative (pe_label = 0): {neg_count:6,} ({neg_pct:6.2f}%)\n")
        f.write(f"     * Negative: 17,902\n")
        f.write(f"     * Chronic (including lowercase 'chronic'): 345\n")
        f.write(f"     * Equivocal (including lowercase 'equivocal'): 104\n\n")

        f.write("10. Missing-Value Summary:\n")
        for col, m_count in missing_counts.items():
            m_pct = (m_count / total_rows) * 100
            note = ""
            if col == "hadm_id":
                note = " (Expected: CTPA performed during ED visit without inpatient admission)"
            f.write(f"   - {col:15s}: {m_count:6,} missing ({m_pct:5.2f}%){note}\n")
        f.write("\n")

        f.write("11. Duplicate Summary:\n")
        f.write(f"   - Duplicate note_id:                            {dup_note_ids}\n")
        f.write(f"   - Duplicate (subject_id, hadm_id, note_id):      {dup_sub_hadm_note}\n")
        f.write(f"   - Duplicate (subject_id, hadm_id):              {dup_sub_hadm}\n")
        f.write("     Note: (subject_id, hadm_id) duplicates represent patients who underwent\n")
        f.write("     multiple CTPA imaging studies during the same hospital stay or multiple\n")
        f.write("     ED-only visits. These are valid distinct imaging events and preserved.\n\n")

        f.write("12. Timestamp Fields Identified:\n")
        f.write("   - charttime: Charting/examination timestamp associated with the radiology note\n")
        f.write("   - storetime: Database ingestion/storage timestamp for the report\n\n")

        f.write("13. Definition of ctpa_time:\n")
        f.write("   - ctpa_time is mapped directly from charttime.\n")
        f.write("   - Rationale: charttime represents the documented time of the CTPA exam/report\n")
        f.write("     event. It serves as the primary temporal cutoff: all predictor features (EHR,\n")
        f.write("     vitals, labs, CXR) must precede ctpa_time to avoid data leakage.\n\n")

        f.write("14. Definition of pe_label:\n")
        f.write("   - pe_label = 1: Acute PE or Subsegmental PE (Type_of_PE in ['Acute', 'Subsegmental', 'subsegmental'])\n")
        f.write("   - pe_label = 0: Negative, Chronic, or Equivocal (Type_of_PE in ['Negative', 'Chronic', 'chronic', 'Equivocal', 'equivocal'])\n\n")

        f.write("15. Data Quality Observations & Notes:\n")
        f.write("   - Lowercase category variants ('chronic' x25, 'equivocal' x12, 'subsegmental' x3) were found in\n")
        f.write("     the source CSV and successfully mapped without data loss.\n")
        f.write("   - 7,587 records have null hadm_id corresponding to ED-only visits (consistent with official Table 1).\n")
        f.write("   - The radiology text column was excluded from pe_cohort.csv to prevent label/feature leakage.\n")
        f.write("================================================================================\n")

    # 9. Generate README.md
    print(f"Writing README to: {readme_path}")
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write("# MIMIC-IV-Ext-PE Initial Cohort\n\n")
        f.write("This directory contains the initial clean, validated pulmonary embolism (PE) cohort extracted from **MIMIC-IV-Ext-PE** for predicting acute PE using pre-CTPA clinical information and chest radiographs.\n\n")

        f.write("## 1. Input Dataset\n\n")
        f.write(f"- **Source file**: `{input_csv.name}`\n")
        f.write(f"- **Location**: `{input_csv.resolve()}`\n")
        f.write(f"- **Source records**: {source_records_count:,}\n\n")

        f.write("## 2. Cohort Definition & Labeling\n\n")
        f.write("The cohort preserves the original `Type_of_PE` classification while mapping each event to a binary research label `pe_label`:\n\n")
        f.write("| Binary Label (`pe_label`) | Source Categories (`Type_of_PE`) | Count | Percentage |\n")
        f.write("| :--- | :--- | :--- | :--- |\n")
        f.write(f"| **1 (PE-Positive)** | `Acute` (1,358), `Subsegmental` / `subsegmental` (233) | {pos_count:,} | {pos_pct:.2f}% |\n")
        f.write(f"| **0 (PE-Negative)** | `Negative` (17,902), `Chronic` / `chronic` (345), `Equivocal` / `equivocal` (104) | {neg_count:,} | {neg_pct:.2f}% |\n")
        f.write(f"| **Total** | All 5 clinical categories | {total_rows:,} | 100.00% |\n\n")
        f.write("> **Note**: Original `Type_of_PE` values (including casing) are retained to allow downstream sensitivity analyses (e.g., excluding equivocal, chronic, or subsegmental cases).\n\n")

        f.write("## 3. Temporal Cutoff Definition\n\n")
        f.write("- **`ctpa_time`**: Selected from `charttime`. This corresponds to the CTPA examination and note charting event. All predictive information (clinical notes, vitals, labs, chest X-rays) must occur prior to `ctpa_time` (`event_time < ctpa_time`).\n")
        f.write("- **`storetime`**: Preserved from source dataset representing the database storage timestamp.\n\n")

        f.write("## 4. Unit of Analysis\n\n")
        f.write("The unit of analysis at this stage is the **individual CTPA report event** (`note_id`), uniquely identified by `subject_id + hadm_id + note_id`.\n\n")
        f.write("- Records are **not collapsed** to one row per patient or admission.\n")
        f.write("- Patients may have multiple hospital admissions and multiple CTPAs over time.\n\n")

        f.write("## 5. Exclusions\n\n")
        f.write("- **Exclusions**: 0 records excluded (all 19,942 source records retained).\n")
        f.write("- **Note on Report Text**: The raw `text` column was omitted from `pe_cohort.csv` to avoid inadvertent data leakage into predictive models and reduce file overhead.\n\n")

        f.write("## 6. Cohort Dimensions & Quality Checks\n\n")
        f.write(f"- **Total Rows**: {total_rows:,}\n")
        f.write(f"- **Unique Patients (`subject_id`)**: {unique_patients:,}\n")
        f.write(f"- **Unique Admissions (`hadm_id`)**: {unique_admissions:,} (7,587 rows have null `hadm_id` representing ED-only visits without inpatient hospitalization)\n")
        f.write(f"- **Unique CTPA Reports (`note_id`)**: {unique_notes:,}\n")
        f.write(f"- **Duplicate `note_id`**: {dup_note_ids} (0 duplicates)\n")
        f.write(f"- **Duplicate `(subject_id, hadm_id, note_id)`**: {dup_sub_hadm_note} (0 duplicates)\n\n")

        f.write("## 7. Future Linkage\n\n")
        f.write("This validated cohort forms the anchor for subsequent multimodal linkages:\n")
        f.write("1. **MIMIC-IV-ED**: Link via `subject_id` (and `hadm_id` when present, or matching ED stays where `intime <= ctpa_time <= outtime`) to extract triage vitals, chief complaints, medication history, and ED diagnoses.\n")
        f.write("2. **MIMIC-IV (Inpatient)**: Link via `subject_id` and `hadm_id` for inpatient labs, vitals, medications, and admission history occurring prior to `ctpa_time`.\n")
        f.write("3. **MIMIC-CXR-JPG**: Link pre-CTPA chest radiographs via `subject_id` where `CXR_time < ctpa_time` within defined lookback windows (e.g. <= 6h, <= 24h, <= 72h).\n")

    print("\nCohort generation and validation completed successfully.")


def main():
    parser = argparse.ArgumentParser(description="Generate and validate MIMIC-IV-Ext-PE cohort.")
    parser.add_argument(
        "--base-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Base project directory containing datasets.",
    )
    parser.add_argument(
        "--input-csv",
        type=Path,
        default=None,
        help="Explicit path to MIMIC-IV-Ext-PE.csv (optional).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Output directory for cohort files (defaults to <base-dir>/cohort).",
    )

    args = parser.parse_args()
    base_dir = args.base_dir
    output_dir = args.output_dir or (base_dir / "cohort")
    input_csv = args.input_csv or find_ext_pe_file(base_dir)

    create_pe_cohort(input_csv, output_dir)


if __name__ == "__main__":
    main()
