# STEP 4 COMPLETE

**Accepted run_id:** `20261026_192501`  
**Timestamp:** `2026-10-26T19:25:01.977453+00:00`  
**Verdict:** `STEP 4: PASS`  

## Summary of Step 4 Assembly and Verification

All 5 feature blocks were merged with base metadata across all three cutoff offsets (0h, 1h, 3h).
Every table has exactly 19,942 unique rows keyed on `note_id`.
Zero differences vs v3 on `pe_label` and `split`.
All modeling columns are numeric. Dropped features strictly logged.
Cross-offset consistency verified: identical column ordering and row ordering.

### Key Check Results
```
CHECK 4.0.1 | condition: primary_table_rows == 19942 | measured: 19942 | status: PASS
CHECK 4.0.2 | condition: note_id_unique == 19942 | measured: 19942 | status: PASS
CHECK 4.0.3 | condition: pe_label_diffs_vs_v3 == 0 | measured: 0 | status: PASS
CHECK 4.0.4 | condition: split_diffs_vs_v3 == 0 | measured: 0 | status: PASS
CHECK 4.0.5 | condition: ed_stay_present_nulls == 0 | measured: 0 | status: PASS
CHECK 4.0.6 | condition: has_prior_admission_nulls == 0 | measured: 0 | status: PASS
CHECK 4.0.7 | condition: history_flags_nan_exactly_where_no_prior_admission | measured: 0 | status: PASS
CHECK 4.0.8 | condition: ed_derived_cols_all_nan_on_ed_absent | measured: 0 | status: PASS
CHECK 4.0.9 | condition: modeling_features_with_race_count | measured: 118 | status: PASS
CHECK 4.0.10 | condition: modeling_features_without_race_count | measured: 113 | status: PASS
CHECK 4.0.11 | condition: all_modeling_columns_numeric | measured: all_numeric=True, non_numeric=[] | status: PASS
CHECK 4.0.12 | condition: cross_offset_columns_identical | measured: True | status: PASS
CHECK 4.0.13 | condition: cross_offset_row_order_identical | measured: True | status: PASS
```

### Decisions Summary
- **D4.1 (Race feature lists):** Generated both `v5_modeling_features_with_race.txt` (118 features) and `v5_modeling_features_without_race.txt` (113 features). Default choice is without race (race as labelled sensitivity).
- **D4.2 (Drop rules):** 3 features dropped label-free: `lab_base_excess_ordered` and `lab_base_excess_hours_since` (exact duplicates of pCO2), and `arrival_transport_OTHER` (21 ones < 30).
- **D4.3 (Categorical encoding):** `gender` encoded as binary `gender_male`. `race` and `arrival_transport` one-hot encoded; ED-absent rows are all-zero.

## Frozen v5 Tables and Artifacts
| Relative Path | SHA256 Hash |
|---|---|
| `scripts/s04_assemble_v5.py` | `0a92d24263bc718e49b1fe778d90bb749aaf545cd215a1759fd4ef863b4ce4a3` |
| `cohort/features_v5/ehr_features_v5_primary.csv` | `0e6f146df5d4eda80274377b86c3cbaf064bfc256ef7a15d76e4744ead5c0d42` |
| `cohort/features_v5/ehr_features_v5_primary.parquet` | `ab3e3088b1e42b8b04e7196e7747d3ed03bb4fd04c29888699789a6b55edc40c` |
| `cohort/features_v5/ehr_features_v5_buf1h.csv` | `9fe981f844453e715b5a811916958cc20576439693e17631e0e23d420eb5cc0b` |
| `cohort/features_v5/ehr_features_v5_buf1h.parquet` | `b62c392caf2106d5b7e49a288b2b1272b9b0a84c9a19a8e3f057bc29728d4216` |
| `cohort/features_v5/ehr_features_v5_buf3h.csv` | `08531757a36332f4b0f2902df104a9bed5173ee03e6a5d7699220ff496a7558e` |
| `cohort/features_v5/ehr_features_v5_buf3h.parquet` | `54902b52fd46cb2856ce8fbf8f22f39aeee12b63a9ec30dbed9e1c658473f7f4` |
| `cohort/features_v5/ehr_features_v5_encoded_0h.parquet` | `49496a3edc07a4fc7bd25e950d95d2e19535c49fc8773f1584ce1f949d0be5b9` |
| `cohort/features_v5/ehr_features_v5_encoded_1h.parquet` | `c5feff8a69f297d93f2f591aa39a45f18eeb3d35d1f697f8093b7f73b912b6a1` |
| `cohort/features_v5/ehr_features_v5_encoded_3h.parquet` | `40545def595ad672e0638536ee188a4544b9666252f5d0cb544d09d376bbbfca` |
| `cohort/features_v5/ehr_features_v5_encoded_primary.parquet` | `49496a3edc07a4fc7bd25e950d95d2e19535c49fc8773f1584ce1f949d0be5b9` |
| `cohort/features_v5/v5_modeling_features_with_race.txt` | `f8e6e8180f920ecb530a2319dc3cfbe009c0abaf294c616b41d73115bd68e971` |
| `cohort/features_v5/v5_modeling_features_without_race.txt` | `6ab7bac462a8e23b0b5cab6b627e0f825d6b407c4bf4569af9ccf16e87d4c516` |
| `cohort/features_v5/v5_data_dictionary.csv` | `55a2be4f76425caa7729bced37e387f84521e904cb14fa7ec1f45030978819a4` |
| `cohort/features_v5/v5_leakage_manifest.csv` | `a37950b233102343475b2a38a41cdb87feeca308dc9cb2ad9b0d6924bc71cab1` |
| `cohort/features_v5/master_report_v4.txt` | `f35464290f5e5923d48899a42e61967e104d45db48360b947a3a05b596c93abc` |
| `cohort/features_v5/qc_step4.txt` | `f35464290f5e5923d48899a42e61967e104d45db48360b947a3a05b596c93abc` |
| `cohort/features_v5/decisions_step4.md` | `9e8fdfc9a2ebf488ceef4973cf283842d00e10adf924e7f1e66683cd3e4c3555` |
