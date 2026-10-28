# STEP 9 COMPLETE

**Accepted run_id:** `20261027_182648`  
**Timestamp:** `2026-10-27T12:56:48.931980+00:00`  
**Verdict:** `STEP 9: PASS`  

## TRAINING MAY START

All 10 pipeline smoke tests (T1 through T10) have PASSED. Training code, cross-validation runners, evaluation metrics, determinism, fold separation, and cryptographic registry guards are fully verified.

### Training Order (Pre-Registered Execution Sequence)

1. **Floor baselines:** Demographics (`age_at_index` + gender), Radiologic metadata (`view_position` + `is_portable`), and Combined floor.
2. **EHR-only on the full cohort:** Logistic Regression, Random Forest, XGBoost evaluated on all 99,710 cohort events across the 5×5 CV structure.
3. **EHR-only on the CXR subset:** Paired comparison control arm ($N = 16,458$ events), plus the Image Control Model (`EHR + view/portable`).
4. **CXR-only on frozen embeddings:** Logistic regression on frozen 1024-d DenseNet121 ImageNet embeddings.
5. **EHR+CXR fusion on identical events:** Primary early PCA fusion (EHR + 32 CXR PCA components fit inside training folds), evaluated against EHR-only on identical CXR-subset events.
6. **Masked fusion on all events:** Cohort-wide deployment evaluation ($N = 99,710$) with `cxr_present` indicator and native missingness handling.
7. **Sensitivity analyses, decision curves, and Value of Information (VoI):** 10 pre-registered sensitivity checks, net benefit across thresholds $p_t \in [0.02, 0.30]$, and VoI at $p_t \in \{0.05, 0.10, 0.15\}$.

### Key Check Results
```
CHECK T1 | condition: shuffled_labels_auroc_0.48_to_0.52_ci_contains_0.5_auprc_within_0.01_prev | measured: lr_mean_auc=0.4986, xgb_mean_auc=0.4915, lr_mean_prc=0.0917, prev=0.0910, ci_ok=True | status: PASS
CHECK T2 | condition: planted_ehr_recovered_auroc_0.70_pm_0.03_rank_top3 | measured: recovered_auc=0.7016, rank=1 | status: PASS
CHECK T3 | condition: planted_image_signal_cxr_and_fusion_auroc_gte_0.65 | measured: cxr_only_auc=1.0000, fusion_auc=0.6692 | status: PASS
CHECK T4 | condition: mismatched_keys_drops_auroc_to_0.50_pm_0.03 | measured: mismatched_cxr_auc=0.5001 | status: PASS
CHECK T5 | condition: determinism_identical_fold_hashes_and_pred_diff_lte_1e-7 | measured: hash_match=True, max_abs_diff=0.00e+00 | status: PASS
CHECK T6 | condition: fold_integrity_zero_subject_leakage_and_cxr_equals_full | measured: leakage=False, counts_ok=True, cxr_equals_full=True | status: PASS
CHECK T7 | condition: metric_correctness_auc_prc_net_benefit_and_bootstrap_reproducibility | measured: metrics_match=True, nb_diff=0.00e+00, boot_repro=True | status: PASS
CHECK T8 | condition: bootstrap_coverage_between_90_and_98_pct | measured: coverage=95.0% (190/200), time=37.7s | status: PASS
CHECK T9 | condition: pipeline_refuses_execution_on_tampered_plan_or_input_hash | measured: refuses_plan_tamper=True, refuses_registry_tamper=True | status: PASS
CHECK T10 | condition: paired_comparison_identical_note_id_sets_both_arms | measured: ehr_arm_count=3285, cxr_arm_count=3285, set_diff=0 | status: PASS
```

### Decisions Summary
- **D9.1:** PASS. All 10 smoke tests passed on initial execution without errors.
- **D9.2:** PASS. T8 bootstrap coverage verified at 95.0% within pre-registered 90-98% range.

## Frozen Step 9 Artifacts
| Relative Path | SHA256 Hash |
|---|---|
| `scripts/s09_pipeline.py` | `71d75e77354a8ffde8d01be5efe4ae2af8775cbe444529f3e315d941cc178ae5` |
| `scripts/s09_smoke_tests.py` | `91c30cb2a76ec643e34a8968d935115125e833092e114ac3e9a9f37074e351fd` |
| `cohort/smoke_tests_v1/decisions_step9.md` | `9c26a006b1871ac2ee5f64fde0f8895ff6032a88b966b38cbfd771cfdbda175a` |
| `cohort/smoke_tests_v1/master_report_v9.txt` | `beb7efc123839fafa92bbd879885c552da2e2b4806ce003cb23ad25d4c903421` |
