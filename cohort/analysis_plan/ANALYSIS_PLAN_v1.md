# CHTR Pre-CTPA Pulmonary Embolism Prediction: Pre-Registered Analysis Plan (v1)

**Date:** `2026-10-27`  
**Git Commit:** `5393073db539c72da1e9c95c81e4dde830bfc748`  
**Global Base Seed:** `20260924`  
**Status:** `LOCKED / FROZEN PRE-REGISTRATION`  
**Operational Directive:** `NO MODELS ARE TRAINED IN STEP 7. TRAINING STARTS ONLY AFTER STEP 9.`  

---

## 1. Executive Summary & Pre-Registration Mandate

This document constitutes the formal, immutable pre-registered statistical and machine learning analysis plan for the CHTR Pre-CTPA Pulmonary Embolism (PE) prediction study. In accordance with the project operating contract (`AGENT_MANUAL_CHTR_PREPROCESSING_v1.md`), this plan is locked prior to the execution of any model training (which is strictly barred until Step 9 smoke tests pass).

The primary scientific objective is to determine whether adding chest radiograph (CXR) visual representations to structured electronic health record (EHR) features yields a statistically significant improvement in discriminative performance (measured by Area Under the Precision-Recall Curve, AUPRC) for identifying acute PE prior to CT Pulmonary Angiography (CTPA), evaluated on identical events.

---

## 2. Pre-Registered Defaults Summary

| Section | Pre-Registered Default Specification |
|---|---|
| **Frozen inputs** | Names and SHA256 hashes of all v5 feature tables, modeling lists, folds, manifests, and code maps frozen in registry. CXR embeddings added as an addendum in Step 8 before fusion training. |
| **Cutoff and windows** | Offset 0 h primary. Offsets 1 h and 3 h as sensitivity buffers (co-primary if D6.4 had fired; D6.4 passed cleanly). Lab windows: 24 h acute, 72 h chronic. Strict `< cutoff` comparison everywhere. |
| **Primary hypothesis** | On identical 24 h CXR-subset events (N = 16,458), EHR+CXR AUPRC is higher than EHR-only AUPRC. Primary test statistic: the paired difference in pooled out-of-fold AUPRC, averaged over the 5 cross-validation repeats. |
| **Inference** | Paired subject-clustered bootstrap, B = 2,000 resamples at `subject_id` cluster level, percentile 95% CI on identical events. CIs come strictly from the bootstrap distribution, not from repeat spread. Exactly one primary test; all else is exploratory. |
| **Reporting rule for null** | If the 95% CI includes 0, report 'no evidence of gain', accompanied by the empirical minimum detectable effect (MDE). A null result is a valid and acceptable scientific finding. |
| **EHR feature set** | Primary: `v5_modeling_features_without_race.txt` (113 features, per D4.1, A14, D7.1). Sensitivity: `v5_modeling_features_with_race.txt` (118 features) as a labelled secondary sensitivity. |
| **Models** | (1) L2 Regularized Logistic Regression: C in {0.01, 0.03, 0.1, 0.3, 1}; median imputation, standardization, missing indicators for columns with > 5% missingness, all inside folds. (2) Random Forest: 500 trees, `max_depth` in {4, 8, None}, `min_samples_leaf` in {5, 20}, `max_features = 'sqrt'`. (3) XGBoost (`tree_method = 'hist'`, native NaN handling): `max_depth` in {2, 3, 4}, `learning_rate` in {0.03, 0.1}, `n_estimators` in {200, 400}, `min_child_weight` in {5, 20}, `subsample = 0.8`, `colsample_bytree = 0.8`, no class reweighting. |
| **Tuning** | Inner 3-fold subject-grouped CV inside each outer training fold, selecting hyperparameters by validation AUPRC. Nothing is tuned or selected on outer test folds. |
| **Floors** | Demographics (`age_at_index` + gender) and Radiologic metadata (`view_position` + `is_portable`) baselines included in every comparison. |
| **Image control** | A second EHR-only model with view position and portable metadata as covariates (`EHR + view/portable`). The multimodal EHR+CXR model must also beat this control to claim true image-content signal. |
| **CXR-only** | L2 Logistic Regression (C in {0.01, 0.03, 0.1, 0.3, 1}) trained directly on frozen 1024-d DenseNet121 embeddings; PCA is not applied. |
| **Fusion** | Primary: Selected EHR learner plus first 32 PCA components of DenseNet121 CXR embedding (PCA fit strictly inside training fold). Secondary (stacking): Inner-CV CXR-only out-of-fold prediction included as an auxiliary continuous feature. |
| **Masked fusion (all events)** | Evaluated on all 99,710 cohort events across the full 5x5 CV. CXR features set to NaN with a `cxr_present` indicator (XGBoost native NaN; Logistic Regression zero-fill + indicator). Report CXR-present and CXR-absent performance separately. |
| **Calibration** | Primary: No recalibration. Report calibration slope, intercept, Brier score, and reliability curves (10 deciles). Secondary: Platt scaling fit inside inner training folds. |
| **Thresholds** | Fixed operating points derived from training-fold predictions: Sensitivity >= 0.90 and >= 0.95. Report Specificity, PPV, NPV, and LR- at each fixed point. |
| **Decision curves & VoI** | Decision curve analysis across thresholds pt in [0.02, 0.30] (step 0.01). Strategies: Treat-all, Treat-none, EHR-only, EHR+CXR. Value of Information (VoI) = net benefit difference at pt in {0.05, 0.10, 0.15} with subject-clustered bootstrap 95% CIs. |
| **Sensitivity analyses** | Windows: 6 h, 72 h, 7 d (72 h and 7 d conditional on image presence; if absent, marked NOT RUN per D7.2); Buffers: 1 h, 3 h; Note-to-scan lag > 24 h excluded; `yy09` century boundary excluded; Equivocal CTPA excluded; One event per admission cluster; With/without `prior_pe_confirmed_event`; With/without sensitive complaints; Lab values only (no `_ordered` flags); Border-masked CXR embeddings (Step 8, E1 variant). |
| **Test split** | Evaluated and reported as a designated stratum (`is_frozen_test == 1`) and as the one-time final confirmation (D5.2). |
| **Seeds** | Deterministic formulas `GLOBAL_SEED + k` with component offsets k in {0, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000, 2000, 3000}. |
| **Deviations** | Every post-freeze modification must be logged in `deviations_log.md` with date, justification, and impact. Training scripts must assert match against `PLAN_HASH.txt` and registry input hashes. |

