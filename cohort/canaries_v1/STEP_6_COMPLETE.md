# STEP 6 COMPLETE

**Accepted run_id:** `20261027_114316`  
**Timestamp:** `2026-10-27T11:43:16.668806+00:00`  
**Verdict:** `STEP 6: PASS`  

## Summary of Leakage and Signal Canaries

- **Task 6.1 (Timing assertions):** 0 violations across all 15 audit source-time files.
- **Task 6.2 (Independent re-derivation):** 0 mismatches across all 17,400 checked fields for 300 fresh-seed events.
- **Task 6.3 (Univariate signal):** 0 features > 0.85; 1 moderate signal features (0.70-0.85); all timing proofs verified.
- **Task 6.4 (Pipeline canaries):** LR AUROC = 0.6670 (95% CI [0.6516, 0.6825]); shuffled-label mean AUROC = 0.5000 (D6.1 PASS).
- **Task 6.5 (Buffer sensitivity):** Evaluated at 0h, 1h, 3h; D6.2 (no leakage) and D6.3 evaluated.
- **Task 6.6 (Lab timing profile):** 13 analytes evaluated in 6 timing bins; flagged post-decision suspects: [].
- **Task 6.7 (Coverage report):** 8 feature groups profiled across ED-present and ED-absent at 0h, 1h, 3h.

### Key Check Results
```
CHECK 6.1 | condition: audit_source_times_max_lt_cutoff_all_offsets | measured: total_violations=0 | status: PASS
CHECK 6.2 | condition: independent_rederivation_300_events_mismatches == 0 | measured: sample_size=300, seed=20261027, fields=17400, mismatches=0 | status: PASS
CHECK 6.3 | condition: no_unexplained_feature_auroc_gt_0.85 | measured: extreme_gt_0.85=0, moderate_0.70_to_0.85=1, top_auc=0.8043 | status: PASS
CHECK 6.4 | condition: shuffled_label_auroc_within_0.47_to_0.53_and_pipeline_canaries_pass | measured: mean_perm_auroc=0.5000, lr_auroc=0.6670, dt_auroc=0.5576 | status: PASS
CHECK 6.5 | condition: buffer_sensitivity_leakage_d6_2_and_d6_3_evaluated | measured: auc_0h=0.6690, auc_3h=0.6275, diff_0_minus_3=+0.0415, d6_2_leakage=False | status: PASS
CHECK 6.6 | condition: lab_timing_profile_d6_4_evaluated | measured: flagged_analytes=[] | status: PASS
CHECK 6.7 | condition: feature_group_coverage_reported_all_offsets | measured: offsets=[0, 1, 3], groups=8 | status: PASS
```

### Feature Group Coverage and Signal Summary

| Feature Group | Columns (without race) | Coverage (0h ED-present) | Coverage (0h ED-absent) | LR Delta AUROC (0h ablation) |
|---|---|---|---|---|
| `ed_triage` | 14 | 92.7% | 0.0% | -0.0018 |
| `ed_vitals` | 7 | 92.5% | 0.0% | +0.0007 |
| `meds` | 21 | 82.7% | 0.0% | +0.0020 |
| `complaints` | 12 | 100.0% | 0.0% | -0.0004 |
| `history` | 14 | 61.0% | 58.5% | -0.0118 |
| `omr` | 4 | 68.5% | 59.0% | -0.0019 |
| `labs` | 37 | 97.6% | 73.0% | -0.0429 |
| `prior_ctpa` | 2 | 20.6% | 20.1% | -0.0062 |

### Decisions Summary
- **D6.1:** PASS. Pipeline is uncorrupted and verified null-calibrated. (Mean shuffled-label AUROC over 5 permutations: 0.5000 (target 0.47 to 0.53). AUPRC: 0.0824.)
- **D6.2:** PASS. No feature improves with less data; leakage suspect cleared. (AUROC(3h) - AUROC(0h) = -0.0415 vs 95% bootstrap half-width 0.0155.)
- **D6.3:** PASS. Buffer drop is documented; primary remains 0h, buffers kept as sensitivities. (AUROC(0h) - AUROC(3h) = +0.0415 (threshold > 0.05).)
- **D6.4:** PASS. Step 7 pre-registration will include 1h and 3h variants as sensitivities. (Flagged analytes with [0,1)h positive rate > 2x other bins and non-overlapping CIs: [].)
- **D6.5:** PASS. Proceed without adding features or dropping for weak signal. (Overall development EHR model AUROC: LR=0.6670, DT=0.5576.)
- **D6.6:** PASS. Logged; policy unchanged. (Columns evaluated (hours_since_ed_arrival or race_group >= 0.60): None >= 0.60.)

## Frozen Step 6 Artifacts
| Relative Path | SHA256 Hash |
|---|---|
| `scripts/s06_timing_assertions.py` | `abf2dba9ad2d3d0d78dc31172c378bd7486a9daf1ee6e2604fa5f3f0fc487abb` |
| `scripts/s06_independent_rederivation.py` | `1582392c9dc62747271ac969d35f121e41099e8b82a3e78d009eb3d203143f27` |
| `scripts/s06_canaries.py` | `11f494ffc8e52b5a800469cada802c8afc69fcb03171336cb783c64daf4a266c` |
| `cohort/canaries_v1/master_report_v6.txt` | `a53f15dc97a8d40474e2bb54db757b444b411fb14edc10404ee592bcc91e2628` |
| `cohort/canaries_v1/qc_step6.txt` | `a53f15dc97a8d40474e2bb54db757b444b411fb14edc10404ee592bcc91e2628` |
| `cohort/canaries_v1/decisions_step6.md` | `87d1783b1df82442555dcc7fb009d4ef9d327737813a12273401a4639c2e0d88` |
| `cohort/canaries_v1/v5_univariate_signal.csv` | `178739774825c33d625224ff1b7e51ab71500441223c1b3528185983493d70d5` |
| `cohort/canaries_v1/audit_only/rederivation_sample_300.parquet` | `ee68e65105dc33eb98e9c7dc9ab5b3729180a0746d5995d2437befd93b265d9c` |
