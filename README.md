# CHTR Pre-CTPA PE Prediction

Event-level research pipeline for predicting pulmonary embolism before CTPA using structured ED information and pre-CTPA chest radiographs.

## Scope

- Unit of analysis: individual CTPA event (`note_id`), never patient-level.
- Prediction index: v3-mapped CTPA `charttime` (`index_time`).
- No predictor may use information timestamped after `index_time`.
- CTPA report text, CXR report text, and PE labels are never predictors.
- Subject IDs remain isolated across train, validation, and test splits.
- All cohort selection and QA steps are deterministic and documented.

## Repository Contents

- `scripts/`: reproducible cohort construction, CXR linkage/validation, and EHR extraction scripts.
- `cohort/`: audit reports, methodological notes, and feature-plan documentation.
- `cohort/README.md`: detailed cohort definition and project changelog.
- `dataset.md`: local dataset-folder map and GitHub data-handling policy.
- `cohort/ehr_feature_plan.md`: approved EHR feature dictionary and cutoff rules.
- `cohort/preprocessing_decisions.md`: intended CXR preprocessing decisions.
- `scripts/s08_rad_dino_embeddings.py`: extracts frozen 768-dimensional RAD-DINO CLS embeddings for the Step 8 CXR selection; outputs are stored alongside the DenseNet embeddings under `cohort/cxr_embeddings_v1/`.

## Data Policy

Downloaded datasets, image corpora, credentials, generated feature tables, and source manifests are intentionally excluded from Git through `.gitignore`. The pipeline expects those files to be available locally but they must be obtained and handled under the applicable MIMIC/PhysioNet data-use terms.

## Key Validated Outputs

- 19,942 event-level PE cohort records.
- 3,099 selected pre-CTPA CXR events with 3,098 unique DICOM/image targets.
- 19,942 EHR feature rows with explicit missingness indicators.
- EHR + partial-ED coverage: 8,149 events (40.86%) have an associated ED stay.
- Five documented CXR-subset repeat-CTPA pairs and 12 `YY=09` ambiguity-flagged events are retained as non-predictor metadata for robustness analyses.

## Reproducibility

Run commands from the repository root with the local credentialed MIMIC/PhysioNet files available:

```powershell
python scripts\create_pe_cohort.py
python scripts\validate_cxr_images.py
python scripts\extract_ehr_features.py
```

The scripts write audit summaries under `cohort/`. Step 7 baseline modeling is intentionally not included in this repository state.