---

## 3. Frozen Input Artifacts

All modeling and evaluation scripts consume only the following frozen artifacts. Any discrepancy in SHA256 hashes halts execution immediately.

| Artifact Category | Relative File Path | SHA256 Digest | Status |
|---|---|---|---|
| Unencoded Features (0h primary Parquet) | `cohort/features_v5/ehr_features_v5_primary.parquet` | `ab3e3088b1e42b8b04e7196e7747d3ed03bb4fd04c29888699789a6b55edc40c` | FROZEN |
| Unencoded Features (0h primary CSV) | `cohort/features_v5/ehr_features_v5_primary.csv` | `0e6f146df5d4eda80274377b86c3cbaf064bfc256ef7a15d76e4744ead5c0d42` | FROZEN |
| Unencoded Features (1h buffer Parquet) | `cohort/features_v5/ehr_features_v5_buf1h.parquet` | `b62c392caf2106d5b7e49a288b2b1272b9b0a84c9a19a8e3f057bc29728d4216` | FROZEN |
| Unencoded Features (1h buffer CSV) | `cohort/features_v5/ehr_features_v5_buf1h.csv` | `9fe981f844453e715b5a811916958cc20576439693e17631e0e23d420eb5cc0b` | FROZEN |
| Unencoded Features (3h buffer Parquet) | `cohort/features_v5/ehr_features_v5_buf3h.parquet` | `54902b52fd46cb2856ce8fbf8f22f39aeee12b63a9ec30dbed9e1c658473f7f4` | FROZEN |
| Unencoded Features (3h buffer CSV) | `cohort/features_v5/ehr_features_v5_buf3h.csv` | `08531757a36332f4b0f2902df104a9bed5173ee03e6a5d7699220ff496a7558e` | FROZEN |
| Encoded Matrix (0h primary Parquet) | `cohort/features_v5/ehr_features_v5_encoded_0h.parquet` | `49496a3edc07a4fc7bd25e950d95d2e19535c49fc8773f1584ce1f949d0be5b9` | FROZEN |
| Encoded Matrix (0h primary alias) | `cohort/features_v5/ehr_features_v5_encoded_primary.parquet` | `49496a3edc07a4fc7bd25e950d95d2e19535c49fc8773f1584ce1f949d0be5b9` | FROZEN |
| Encoded Matrix (1h buffer Parquet) | `cohort/features_v5/ehr_features_v5_encoded_1h.parquet` | `c5feff8a69f297d93f2f591aa39a45f18eeb3d35d1f697f8093b7f73b912b6a1` | FROZEN |
| Encoded Matrix (3h buffer Parquet) | `cohort/features_v5/ehr_features_v5_encoded_3h.parquet` | `40545def595ad672e0638536ee188a4544b9666252f5d0cb544d09d376bbbfca` | FROZEN |
| Sensitivity Features Table (Prior PE) | `cohort/features_v5/sensitivity_features_v5.parquet` | `3cd1a1f8a25d28afc26b399c0f27f75dd2047687324f66a4efa3eacabc00613c` | FROZEN |
| Modeling Features (Primary without race) | `cohort/features_v5/v5_modeling_features_without_race.txt` | `6ab7bac462a8e23b0b5cab6b627e0f825d6b407c4bf4569af9ccf16e87d4c516` | FROZEN |
| Modeling Features (Sensitivity with race) | `cohort/features_v5/v5_modeling_features_with_race.txt` | `f8e6e8180f920ecb530a2319dc3cfbe009c0abaf294c616b41d73115bd68e971` | FROZEN |
| Data Dictionary | `cohort/features_v5/v5_data_dictionary.csv` | `55a2be4f76425caa7729bced37e387f84521e904cb14fa7ec1f45030978819a4` | FROZEN |
| Leakage Manifest | `cohort/features_v5/v5_leakage_manifest.csv` | `a37950b233102343475b2a38a41cdb87feeca308dc9cb2ad9b0d6924bc71cab1` | FROZEN |
| Evaluation Folds (Full cohort 5x5) | `cohort/eval_v1/cv_folds_full_5x5_v1.csv` | `0b2eeab8addd36a570b5090a93221a53e5d22b9f39ca00ca968f523088236ecc` | FROZEN |
| Evaluation Folds (CXR 24h paired 5x5) | `cohort/eval_v1/cv_folds_cxr_24h_5x5_v1.csv` | `1878ad0d68d418d58e5df3bf60ff81127850a578593622fc4fc38af54c33cde9` | FROZEN |
| Evaluation Folds (CXR 6h sensitivity 5x5) | `cohort/eval_v1/cv_folds_cxr_6h_5x5_v1.csv` | `f413d58908b7cec141da839d22653daf03573a0e7d8dd58a733f81f703ef53e1` | FROZEN |
| Evaluation Folds (CXR 72h sensitivity 5x5) | `cohort/eval_v1/cv_folds_cxr_72h_5x5_v1.csv` | `915e64b48bf6d4df29c1a6450199593f74e057b32adacc567b8b1070b3609388` | FROZEN |
| Evaluation Folds (CXR 7d sensitivity 5x5) | `cohort/eval_v1/cv_folds_cxr_7d_5x5_v1.csv` | `043a1e0953df39f05f44c22cd1731ee5a70fe602cf509a494823b650e5b7e444` | FROZEN |
| Base Cohort Table | `cohort/pe_cohort.csv` | `c6a6ed933ad0e0f46c1b7ae4d6266fec7f9037b668f90fd22b99ce7df01ee8c7` | FROZEN |
| Selected CXR Metadata (24h) | `cohort/pe_cxr_final_selection.csv` | `864dcbd7753d073454602ff1354249ae525605adff15896084c19219b93c1247` | FROZEN |
| Selected CXR Metadata (6h) | `cohort/pe_cxr_final_selection_6h.csv` | `86bef811575dc1d0901803686964cd8971329bf2e7ae3982359cddd64f42ae75` | FROZEN |
| Selected CXR Metadata (72h) | `cohort/pe_cxr_final_selection_72h.csv` | `00044a738903aa68406c0786d85fd2da079cc6cd0f9aff23438d9c3912b201c9` | FROZEN |
| Selected CXR Metadata (7d) | `cohort/pe_cxr_final_selection_7d.csv` | `9d4e9b2588a2091728c839df52d31e5ba7a4eb32340751d351540e9abea1ebf7` | FROZEN |
| ICD Group Code Map (Step 2) | `cohort/enrichment_v1/step2/icd_group_map_v1.csv` | `6009c43298804285fdfbe8975aeb1b5e08ff06db038d7b309ac7176e408f133a` | FROZEN |
| Surgery Code Map (Step 2) | `cohort/enrichment_v1/step2/surgery_code_map_v1.csv` | `864513de5377e530adf2127164f70e229aba9c68fb5d227cafd1ba38555b1973` | FROZEN |
| Lab Cleaning Rules (Step 2) | `cohort/enrichment_v1/step2/lab_cleaning_rules_v1.json` | `9a1fd0db471c877804465049fd2bc68381dc06b986995ce501ddd5929475608b` | FROZEN |
| Univariate Signal Table (Step 6) | `cohort/canaries_v1/v5_univariate_signal.csv` | `178739774825c33d625224ff1b7e51ab71500441223c1b3528185983493d70d5` | FROZEN |
| Canaries Master Report (Step 6) | `cohort/canaries_v1/master_report_v6.txt` | `a53f15dc97a8d40474e2bb54db757b444b411fb14edc10404ee592bcc91e2628` | FROZEN |

