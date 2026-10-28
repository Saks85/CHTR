# Local Dataset Layout

This document describes the local data expected by the CHTR Pre-CTPA PE Prediction pipeline. The folders below contain credentialed MIMIC/PhysioNet data or derived tables and are intentionally excluded from GitHub. Only this documentation and the reproducible scripts are uploaded.

## Folder Map

| Local folder                                                                                      | Contents                                                                                                | Used by                                                        | GitHub status                                                 |
| ------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------- | ------------------------------------------------------------- |
| `mimic-iv-3.1/`                                                                                   | MIMIC-IV patient demographics, currently `patients.csv.gz`                                              | Age-at-index and gender features                               | Local only; ignored                                           |
| `mimic-iv-ed-2.2/`                                                                                | MIMIC-IV-ED tables: `edstays`, `triage`, `vitalsign`, `medrecon`, `pyxis`, and ED diagnoses             | ED linkage, triage, pre-index vitals, and medication features  | Local only; ignored                                           |
| `mimic-iv-cxr-metadata/`                                                                          | MIMIC-CXR metadata and official split tables                                                            | CXR study/image identity, view position, timestamps, and paths | Local only; ignored                                           |
| `mimic-iv-ext-pe-pulmonary-embolism-labels-for-ct-pulmonary-angiography-radiology-reports-1.0.0/` | MIMIC-IV-Ext-PE source cohort and accompanying documentation                                            | Event-level CTPA cohort construction and PE labels             | Local only; ignored                                           |
| `cxr_images/`                                                                                     | Targeted MIMIC-CXR-JPG image files under `files/p1X/pSUBJECTID/sSTUDYID/`                               | Manual CXR QA and eventual image modeling                      | Local only; ignored; never re-download the full corpus        |
| `cohort/`                                                                                         | Derived cohort tables, selected-image manifests, audit reports, feature plans, and validation summaries | Reproducibility and audit trail                                | Documentation/audits tracked; CSV/Parquet data tables ignored |
| `cohort_archive_pre_v3_mapping/`                                                                  | Archived pre-v3 linkage outputs retained for historical comparison                                      | Audit/reference only                                           | Text audits tracked; archived data tables ignored             |

## Important Files Under `cohort/`

- `pe_cohort.csv` and `pe_cohort.parquet`: event-level PE cohort; local-only generated data.
- `pe_cxr_candidates_24h_ap_pa.csv`: local-only CXR candidate table.
- `pe_cxr_final_selection.csv`: local-only selected-image table.
- `cxr_download_manifest.csv`: local-only targeted image manifest.
- `ehr_features.csv` and `ehr_features.parquet`: local-only EHR feature tables.
- `ehr_medication_mapping.csv`: local-only medication identifier mapping generated from local ED data.
- `ehr_feature_plan.md`: approved feature definitions and cutoff rules.
- `ehr_leakage_audit.txt` and `ehr_cohort_summary.txt`: EHR row-count, missingness, split, and temporal audits.
- `image_quality_validation.txt` and `download_verification.txt`: CXR download/integrity audits.
- `preprocessing_decisions.md`: intended CXR preprocessing choices.

## Reproducibility Notes

The scripts expect to run from the repository root and require the local credentialed data folders above. The v3 timestamp mapping is part of the cohort definition:

```text
YY <= 09 -> year 2200 + YY
YY >= 10 -> year 2100 + YY
```

All event-level features must use timestamps at or before the CTPA `index_time`. The raw CTPA report text, CXR report text, and PE label are not model predictors.

## Data Handling

These datasets are subject to MIMIC/PhysioNet data-use restrictions. Do not commit, publish, or upload the local dataset folders, patient-level tables, image files, credentials, or generated feature tables. The repository `.gitignore` enforces the current exclusion policy.
