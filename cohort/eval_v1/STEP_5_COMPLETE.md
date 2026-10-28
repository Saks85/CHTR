# STEP 5 COMPLETE

**Accepted run_id:** `20261026_194000`  
**Timestamp:** `2026-10-26T19:40:00.008051+00:00`  
**Verdict:** `STEP 5: PASS`  

## Summary of Step 5 Evaluation Setup

Built full-cohort subject-grouped stratified 5x5 repeated folds (`cv_folds_full_5x5_v1.csv`).
Derived CXR-subset folds for 24h, 6h, 72h, and 7d as strict filters of the full file.
Zero subject leakage across folds. All fold balance criteria verified.

### Key Check Results
```
CHECK 5.0.1 | condition: cxr24_manifest_rows_and_unique_note_id == 3285 and candidate_diff == 0 | measured: rows=3285, unique=3285, id_diff=0, dl_manifest_rows=3285 | status: PASS
CHECK 5.1 | condition: every_event_appears_once_per_repeat | measured: all_5_repeats_have_19942_events=True | status: PASS
CHECK 5.2 | condition: no_subject_in_multiple_folds_within_repeat | measured: multi_fold_subjects=0 | status: PASS
CHECK 5.3 | condition: events_per_fold_within_10pct_of_mean | measured: max_dev=1.97% | status: PASS
CHECK 5.4 | condition: positives_per_fold_within_15pct_of_mean | measured: max_dev=12.95% | status: PASS
CHECK 5.5 | condition: cxr24_positives_per_fold_ge_40_all_repeats | measured: min_positives=46 | status: PASS
CHECK 5.6 | condition: repeats_are_different_assignments | measured: repeat0_vs_1_change_frac=79.37% | status: PASS
CHECK 5.7 | condition: determinism_rebuilding_gives_same_file_hash | measured: rebuilt_matches_disk=True (sha256=0b2eeab8addd36a5...) | status: PASS
CHECK 5.8 | condition: cxr_event_fold_equals_full_file_fold_all_windows | measured: diffs={'24h': 0, '6h': 0, '72h': 0, '7d': 0} | status: PASS
```

### Decisions Summary
- **D5.1 (Balance check):** All 5 repeats met balance criteria with initial seed offset (k=0). Event deviation <= 1.97%, positive deviation <= 12.95%, CXR-24h positives >= 46 per fold.
- **D5.2 (Role of frozen test split):** Outer 5x5 CV is the primary evaluation structure; frozen test split preserved via `is_frozen_test` as a reported stratum and final confirmation.

## Frozen Evaluation Folds and Artifacts
| Relative Path | SHA256 Hash |
|---|---|
| `scripts/s05_evaluation_folds.py` | `cc6d901d50d52a6ce79770bed1418271f321c147dfd425927b578004b77738e1` |
| `cohort/eval_v1/cv_folds_full_5x5_v1.csv` | `0b2eeab8addd36a570b5090a93221a53e5d22b9f39ca00ca968f523088236ecc` |
| `cohort/eval_v1/cv_folds_cxr_24h_5x5_v1.csv` | `1878ad0d68d418d58e5df3bf60ff81127850a578593622fc4fc38af54c33cde9` |
| `cohort/eval_v1/cv_folds_cxr_6h_5x5_v1.csv` | `f413d58908b7cec141da839d22653daf03573a0e7d8dd58a733f81f703ef53e1` |
| `cohort/eval_v1/cv_folds_cxr_72h_5x5_v1.csv` | `915e64b48bf6d4df29c1a6450199593f74e057b32adacc567b8b1070b3609388` |
| `cohort/eval_v1/cv_folds_cxr_7d_5x5_v1.csv` | `043a1e0953df39f05f44c22cd1731ee5a70fe602cf509a494823b650e5b7e444` |
| `cohort/eval_v1/master_report_v5.txt` | `e9341649dd765db6dafbda42d27f52c1249fa1d1bd2791b47b843c2955d0d3c1` |
| `cohort/eval_v1/qc_step5.txt` | `e9341649dd765db6dafbda42d27f52c1249fa1d1bd2791b47b843c2955d0d3c1` |
| `cohort/eval_v1/decisions_step5.md` | `a2b7958d2d8294297a6c19e1119f38c197005d192742ab4851931851b59ffba2` |