> [!NOTE]
> Chest radiograph image embeddings (`cohort/cxr_embeddings_v1/cxr_embeddings_densenet121_e0.parquet` and `...e1.parquet`) will be produced in Step 8. Their hashes will be verified and appended to the registry and cited in an addendum before any fusion training commences.

---

## 4. Cohort Definitions, Index Times, and Windows

### 4.1 Index Time & Temporal Anchor
- **Anchor Event:** Qualifying CTPA examination identified in MIMIC-IV-Ext-PE (`pe_cohort.csv`, N = 99,710 events across 61,481 subjects).
- **Index Timestamp:** Ext-PE report `charttime`, parsed using `scripts/ext_pe_time.py` (mapping two-digit years: YY <= 09 -> 2200 + YY; YY >= 10 -> 2100 + YY).
- **Cutoff Time:** `cutoff = index_time - offset`, where offset in {0 h, 1 h, 3 h}.
- **Temporal Inequality:** Strict `< cutoff` applied uniformly across all data domains. No data timestamped `>= cutoff` is ever accessible.

### 4.2 Lookback Windows
1. **Acute Laboratory Window (24 hours):** Measurements within `[cutoff - 24 h, cutoff)`. Analytes: D-dimer, troponin T, NT-proBNP, lactate, arterial pH, pCO2, base excess.
2. **Chronic / Stability Laboratory Window (72 hours):** Measurements within `[cutoff - 72 h, cutoff)`. Analytes: Serum creatinine, hemoglobin, hematocrit, platelets, white blood cell count, serum bicarbonate.
3. **Emergency Department Window:** Primary linkage to ED stay containing the cutoff; secondary to most recent same-admission stay with `outtime < cutoff`; tertiary to same-subject stay with `outtime` within 24 h prior to cutoff. Any stay with `intime >= cutoff` is excluded.
4. **Prior Inpatient History Window:** Prior completed inpatient admissions for the same subject with `dischtime < cutoff` and `hadm_id != current hadm_id`. Events during the current hospitalization are excluded by design to prevent intra-admission leakage.
5. **Outpatient Medical Record (OMR) Window:** Prior outpatient measurements (BMI, blood pressure) strictly `< cutoff`.
6. **Chest Radiograph Eligibility Window:** Frontal CXR (AP or PA view) acquired within `[cutoff - 24 h, cutoff)`. Closest CXR prior to cutoff selected. Sensitivity windows: 6 h, 72 h, 7 d.

