# STEP 7 COMPLETE

**Accepted run_id:** `20261027_173708`  
**Timestamp:** `2026-10-27T12:07:08.724053+00:00`  
**Verdict:** `STEP 7: PASS`  

## Summary of Frozen Pre-Registered Analysis Plan

- **Plan Document:** `cohort/analysis_plan/ANALYSIS_PLAN_v1.md` (SHA256: `8431ad95ea53eaf886f26810bd226a1ca7f7a9f8f8c60c6665de4d066944c1ab`)
- **Git Commit Hash:** `5393073db539c72da1e9c95c81e4dde830bfc748`
- **Global Base Seed:** `20260924`
- **Primary Endpoint:** Paired difference in out-of-fold pooled AUPRC (EHR+CXR vs EHR-only) on identical 24 h CXR-subset events (N = 16,458).
- **Inference:** Paired subject-clustered bootstrap ($B = 2,000$ iterations) with percentile 95% confidence intervals.
- **Null Reporting Rule:** If 95% CI includes 0, report 'no evidence of gain' alongside minimum detectable effect (MDE).
- **Feature Sets:** Primary is without race (113 features); with-race is a labelled sensitivity (118 features).
- **Models & Tuning:** L2 Logistic Regression, Random Forest, XGBoost. Hyperparameters tuned strictly inside outer training folds via inner 3-fold subject-grouped CV.
- **Controls & Fusion:** Age+sex and view+portable floors; Image Control Model (`EHR + view/portable`); CXR-only baseline; Primary early PCA fusion (32 components); Secondary stacking fusion.
- **Cohort-Wide Masked Fusion:** Evaluated on all 99,710 cohort events (with `cxr_present` indicator and native NaN handling).
- **Mandate:** **NO MODELS ARE TRAINED IN STEP 7. TRAINING STARTS ONLY AFTER STEP 9.**

### Key Check Results
```
CHECK 7.1 | condition: analysis_plan_v1_contains_all_required_sections | measured: missing_sections=[] | status: PASS
CHECK 7.2 | condition: plan_hash_records_sha256_date_commit | measured: sha256_len=64, commit_len=40, valid=True | status: PASS
CHECK 7.3 | condition: frozen_input_hashes_match_registry | measured: total_checked=30, mismatches=0 | status: PASS
CHECK 7.4 | condition: no_models_trained_in_step_7 | measured: models_trained=0 | status: PASS
CHECK 7.5 | condition: decisions_d7_1_to_d7_3_evaluated | measured: outcomes=D7.1_PASS, D7.2_PASS, D7.3_PASS | status: PASS
```

### Decisions Summary
- **D7.1:** PASS. Primary feature set excludes race (`v5_modeling_features_without_race.txt`); with-race is a labelled sensitivity.
- **D7.2:** PASS. 72 h and 7 d CXR sensitivity analyses are conditional on image availability; marked NOT RUN if image files are not downloaded.
- **D7.3:** PASS. All pre-registered defaults confirmed consistent with Step 6 canary checks; zero conflicts.

## Frozen Step 7 Artifacts
| Relative Path | SHA256 Hash |
|---|---|
| `scripts/s07_freeze_analysis_plan.py` | `7010f947533cab99500dd4f3c2fb23283e746d15f4b1ac52657751c443f46208` |
| `cohort/analysis_plan/ANALYSIS_PLAN_v1.md` | `8431ad95ea53eaf886f26810bd226a1ca7f7a9f8f8c60c6665de4d066944c1ab` |
| `cohort/analysis_plan/PLAN_HASH.txt` | `32be0b42def0a94f1d6c73511e02dbc367e8ec283e4ac435fcc4e97f9071f94f` |
| `cohort/analysis_plan/decisions_step7.md` | `ea1d132ffd42bb7f487fb4ce2b5b2dfeaf81c37acce9dd3b1002a9674ab83353` |
| `cohort/analysis_plan/master_report_v7.txt` | `bba752a0f67bb7a1af14a334d3b644e9d6840f13d4ce647b509bc10c0fa72c5d` |
