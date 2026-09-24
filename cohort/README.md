# MIMIC-IV-Ext-PE Initial Cohort

This directory contains the initial clean, validated pulmonary embolism (PE) cohort extracted from **MIMIC-IV-Ext-PE** for predicting acute PE using pre-CTPA clinical information and chest radiographs.

## 1. Input Dataset

- **Source file**: `MIMIC-IV-Ext-PE.csv`
- **Location**: `F:\CHTR\CODE\mimic-iv-ext-pe-pulmonary-embolism-labels-for-ct-pulmonary-angiography-radiology-reports-1.0.0\MIMIC-IV-Ext-PE.csv`
- **Source records**: 19,942

## 2. Cohort Definition & Labeling

The cohort preserves the original `Type_of_PE` classification while mapping each event to a binary research label `pe_label`:

| Binary Label (`pe_label`) | Source Categories (`Type_of_PE`)                                                  | Count  | Percentage |
| :------------------------ | :-------------------------------------------------------------------------------- | :----- | :--------- |
| **1 (PE-Positive)**       | `Acute` (1,358), `Subsegmental` / `subsegmental` (233)                            | 1,591  | 7.98%      |
| **0 (PE-Negative)**       | `Negative` (17,902), `Chronic` / `chronic` (345), `Equivocal` / `equivocal` (104) | 18,351 | 92.02%     |
| **Total**                 | All 5 clinical categories                                                         | 19,942 | 100.00%    |

> **Note**: Original `Type_of_PE` values (including casing) are retained to allow downstream sensitivity analyses (e.g., excluding equivocal, chronic, or subsegmental cases).

## 3. Temporal Cutoff Definition

- **`ctpa_time`**: Selected from `charttime`. This corresponds to the CTPA examination and note charting event. All predictive information (clinical notes, vitals, labs, chest X-rays) must occur prior to `ctpa_time` (`event_time < ctpa_time`).
- **`storetime`**: Preserved from source dataset representing the database storage timestamp.

## 4. Unit of Analysis

The unit of analysis at this stage is the **individual CTPA report event** (`note_id`), uniquely identified by `subject_id + hadm_id + note_id`.

- Records are **not collapsed** to one row per patient or admission.
- Patients may have multiple hospital admissions and multiple CTPAs over time.

## 5. Exclusions

- **Exclusions**: 0 records excluded (all 19,942 source records retained).
- **Note on Report Text**: The raw `text` column was omitted from `pe_cohort.csv` to avoid inadvertent data leakage into predictive models and reduce file overhead.

## 6. Cohort Dimensions & Quality Checks

- **Total Rows**: 19,942
- **Unique Patients (`subject_id`)**: 15,875
- **Unique Admissions (`hadm_id`)**: 11,990 (7,587 rows have null `hadm_id` representing ED-only visits without inpatient hospitalization)
- **Unique CTPA Reports (`note_id`)**: 19,942
- **Duplicate `note_id`**: 0 (0 duplicates)
- **Duplicate `(subject_id, hadm_id, note_id)`**: 0 (0 duplicates)

## 7. Future Linkage

This validated cohort forms the anchor for subsequent multimodal linkages:

1. **MIMIC-IV-ED**: Link via `subject_id` (and `hadm_id` when present, or matching ED stays where `intime <= ctpa_time <= outtime`) to extract triage vitals, chief complaints, medication history, and ED diagnoses.
2. **MIMIC-IV (Inpatient)**: Link via `subject_id` and `hadm_id` for inpatient labs, vitals, medications, and admission history occurring prior to `ctpa_time`.
3. **MIMIC-CXR-JPG**: Link pre-CTPA chest radiographs via `subject_id` where `CXR_time < ctpa_time` within defined lookback windows (e.g. <= 6h, <= 24h, <= 72h).

### Methodological note: partial ED coverage

The planned EHR-only baseline is more precisely an **EHR + partial-ED** baseline. Only 8,149 of 19,942 CTPA events (40.86%) currently have an ED stay containing `index_time`; 11,793 events (59.14%) have no associated ED stay. Those events retain demographics and explicit missingness indicators, while ED context, triage, serial vitals, medications, and chief-complaint features are null. ED-stay presence is non-random and may itself be informative. This limitation should be reported alongside the CXR-eligible subset selection-bias note.

The approved feature dictionary, v3 age formula, and ambiguity audit are recorded in `ehr_feature_plan.md`; the resulting EHR extraction artifacts are listed in the changelog below.

## 8. Changelog

### 2026-09-24: Event-level EHR feature extraction

Implemented the approved pre-CTPA EHR feature extraction for all 19,942 CTPA events. Outputs include `ehr_features.csv`, `ehr_features.parquet`, `ehr_cohort_summary.txt`, `ehr_leakage_audit.txt`, and the exact medication lookup artifact `ehr_medication_mapping.csv`. The extraction uses the v3 timestamp mapping, excludes disposition and untimestamped inpatient diagnosis/lab features, enforces `event_time <= index_time`, preserves subject-level split isolation, and reports 40.86% ED-stay coverage with explicit missingness indicators for the remaining events.

### 2026-09-24: CXR download and image-quality validation

Independently revalidated all 3,099 manifest rows against the local targeted download: 3,098 unique DICOM/path targets, no missing or zero-byte files, no JPEG magic-byte failures, no Pillow verification failures, and no HTML/XML error pages saved as `.jpg`. Added `image_quality_validation.txt`, a deterministic 64-image contact sheet (`cxr_quality_contact_sheet.jpg`), and `preprocessing_decisions.md`. The one duplicate DICOM/image remains the documented two-event edge case for subject 12409604.

### 2026-09-18: Ext-PE timestamp mapping correction

Validated mapping for raw Ext-PE `M/D/YY H:M` timestamps is now: `YY 00-09 -> 2200-2209` and `YY 10-99 -> 2110-2199`. This corrects the rejected split-century hypotheses at the `09/10` boundary. Existing derived outputs were not regenerated in this change.

The regenerated cohort includes `yy09_ambiguous_timestamp` (`1` for raw `YY=09`, otherwise `0`). This is an audit/sensitivity flag only; the default mapping remains `YY=09 -> 2209` and the affected events are not excluded.

The following existing files **MUST BE REGENERATED** before downstream use because their `ctpa_time` or derived timestamp/window values depend on the prior mapping:

- `cohort/pe_cohort.csv`
- `cohort/pe_cohort.parquet`
- `cohort/pe_cxr_candidates_24h_ap_pa.csv`
- `cohort/pe_cxr_linkage_summary.txt`
- `cohort/cohort_summary.txt`