---

## 5. Primary Hypothesis & Statistical Inference Protocol

### 5.1 Primary Hypothesis
On the identical 24 h CXR-subset events ($N = 16,458$ events; prevalence = $8.99\%$), the multimodal EHR+CXR model achieves a higher Area Under the Precision-Recall Curve (AUPRC) than the optimal EHR-only model.

### 5.2 Primary Test Statistic
The primary test statistic is the paired difference in pooled out-of-fold AUPRC, averaged across the 5 outer cross-validation repeats:

$$\Delta \text{AUPRC} = \frac{1}{5} \sum_{r=1}^5 \left( \text{AUPRC}_{\text{EHR+CXR}}^{(r)} - \text{AUPRC}_{\text{EHR-only}}^{(r)} \right)$$

Both models are evaluated on identical test-fold events for each repeat.

### 5.3 Inferential Framework
- **Resampling Scheme:** Paired subject-clustered bootstrap with $B = 2,000$ iterations.
- **Cluster Unit:** `subject_id`. Resampling with replacement occurs at the patient level so that all events belonging to a resampled patient are retained together, preserving intra-subject correlation.
- **Confidence Intervals:** Percentile 95% bootstrap confidence interval: $[\Delta_{0.025}, \Delta_{0.975}]$.
- **P-value Calculation:** Two-tailed empirical bootstrap p-value: $p = 2 \times \min\left( \frac{1}{B} \sum_{b=1}^B \mathbb{I}(\Delta^{(b)} \le 0), \frac{1}{B} \sum_{b=1}^B \mathbb{I}(\Delta^{(b)} \ge 0) \right)$.
- **Multiplicity Control:** Exactly ONE primary hypothesis test is specified. All subgroup, stratum, and sensitivity analyses are designated as exploratory secondary analyses.

### 5.4 Pre-Registered Null Reporting Rule
If the 95% bootstrap confidence interval includes zero ($\Delta_{0.025} \le 0 \le \Delta_{0.975}$), the trial outcome is formally reported as:
> *'No evidence of incremental discriminative gain from chest radiograph visual features over structured EHR features alone.'*
The empirical minimum detectable effect (MDE), defined as $1.96 \times \text{SE}_{\text{boot}}$, must be reported. A null finding is explicitly treated as a valid, publishable scientific conclusion.

---

## 6. Feature Sets & Modeling Specifications

### 6.1 EHR Feature Sets
1. **Primary Feature Set (without race):** Defined in `cohort/features_v5/v5_modeling_features_without_race.txt` (113 features across 8 clinical domains: ED triage, ED vitals, ED medications, chief complaints, prior history, OMR, laboratory analytes, prior CTPA history). Governed by D4.1, A14, and D7.1.
2. **Sensitivity Feature Set (with race):** Defined in `cohort/features_v5/v5_modeling_features_with_race.txt` (118 features: includes 5 one-hot race indicators: `race_group_white`, `race_group_black`, `race_group_hispanic`, `race_group_asian`, `race_group_other`). Reported strictly as a labelled sensitivity.

### 6.2 Candidate Model Architectures & Search Grids
All models are tuned strictly inside outer training folds using inner 3-fold subject-grouped cross-validation, selecting the parameter configuration that maximizes validation AUPRC.

#### Model 1: L2 Regularized Logistic Regression
- **Pre-processing inside fold:** Continuous features imputed with median; standard scaler fit on training fold; missingness binary indicators added for features with > 5% missingness in training fold.
- **Penalty:** L2 (Ridge).
- **Grid:** $C \in \{0.01, 0.03, 0.1, 0.3, 1.0\}$.
- **Solver:** `lbfgs`, `max_iter = 1000`.

#### Model 2: Random Forest Classifier
- **Pre-processing:** Median imputation inside fold.
- **Estimators:** 500 decision trees.
- **Grid:**
  - `max_depth` $\in \{4, 8, \text{None}\}$
  - `min_samples_leaf` $\in \{5, 20\}$
  - `max_features` = `'sqrt'`

#### Model 3: Gradient Boosted Trees (XGBoost)
- **Implementation:** `xgboost.XGBClassifier(tree_method='hist')` with native missing-value handling.
- **Grid:**
  - `max_depth` $\in \{2, 3, 4\}$
  - `learning_rate` $\in \{0.03, 0.1\}$
  - `n_estimators` $\in \{200, 400\}$
  - `min_child_weight` $\in \{5, 20\}$
  - `subsample` = 0.8
  - `colsample_bytree` = 0.8
  - `scale_pos_weight` = 1.0 (no class reweighting).

---

## 7. Baselines, Controls, and CXR Modeling

### 7.1 Floor Baselines
1. **Demographics Floor:** Logistic regression fit on `age_at_index` and gender binary indicator (`gender_male`).
2. **Radiologic Metadata Floor:** Logistic regression fit on `view_position_ap`, `view_position_pa`, and `is_portable`.
3. **Combined Floor:** Demographics + Radiologic metadata.

### 7.2 Image Control Model
To ensure that observed multimodal gains reflect actual radiological image signal rather than radiographic triage shortcuts (e.g., portable AP films indicating acutely decompensating patients), an **Image Control Model** is pre-registered:
$$\text{Control} = \text{EHR} + \text{view\_position} + \text{is\_portable}$$
The multimodal EHR+CXR model must demonstrate a statistically significant gain over this Image Control model ($p < 0.05$) to substantiate any claim of visual diagnostic content.

### 7.3 CXR-Only Model
- **Input:** Frozen 1024-dimensional DenseNet121 ImageNet embeddings (`cohort/cxr_embeddings_v1/cxr_embeddings_densenet121_e0.parquet`).
- **Model:** L2 Logistic Regression ($C \in \{0.01, 0.03, 0.1, 0.3, 1.0\}$). Dimensionality reduction (PCA) is not applied to the CXR-only baseline.

---

## 8. Multimodal Fusion Architectures

### 8.1 Primary Multimodal Architecture: Early PCA Fusion
- **CXR Representation:** The 1024-dimensional DenseNet121 embedding is projected onto its first 32 principal components.
- **Leakage Guard:** PCA is fit strictly on the training fold (never on test or outer folds) and applied to test fold.
- **Classifier:** The optimal EHR learner (selected via inner CV) trained on concatenated features: $[\mathbf{x}_{\text{EHR}}, \mathbf{z}_{\text{PCA32}}]$.

### 8.2 Secondary Multimodal Architecture: Inner-CV Stacking
- In each outer training fold, an inner 3-fold CV is executed to generate out-of-fold CXR-only predicted probabilities $\hat{p}_{\text{CXR}}$.
- The continuous scalar $\hat{p}_{\text{CXR}}$ is appended as an auxiliary feature to $\mathbf{x}_{\text{EHR}}$.
- The outer EHR learner is trained on $[\mathbf{x}_{\text{EHR}}, \hat{p}_{\text{CXR}}]$.

### 8.3 Masked Fusion on the Full Cohort (N = 99,710)
To evaluate deployment across all clinical encounters (regardless of CXR availability):
- For events without an eligible 24 h CXR ($N = 83,252$), CXR embedding features are set to `NaN` and `cxr_present = 0`.
- For events with an eligible CXR ($N = 16,458$), CXR embedding features are populated and `cxr_present = 1`.
- Handling:
  - XGBoost: Evaluated directly via native missing-value routing.
  - Logistic Regression: Missing CXR features are imputed with 0, and the binary `cxr_present` indicator is included.
- Performance metrics (AUPRC, AUROC, Brier score) reported for:
  1. Overall full cohort ($N = 99,710$).
  2. CXR-present stratum ($N = 16,458$).
  3. CXR-absent stratum ($N = 83,252$).

---

## 9. Model Calibration, Thresholds, and Decision Curves

### 9.1 Calibration
- **Primary:** Raw model probabilities evaluated without recalibration. Report calibration slope, calibration intercept, Brier score, and decile reliability diagrams.
- **Secondary:** Platt scaling (univariate logistic calibration) fit on inner validation folds reported as a labelled secondary analysis.

### 9.2 Pre-Specified Clinical Operating Thresholds
Decision thresholds $\tau$ are determined empirically from outer training fold predictions to achieve targeted sensitivities:
1. **High-Sensitivity Rule-Out Point:** Sensitivity $\ge 0.95$.
2. **Standard Clinical Rule-Out Point:** Sensitivity $\ge 0.90$.
At each threshold, test fold performance is reported for: Specificity, Positive Predictive Value (PPV), Negative Predictive Value (NPV), and Negative Likelihood Ratio (LR-).

### 9.3 Decision Curve Analysis & Value of Information (VoI)
- **Threshold Range:** $p_t \in [0.02, 0.30]$ in steps of 0.01.
- **Net Benefit Formula:**
$$\text{Net Benefit}(p_t) = \frac{\text{TP}}{N} - \frac{\text{FP}}{N} \left( \frac{p_t}{1 - p_t} \right)$$
- **Strategies Compared:** Treat All, Treat None, EHR-Only Model, EHR+CXR Multimodal Model.
- **Value of Information:** Incremental Net Benefit $\Delta \text{NB}(p_t) = \text{Net Benefit}_{\text{EHR+CXR}}(p_t) - \text{Net Benefit}_{\text{EHR}}(p_t)$ evaluated at benchmark thresholds $p_t \in \{0.05, 0.10, 0.15\}$, with subject-clustered bootstrap 95% CIs.

---

## 10. Sensitivity Analyses

The following sensitivity analyses are formally pre-registered to test pipeline robustness:
1. **Cutoff Buffers (1 h and 3 h):** Repeat model training and evaluation using 1 h and 3 h pre-index tables (`ehr_features_v5_encoded_1h.parquet`, `..._3h.parquet`).
2. **CXR Eligibility Windows (6 h, 72 h, 7 d):** Evaluate paired multimodal models on subsets defined in `cv_folds_cxr_6h_5x5_v1.csv`, `..._72h...`, `..._7d...`. (Note per D7.2: 72 h and 7 d analyses require targeted image downloads; if image files are not downloaded, marked NOT RUN with reason).
3. **Exclusion of Note Lag > 24 h:** Exclude events where CTPA report charttime exceeds scan time by > 24 hours.
4. **Century Boundary Ambiguity:** Exclude all events occurring in study year `yy09` (2209/2109 mapping sensitivity).
5. **Equivocal Label Handling:** Compare primary handling (equivocal treated as negative) against complete exclusion of equivocal events.
6. **Admission Clustered Sampling:** Evaluate models on a subsample retaining exactly one randomly selected event per hospital admission cluster / subject.
7. **Prior Confirmed PE History:** Evaluate models including the `prior_pe_confirmed_event` feature from `sensitivity_features_v5.parquet`.
8. **Chief Complaint Sensitivity:** Compare primary model against model excluding events with sensitive complaints flagged in `v3_sensitive_complaint_events.csv`.
9. **Lab Ordering Pattern Sensitivity:** Re-evaluate laboratory models using only quantitative lab values, setting all binary `_ordered` flags to 0.
10. **CXR Border Masking Sensitivity:** Multimodal fusion re-evaluated using the border-masked embedding variant (Step 8, E1 variant) to rule out lead-letter / marker artifacts.

---

## 11. Role of Evaluation Folds & Frozen Test Split

1. **Cross-Validation Framework:** 5 repeats of 5-fold cross-validation ($5 \times 5$ CV = 25 distinct outer folds), partitioned with zero patient overlap (`cv_folds_full_5x5_v1.csv` and `cv_folds_cxr_24h_5x5_v1.csv`).
2. **Frozen Test Split Role (D5.2):** Primary model discrimination and CI estimation are computed via outer cross-validation across all events, where nested tuning inside training folds guarantees unbiased predictions. The frozen test split ($N = 19,942$ events, $N_{\text{pos}} = 1,787$, designated by `is_frozen_test == 1` in `cv_folds_full_5x5_v1.csv`) is reported as a designated evaluation stratum and used for the one-time final confirmation.

---

## 12. Complete Seed Specification

All random processes derive deterministically from `GLOBAL_SEED = 20260924` using the formula `seed = GLOBAL_SEED + k`:

| Component / Pipeline Stage | Seed Formula | Evaluated Seed |
|---|---|---|
| **Fold Partitioning (Step 5)** | `GLOBAL_SEED + 0` | `20260924` |
| **Floor Baseline Models** | `GLOBAL_SEED + 100` | `20261024` |
| **Logistic Regression Primary Outer Models** | `GLOBAL_SEED + 200 + fold_idx` | `20261124 - 20261148` |
| **Random Forest Outer Models** | `GLOBAL_SEED + 300 + fold_idx` | `20261224 - 20261248` |
| **XGBoost Outer Models** | `GLOBAL_SEED + 400 + fold_idx` | `20261324 - 20261348` |
| **Inner 3-Fold Tuning Splits** | `GLOBAL_SEED + 500 + fold_idx` | `20261424 - 20261448` |
| **CXR-Only Models** | `GLOBAL_SEED + 600 + fold_idx` | `20261524 - 20261548` |
| **Multimodal Early PCA Fusion Models** | `GLOBAL_SEED + 700 + fold_idx` | `20261624 - 20261648` |
| **Multimodal Stacking Models** | `GLOBAL_SEED + 800 + fold_idx` | `20261724 - 20261748` |
| **Masked Full Cohort Models** | `GLOBAL_SEED + 900 + fold_idx` | `20261824 - 20261848` |
| **Sensitivity Analysis Models** | `GLOBAL_SEED + 1000 + k_sens` | `20261924 + ...` |
| **Primary Subject-Clustered Bootstrap** | `GLOBAL_SEED + 2000` | `20262924` |
| **Decision Curve & VoI Bootstrap** | `GLOBAL_SEED + 3000` | `20263924` |

---

## 13. Pre-Freeze Decisions & Post-Freeze Deviation Protocol

### 13.1 Pre-Freeze Decisions (Step 7)
- **D7.1 (Race in primary model):** Per D4.1 and D7.1, Step 6 demonstrated that race features have no leakage signal (univariate AUROCs ~0.508) and no clinical or temporal justification for inclusion in the primary triage algorithm. Therefore, **primary model is without race** (`v5_modeling_features_without_race.txt`), and the model with race (`v5_modeling_features_with_race.txt`) is retained strictly as a labelled sensitivity.
- **D7.2 (Impossible defaults):** CXR sensitivity windows for 72 h and 7 d are pre-registered conditionally. If full image sets for 72 h and 7 d are not downloaded locally, those two specific analyses will be recorded as 'NOT RUN' with explicit rationale, rather than modifying pre-registered code silently.
- **D7.3 (Step 6 conflicts):** All Step 6 canary checks passed without exception (D6.1 null calibration passed, D6.2 no leakage passed, D6.3 buffer drop 0.0415 <= 0.05, D6.4 post-decision lab rate clean). No Step 6 result forces any modification to pre-registered defaults.

### 13.2 Post-Freeze Deviation Governance
Once this document is hashed and locked in `PLAN_HASH.txt`, no changes may be made to the modeling choices or hypotheses. Any emergency modification must be formally appended to `cohort/analysis_plan/deviations_log.md` with:
1. Timestamp and git commit.
2. Rationale for deviation.
3. Expected impact on primary and secondary endpoints.

Training scripts implemented in subsequent steps must programmatically verify that `PLAN_HASH.txt` matches `ANALYSIS_PLAN_v1.md` and that all registered frozen input hashes match on disk before executing.

