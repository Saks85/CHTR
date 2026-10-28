# CHTR Pre-CTPA PE Prediction: Agent Operating Manual (v1)

**Save as:** `F:\CHTR\CODE\docs\AGENT_MANUAL_CHTR_PREPROCESSING_v1.md` (new file).
**Purpose:** let the IDE agent complete all preprocessing, from Stage 2 verification to the pipeline smoke tests, by making decisions itself under pre-registered rules. It stops only when a STOP condition in Section 2.4 fires.
**Audience:** the IDE coding agent (primary) and the human owner (reviewer).

---

## 0. How to use this manual

The human runs one step per agent session. Paste this launch prompt, changing N:

```
Read F:\CHTR\CODE\docs\AGENT_MANUAL_CHTR_PREPROCESSING_v1.md completely before doing anything.
Execute STEP N only, and do not start STEP N+1.
Follow Section 2 (operating contract) exactly.
Make every decision with the decision rules inside the step, and log each one in the step's decisions file.
Ask me a question only if a STOP condition in Section 2.4 fires.
At the end, write STEP_N_COMPLETE.md and the summary described in the step, then stop.
```

Sequence: **Step 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9.** Step 1 is already done. Each step starts by verifying the previous step's `STEP_(N-1)_COMPLETE.md` and the file hashes it lists. Training begins only after Step 9 passes.

---

## 1. Project brief and state of play

**Project:** *Pre-CTPA Acute Pulmonary Embolism (PE) Prediction Using Multimodal EHR and Chest X-Ray (CXR) Fusion* (Centre of Excellence in Health Care Technology Research).

**Clinical question:** for a patient about to get a CT pulmonary angiogram (CTPA), estimate the probability of acute PE before the scan, using only information that existed before it.

**Scientific question:** does adding a recent pre-CTPA chest X-ray to structured EHR data improve PE prediction compared with EHR alone? A small or null gain is a legitimate, reportable result.

**Designs:**
- (a) EHR-only on all 19,942 events.
- (b) Paired EHR-only vs EHR+CXR on the CXR-eligible subset. **This is the primary comparison.**
- (c) Masked-CXR fusion on all events, evaluated separately for CXR-present and CXR-absent.
- (d) CXR-only on the CXR subset.
- Primary CXR window = 24 h. 6 h, 72 h and 7 d are sensitivity analyses.

**Data:** MIMIC-IV-Ext-PE (cohort and labels), MIMIC-IV 3.1 (`hosp`), MIMIC-IV-ED 2.2, MIMIC-CXR-JPG (metadata plus the selected JPEGs only).

### 1.1 What is already done (do not redo)

| Item | State |
|---|---|
| Cohort | 19,942 CTPA events, 15,875 patients. Positives (Acute + Subsegmental) 1,591 (7.98%). `pe_cohort.csv` unchanged and v3-correct. |
| Timestamps | v3 rule via `scripts\ext_pe_time.py`. 12 `yy09` events flagged. `ctpa_time` is the note `charttime`, not a scan time. |
| CXR subset (24 h) | 3,285 events, 299 positives. Frozen split in `ehr_features.csv`: train 2,294 / val 485 / test 506. 3,284 unique JPEGs present. |
| Floor baselines (validation) | age+sex AUROC 0.527; view+portable AUROC 0.517. Both are chance. |
| Stage 1 audit | History, OMR, ED linkage and lab availability audited. |
| ED table | `ehr_features_v4c` (19,942 rows, 64 columns): ED coverage 11,646 (58.40%); link types 8,165 containing / 3,465 same-hadm prior / 16 same-subject-24h. `ed_stay_present` is fixed in v4c. ED-absent rows are NaN in every ED-derived column. `race` and `arrival_transport` are 0% NaN among ED-present events. `note_id`, `pe_label` and `split` match v3 row-wise. `home_med_*` has 2,606 NaN among ED-present events and `ed_med_*` has 0. |
| Labs | `labs_cohort_filtered.parquet` extracted. Event-level coverage was measured at cutoffs 0, 1 and 3 h (targets in Step 3E). |

### 1.2 Open issues carried into Step 2

1. A fresh two-sided audit (seed 271828, n = 300) found 58 `home_med_*` mismatches (respiratory 17, other chronic 12, analgesic non-opioid 10, GI 10, psychotropic 5, cardiovascular 2, diabetes 1, opioid 1). Cause and direction are unknown. The earlier "0 mismatches" audit is unproven.
2. The report said both "stay_id NOT RUN" and "stay_id_mismatches=0".
3. Medication no-row counts differ from Stage 1 by +9 (medrecon 2,606 vs 2,597) and +10 (pyxis 3,702 vs 3,692), unexplained.
4. Vitals ranges, `pain` handling and `ed_last_rhythm` are unresolved.
5. Lab censoring ("<" and ">" values), plausibility limits and the ICD and surgery code lists are unresolved.
6. The report contained duplicated blocks and "PASS" lines based on line counts.
7. Rule v3 for sensitive complaints is needed.

---

## 2. Operating contract (applies to every step)

### 2.1 Non-negotiable principles

1. Unit of analysis is the **CTPA event** (`note_id`), never the patient.
2. **No temporal leakage.** Every feature uses data strictly before the cutoff. Labs need `storetime < cutoff` and `charttime < cutoff`.
3. **Never use** CTPA or CXR report text, the PE label, the Ext-PE note `storetime`, or any lag as a feature, an eligibility rule or a filter.
4. Patient-level splits only.
5. Deterministic. One global seed: `scripts\audit_config.py::GLOBAL_SEED`. Derive sub-seeds as `GLOBAL_SEED + k`, and log `k`.
6. All timestamps go through `scripts\ext_pe_time.py` (import it, never re-implement).
7. Never upload credentialed MIMIC data (including images) to third-party services, cloud GPUs, LLM APIs or BigQuery. Never ask for or store PhysioNet credentials.
8. Reports contain aggregate counts only, with no free-text complaint strings and no note text.
9. Metrics are AUPRC (primary), AUROC, calibration, sensitivity/specificity at fixed thresholds, bootstrap CIs and decision curves. Never raw accuracy (prevalence about 8%).

### 2.2 Anti-damage protocol

| ID | Rule |
|---|---|
| P1 | **Never modify, overwrite or delete any existing file.** New files only, with a version suffix. |
| P2 | Write only to the step's allowed folders (listed in each step) and to new files named `scripts\sNN_*.py`. |
| P3 | `cohort\FROZEN_REGISTRY.csv` (columns: `path, sha256, created_by_step, frozen_at_iso`) is created in Step 2 and appended after every step. At the start of every step, recompute every registered hash. **Any mismatch is STOP S1.** |
| P4 | Each step writes into `...\runs\<run_id>\` where `run_id = YYYYMMDD_HHMMSS`. A rerun creates a new run folder and never appends to an old report. `STEP_N_COMPLETE.md` names the one accepted run. |
| P5 | Fix bugs only in the **new** script of the current step. Every fix is recorded in the decisions file as: symptom, root cause, change made, evidence that the fix works. |
| P6 | **An audit script may be changed after a mismatch only with a written root-cause trace** (which side is wrong and why, shown with counts). Never loosen a tolerance to make a check pass. |
| P7 | Regression rule: when a new builder reproduces an older table, all unchanged columns must match the older table exactly (numeric equality for floats, tolerance 1e-9). Every difference must be a documented, intended change. |

### 2.3 Anti-hallucination protocol

| ID | Rule |
|---|---|
| H1 | **Every number in a report is printed by code** into the report file by the script. Never type, recall, estimate or round by hand. |
| H2 | Anything not run is written as `NOT RUN: <reason>`. Never write "expected", "should" or "likely" in place of a result. |
| H3 | Every check is one line produced by code: `CHECK <id> \| condition: <text> \| measured: <value> \| status: PASS/FAIL/NOT RUN`. The status is computed by the script from the measured value. **A line count, "file exists", or a bare `True` is never a condition.** |
| H4 | The summary pasted into chat must be copied verbatim from the report or summary file, not rewritten. |
| H5 | If two lines in one report contradict each other, the step fails until the contradiction is resolved and explained. |
| H6 | Report header states: step, run_id, ISO timestamp, input table name and sha256, script sha256. |
| H7 | No duplicated blocks. Each check appears once per run. |
| H8 | An independent re-derivation must not import any function from the builder it checks. It may import only shared infrastructure: `ext_pe_time.py`, `audit_config.py` and the frozen code-map files. |

### 2.4 Decision classes and STOP conditions

Every decision is one of three kinds:
- **Pre-approved**: listed in Appendix A. Apply it without asking.
- **Rule-based**: the step gives evidence to print and a rule. Apply the rule and log the decision.
- **STOP**: only these cases:

| ID | Condition |
|---|---|
| S1 | The next action would modify, overwrite or delete an existing file, or a registry hash mismatches. |
| S2 | A feature has univariate AUROC > 0.85 on development patients and timing evidence cannot clear it. |
| S3 | A leakage assertion fails (source time ≥ cutoff) and is not traced to an audit-side bug. |
| S4 | A decision would require reading `pe_label` to choose a rule, outside the uses explicitly allowed in a step. |
| S5 | An independent re-derivation mismatch persists after root-cause tracing. |
| S6 | A situation that no rule covers and that changes the semantics of features for more than 5% of events, or any primary-analysis choice. |
| S7 | Free disk on F: is below 8 GB, or a step would need network access to credentialed data. |
| S8 | A required external file (model weights, manifest) is missing and one attempt to locate it fails. |
| S9 | The same sub-task fails twice in a row. Do not try a third approach. |

When a STOP fires: write `STOP_<step>_<id>.md` containing what fired, the evidence (counts), two options A and B, and the recommended option with the reason. Then end the session.

### 2.5 Decision log format

Each step writes `decisions_stepN.md` with one row per decision:

`| ID | Question | Evidence (printed value) | Rule applied | Outcome | Reversible until Step 7? |`

Decisions flagged **Non-blocking review** go in a final table titled "Review queue" so the owner can audit them later without blocking progress.

### 2.6 Label-blindness rule

`pe_label` may be read only for: (a) the explicitly labelled "positive rate" report lines, computed after a rule is frozen; (b) Step 5 stratified folds; (c) Step 6 canaries, on development patients only (`split != 'test'`); (d) Step 9 smoke tests. Cleaning limits, code maps, regex rules and drop decisions are all label-free. **Dropping a feature for weak signal is not allowed. Dropping for leakage is.**

### 2.7 Folder and naming map

| Step | Allowed output folder | Scripts |
|---|---|---|
| 2 | `cohort\enrichment_v1\step2\` | `scripts\s02_*.py`, `scripts\complaint_rules_v3.py` |
| 3, 4 | `cohort\features_v5\` | `scripts\s03_*.py`, `scripts\s04_*.py` |
| 5 | `cohort\eval_v1\` | `scripts\s05_*.py` |
| 6 | `cohort\canaries_v1\` | `scripts\s06_*.py` |
| 7 | `cohort\analysis_plan\` | none |
| 8 | `cohort\cxr_embeddings_v1\` | `scripts\s08_*.py` |
| 9 | `cohort\smoke_tests_v1\` | `scripts\s09_*.py` |

Audit-only, keyed files (columns limited to `note_id` plus codes or numbers, no text) are allowed under `<step folder>\audit_only\`. They must never appear in any modeling list.

---

## 3. Frozen parameters

| Parameter | Value |
|---|---|
| Index time | Ext-PE `charttime` (parsed with the shared parser). Cutoff = index time − offset. |
| Cutoff offsets | **0 h (primary)**, 1 h, 3 h (sensitivity). Applied identically to ED, labs, history, OMR, prior-CTPA and CXR eligibility. |
| Comparison | strict `<` everywhere. |
| Lab windows | 24 h: D-dimer, troponin T, NT-proBNP, lactate, pH, pCO2, base excess. 72 h: creatinine, hemoglobin, hematocrit, platelets, WBC, bicarbonate. |
| Prior admission | same subject, `hadm_id` ≠ the event's `hadm_id`, `dischtime < cutoff`. Nothing from the current admission is used. |
| NaN semantics | "No prior admission" = unknown, so history flags are NaN. ED-absent = NaN. A lab never ordered = value NaN with `ordered = 0`. |
| ED linkage | 1) stay containing the cutoff; 2) most recent same-`hadm_id` stay with `outtime < cutoff`; 3) most recent same-subject stay with `outtime` within 24 h before the cutoff. Never a stay with `intime ≥ cutoff`. Never `edstays.disposition`. |
| Folds | subject-grouped stratified 5×5 (Step 5). |

---

## STEP 1: Stage 1 audit. DONE

Nothing to do. See Section 1.1.

---

## STEP 2: Verify and adjudicate Stage 2A/2B, and fix all pending rules

**Purpose:** close every open issue in Section 1.2 with evidence, record the decisions, and produce the frozen code maps that Step 3 consumes. **No feature table is built in this step.** The only new non-report files are the registry, the code maps and `complaint_rules_v3.py`.

**Inputs:** `ehr_features.csv` (v3), `ehr_features_v4c.*`, `labs_cohort_filtered.parquet`, raw ED tables, `hosp` tables, `pe_cohort.csv`, `scripts\complaint_rules_v2.py`, `scripts\extract_ehr_features.py`.
**Outputs (in `cohort\enrichment_v1\step2\`):**
`master_report_v2.txt`, `decisions_step2.md`, `STEP_2_COMPLETE.md`, `icd_group_map_v1.csv`, `surgery_code_map_v1.csv`, `lab_cleaning_rules_v1.json`, `audit_only\ed_link_audit_v4c.csv`, plus `scripts\complaint_rules_v3.py` and `cohort\FROZEN_REGISTRY.csv`.

### Tasks

**2.0 Preflight.**
1. Create `FROZEN_REGISTRY.csv` with the sha256 of: `pe_cohort.csv`, `ehr_features.csv/.parquet`, `ehr_features_v4/v4b/v4c.*`, `labs_cohort_filtered.parquet`, `scripts\ext_pe_time.py`, `scripts\audit_config.py`, `scripts\complaint_rules.py`, `scripts\complaint_rules_v2.py`, `scripts\extract_ehr_features.py`, and the CXR manifest and folds files.
2. Print free disk on F: and stop under S7 if below 8 GB.

**2.1 Medication adjudication (home_med).** One script, fresh run, seed 271828, n = 300 (reproduce the earlier sample), then the full ED-present population (11,646).
1. Reproduce the earlier 58 mismatches. State whether the reproduction is exact.
2. Print the definition of the original-rule `ed_med` check (the rule that gave 85 to 122 mismatches).
3. Read `gsn`/`ndc` as strings everywhere, with no float coercion. Assert it in code. (An earlier audit-side float-coercion bug caused 26 false mismatches.)
4. Derive `home_med_*` two ways with independent row selection (stay link, `charttime < cutoff`, join on `stay_id`):
   - **Derivation 1:** the verifier's own mapping.
   - **Derivation 2:** the builder's mapping (`build_medication_lookup` and `medication_class` from `extract_ehr_features.py`, mapping functions only).
5. For every class and each derivation, print counts split by direction: A = (table = 1, derived = 0) and B = (table = 0, derived = 1). Also print the NaN-vs-non-NaN agreement and the number of mapping entries that differ between the two mappings.
6. Assign every mismatch event exactly one root-cause category, by code, in this priority order: (i) GSN/NDC dtype, (ii) `<` vs `<=` at the cutoff, (iii) join key or stay choice, (iv) lookup built from the union vs per-source, (v) name normalization, (vi) other. Print the category counts, and for each direction the top 15 distinct normalized drug-name strings (drug names only).

*Decision rule D2.1:*

| Evidence | Decision |
|---|---|
| With Derivation 2, mismatches = 0 over all 11,646 | **ACCEPT v4c `home_med_*`.** The earlier mismatches were a verifier-mapping difference. Freeze the builder mapping (record its sha256) as the reference mapping. |
| With Derivation 2, mismatches persist and every one falls in categories (i) to (v) | **DEFECT.** The fix goes into the Step 3A ED block (new code). Log the exact change. Step 3A must then reach 0 mismatches. |
| Category (vi) is non-empty | Print 20 anonymized examples as (drug-name string, table value, derived value). Decide by this rule: if the builder's behaviour is internally consistent with its documented mapping, keep it and log it. Otherwise it is a defect, so fix it in Step 3A. |
| NaN-vs-non-NaN agreement is below 100% | Always a defect (the no-row rule is deterministic). Fix it in Step 3A. |

**2.2 Stay identity.** v4c does not contain `stay_id`.
1. Resolve the contradiction by stating exactly what the earlier "0 mismatches" compared (it can only have used `ed_link_type`, `hours_since_ed_arrival`, `race`, `arrival_transport`).
2. Recompute the stay choice independently for all 19,942 events (no builder imports). Write `audit_only\ed_link_audit_v4c.csv` (`note_id`, `stay_id`, `ed_link_type`, `intime_epoch`).
3. Compare with the table through `hours_since_ed_arrival`, `ed_link_type`, `race` and `arrival_transport`. Print the mismatches per field.

*Decision rule D2.2:* 0 mismatches → PASS, and the audit file becomes the stay reference for Step 3A. Any mismatch → root-cause by category (tie-break order, link precedence, boundary `<` vs `<=`); fix in Step 3A.

**2.3 Reconciliation with Stage 1 (the +9 and +10).** Rebuild the Stage 1 linkage v2 (union of the three rules) in a separate script. Print:
- the number of ED-present events whose chosen stay differs from the table;
- the direction of each change;
- the number of those events whose no-row status for medrecon (and for pyxis) differs, and how many of the +9 and +10 they account for;
- any remainder.

*Decision rule D2.3:* if the table's precedence (containing > same-hadm > same-subject 24 h) explains the differences fully, PASS and log it. A remainder > 0 must be explained by category, or the step fails.

**2.4 Vitals, pain and rhythm.** Using ED-present events only (denominator 11,646), print out-of-range counts for the triage and `ed_last_*` versions:

| Variable | Plausible range |
|---|---|
| temperature (°F) | 90 to 110 |
| heartrate | 20 to 250 |
| resprate | 4 to 80 |
| o2sat | 50 to 100 |
| sbp | 40 to 300 |
| dbp | 20 to 200 |
| pain | integer 0 to 10 |

Also print: the count of non-numeric pain strings by pattern category (counts only), the count of temperature values in the 30 to 45 band (Celsius suspects), and the number of distinct `ed_last_rhythm` values with its non-null count.

*Decisions (pre-approved, applied in Step 3A, logged now as D2.4):*
- Temperature: values 30 to 45 are Celsius, so convert to °F (`C × 9/5 + 32`); any other value outside 90 to 110 becomes NaN. Log the counts.
- Other vitals: outside the ranges above → NaN. Log the counts. Do not winsorize.
- Pain: parse only strings that are a plain number; everything else → NaN; numeric values > 10 or < 0 → NaN. Log counts per category.
- `ed_last_rhythm` is **dropped** (about 4% non-null, 41 free-text variants).
- The raw columns stay untouched in v4c. Cleaned versions are produced only in Step 3A.

**2.5 Labs: values, censoring, itemids, coverage.**
Print, by code:
1. Row counts for **every** approved itemid (0 where there are none), plus 50963 and 51921.
2. For itemids 51003, 50915, 51196, 50963, 51002, 52442: counts by `value` category (plain numeric; starts with `<`; starts with `>`; other text; null), and the share where `valuenum` is null.
3. Confirm in words (with counts) whether the earlier row-level `missing_storetime` counts were a left-join artifact (a null row per event with no lab). Show the corrected **event-level** table: events with a result whose `storetime` is missing, per analyte.
4. Out-of-range counts per analyte using the limits in `lab_cleaning_rules_v1.json` (limits below). Print the limits.
5. D-dimer unit mix (`valueuom` counts by itemid).
6. Fluid and label of each included itemid from `d_labitems`.

*Decisions (pre-approved or rule-based, recorded in `lab_cleaning_rules_v1.json`):*

| ID | Decision |
|---|---|
| D2.5.1 | **NT-proBNP = {50963}.** Include an itemid only if `fluid == 'Blood'` and its label matches NT-?pro-?BNP. 51921 (pleural) is **excluded**. If a separate blood BNP (not NT) itemid exists with ≥ 2% event coverage at offset 0, add it as its own analyte (never pooled with NT-proBNP); otherwise drop it. |
| D2.5.2 | **Coverage rule:** an analyte whose event coverage at offset 0 is < 2% is dropped. This removes **Troponin I** (10 events). If 51002 or 52442 have 0 rows, log "0 rows" and keep the code mapping as is. |
| D2.5.3 | **Censoring:** parse `value` with the regex `^\s*([<>]=?)\s*([0-9]*\.?[0-9]+)\s*$`. For `<L` or `≤L`: `below_limit = 1`, cleaned value = `L/2`. For `>L` or `≥L`: `above_limit = 1`, cleaned value = `L`. Use the string, not `valuenum`, for the limit. If `valuenum` is null but `value` is a plain number, recover it from the string. Any other text → NaN (counted). Create `_below_limit` / `_above_limit` features only for analytes where that flag is set in ≥ 1% of valid rows. |
| D2.5.4 | **Plausibility limits** (outside → NaN, with the count logged): lactate 0 to 30 mmol/L; pH 6.5 to 8.0; pCO2 5 to 200 mmHg; base excess −40 to 40; creatinine 0.1 to 30 mg/dL; hemoglobin 2 to 25 g/dL; hematocrit 5 to 70%; platelets 1 to 2,000 K/µL; WBC 0.1 to 500 K/µL; bicarbonate 2 to 60 mEq/L; D-dimer 0 to 100,000 ng/mL; troponin T 0 to 100 ng/mL; NT-proBNP 0 to 100,000 pg/mL. Filtering happens **before** choosing the latest value. The `ordered` flag is defined on all result rows meeting the time criteria, before plausibility filtering. |
| D2.5.5 | Rows with missing `storetime` are excluded from every window test (never imputed). Report the event-level count per analyte. |
| D2.5.6 | D-dimer units: if non-FEU units are < 1% of D-dimer result rows, pool them and note it. If ≥ 1%, keep them separate (`valueuom` becomes a stratifier) and log it. |
| D2.5.7 | Lag between `storetime` and `charttime` (share > 6 h) is reported only. It is never a feature. |

**2.6 ICD code map (label-free).** Build `icd_group_map_v1.csv` (columns: `icd_code, icd_version, long_title, group, rule_reason`) from `d_icd_diagnoses`.
- Match **dotless code strings by prefix and by `icd_version`**. Never coerce codes to numbers (leading zeros, `V` and `E` codes).
- Start from the prefix lists below, then **verify every matched code against its long title**.
- Rule order: (1) title overrides; (2) prefix match; (3) anything not clearly matching goes to an `UNRESOLVED` list and is **excluded** by default. Print its size.
- Print, per group, per code: `icd_code`, `icd_version`, `long_title`, the number of prior-admission rows and the number of distinct events (prior = `dischtime < cutoff` at offset 0, current `hadm_id` excluded).
- Print the unclassified titles that contain `embol` or `thromb`, with counts (an audit table, not a feature).

| Group (feature) | Starting prefixes | Title overrides and notes |
|---|---|---|
| `hx_vte_deep_pe` | ICD-10: I26, I80.1, I80.2, I82.2 to I82.5, I82.62, I82.72, I82.89, I82.9, Z86.711, Z86.718. ICD-9: 415.1x, 451.1x, 451.2, 451.83, 451.84, 453.2, 453.4x, 453.5x, 453.8x, 453.9, V12.51 | Title contains "superficial" → `hx_vte_superficial`. Title contains "Budd", "migrans" or "renal vein" → drop. Unspecified-site phlebitis (451.9) → UNRESOLVED. |
| `hx_vte_superficial` | I82.61x, I82.81x, 451.0, 451.82, 453.6, 453.7x | Keep the feature only if ≥ 100 events have it (D2.6.2). |
| `hx_chronic_pe_pulm_heart` | I27.82, 416.2 | A separate feature, **never merged into VTE.** Keep only if ≥ 30 events. |
| `hx_cancer_dx` | ICD-10 C00 to C96 (including C77 to C79 and C81 to C96). ICD-9 140 to 208 | Drop non-melanoma skin cancer (C44, 173.x). Do not include in-situ codes (D00 to D09, 230 to 234). Name it "cancer diagnosis on a prior admission", not "active cancer". |
| `hx_cancer_personal_history` | Z85, V10 | Drop Z85.828 and V10.83 (non-melanoma skin). |
| `hx_heart_failure` | ICD-10: I50, I11.0, I13.0, I13.2. ICD-9: 428, 402.x1, 404.x1, 404.x3 | verify titles |
| `hx_copd` | ICD-10: J41 to J44. ICD-9: 491, 492, 496 | Drop J40 and 490 (bronchitis NOS). |
| `hx_asthma` | ICD-10: J45, J46. ICD-9: 493 | Bronchiectasis (J47, 494) and allergic alveolitis (495, J66, J67) are dropped. |
| `hx_ckd` | ICD-10: N18. ICD-9: 585 | |
| `hx_thrombophilia` | ICD-10: D68.5x, D68.6x. ICD-9: 289.81, 289.82 | Exclude any title containing "hemorrhag". Keep only if ≥ 30 events (D2.6.2). |

*Decision D2.6.1 (prior-admission filter):* **`dischtime < cutoff`**, not `admittime < index`, because ICD codes are assigned at discharge. Print the number of admissions that straddle the cutoff (admitted before, discharged after) and confirm 0 of them contribute any code.
*Decision D2.6.2 (sparsity):* a history feature that is non-zero for fewer than the stated number of events (30 for `hx_chronic_pe_pulm_heart` and `hx_thrombophilia`, 100 for `hx_vte_superficial`, 30 for any other group) is dropped, counted label-free on all events with a prior admission. Log each outcome.

**2.7 Surgery code map (label-free).** Build `surgery_code_map_v1.csv` for the feature `recent_surgery_28d_prior_adm`.
- Window: a procedure in a **prior admission** (`dischtime < cutoff`, current `hadm_id` excluded) with `chartdate ≥ date(cutoff) − 28 days` and `chartdate < date(cutoff)`.
- **ICD-9 operation set:** procedure codes whose first two digits are 01 to 86 (compare as strings), **minus** codes whose title matches `biopsy|diagnostic|aspiration|puncture|catheter|cannulat|injection|infusion|\btap\b|thoracentesis|paracentesis|dialysis|endoscop[a-z]* (examination|inspection)` and minus these prefixes: 372, 389, 3995, 332, 3491, 441, 451, 452, 422, 5491, 033, 413, 501, 860.
- **ICD-10-PCS operation set:** section `0` (Medical and Surgical), root operation (3rd character) in {1 Bypass, 4 Creation, 6 Detachment, B Excision (7th character ≠ X), G Fusion, M Reattachment, N Release, Q Repair, R Replacement, S Reposition, T Resection, U Supplement, V Restriction, X Transfer, Y Transplantation}. Excluded: Insertion, Removal, Change, Dilation, Drainage, Extirpation, Inspection, Occlusion, Destruction, Alteration, Extraction, Revision, Control.
- Print: counts of prior-admission procedure rows and distinct events by ICD-9 two-digit chapter and by PCS root operation. Print the 30 most frequent **included** codes with titles for the review queue.
- *Decision D2.7:* keep the feature only if ≥ 100 events have it = 1 (label-free). NaN when there is no prior admission; 0 when a prior admission exists but no qualifying procedure. **Limitation to write up:** surgery during the current admission is invisible by design.

**2.8 Report hygiene and the column audit.**
1. Produce **one clean report** per run (principles H1 to H7), headed "v4c".
2. Print the lists of columns **dropped**, **added** and **renamed** between v3 and v4c, by set difference in code, with a one-line reason each. Print the 64 modeling columns and confirm the audit-only columns (`ed_link_type`, flags, ids) are excluded.
3. Replace every `printed_lines` or "file exists" check with a real condition.
4. Remove raw OMR example values.

**2.9 Sensitive-complaint rule v3 (label-free).** Create `scripts\complaint_rules_v3.py` as a **new file** with `RULE_VERSION = 'stage2a-sensitive-v3'`, the pattern source, its sha256, a pure `is_sensitive(text)`, and no I/O or label input.
- Start from the v2 pattern and add suffix-aware stems: `thromb\w*`, `clot\w*`, `cta`, `angio\w*`, `v/?q` (word-bounded), `d[- ]?dimer\w*` and `ddimer`.
- **Inclusion rule:** a term is included if and only if it names a PE or VTE diagnosis, or a PE-specific diagnostic test (CTPA, CTA, CT angiography, V/Q, D-dimer, Wells). **Do not include** `troponin`, `bnp`, `anticoag` or `hypercoag`; they name a cardiac workup, a medication status or a history, not the referral reason.
- The audit flag is `is_sensitive(raw) OR is_sensitive(normalize_ascii(raw))`. Print the number of rows where the two differ (earlier: 4).
- Print: per-term counts; the number of rows changed vs v2; the number of ED-present complaints containing each substring (`embol, thromb, clot, angio, dimer, ddimer, d dimer, cta, ctpa, v/q, vq, embolus, anticoag, troponin, bnp, wells, hypercoag, vte`) and the residual unflagged count after v3; and the number of distinct normalized strings behind `pe` and `dvt` (to settle the equal-64 question).
- **Only after the rule is frozen**, print PE-positive counts and rates for flagged rows (all, and the v3-only flagged rows).
- Write `audit_only\complaint_sensitive_audit_v3.csv` (`note_id`, `sensitive_v3` flag, `RULE_VERSION`). It is for the labelled sensitivity analysis only.

### Step 2 gate (computed by code)

PASS requires all of the following, each printed as a CHECK line:
- every task above has a computed status (no check without a condition);
- 2.1 ends in ACCEPT or DEFECT with a written fix specification;
- 2.2 and 2.3 are PASS or have a category-level explanation with zero unexplained remainder;
- the registry hash check passes and no existing file changed;
- `decisions_step2.md` contains D2.1 to D2.9 and the review queue.

Write `STEP_2_COMPLETE.md` (accepted run id, file hashes, decisions summary, the Step 3 modifications required by D2.1, D2.4 and D2.5). Append every new file to the registry. Stop.

---

## STEP 3: Build the feature blocks (v5), at cutoff offsets 0, 1 and 3 h

**Purpose:** build independent, verified feature blocks, each parameterized by `--cutoff-offset-hours {0,1,3}`, keyed on `note_id`. **v4c is never edited.** Step 3A rebuilds the ED block as new code and proves it reproduces v4c.

**Allowed folder:** `cohort\features_v5\`. Scripts: `scripts\s03a_ed_block.py`, `s03b_history_block.py`, `s03c_omr_block.py`, `s03d_prior_ctpa_block.py`, `s03e_lab_block.py`.

**Common block requirements:**
- All timestamps through `ext_pe_time.py`; `cutoff = index − offset`; strict `<`.
- Each block writes an **audit-only** `audit_only\<block>_source_times_offsetX.parquet` holding, per event, the **maximum source timestamp used** by each feature group. Step 6 asserts that every value is `< cutoff`.
- Each block writes its own aggregate QC report with CHECK lines.
- Naming: prefixes `ed_`, `home_med_`, `hx_`, `omr_`, `lab_`.
- ED-absent and no-prior-admission rows follow the NaN semantics in Section 3. Indicators (`ed_stay_present`, `has_prior_admission`, `lab_*_ordered`) are computed **after** any masking and are never blanked. Every block asserts: `ed_stay_present == ed_link_type.notna()` and `has_prior_admission` is never NaN.

### 3A. ED block

1. Implement the verified v4c linkage and feature logic in new code, parameterized by cutoff offset.
2. Apply the pre-approved changes: D2.4 (vitals and pain cleaning, `ed_last_rhythm` dropped), rule v3 for the "other" complaint encoding, and the D2.1 medication fix if Step 2 decided DEFECT.
3. **Regression test at offset 0 (P7):** compare against v4c column by column. Unchanged columns must be identical. Print the list of changed columns with the number of changed rows and the intended reason for each. Any unexplained difference → fail (fix the new code; never edit v4c).
4. `hours_since_ed_arrival = cutoff − intime` in hours.
5. Keep `ed_link_type` in the audit-only file only.

*Decision rule D3.A:* unexplained difference ≥ 1 row after two fix attempts → STOP S9.

### 3B. History block

Using `admissions`, `diagnoses_icd` and `procedures_icd`. Prior admissions P(e) = same subject, `hadm_id` ≠ the event's `hadm_id`, `dischtime < cutoff`.
- Features: `has_prior_admission`, `n_prior_admissions` (a count, 0 when none), `days_since_last_discharge` (NaN when none), the `hx_*` groups kept by D2.6.2, and `recent_surgery_28d_prior_adm` if kept by D2.7.
- Each `hx_*` flag: **NaN if no prior admission; 0 if a prior admission exists and the code is absent; 1 if present.**
- Use only the frozen `icd_group_map_v1.csv` and `surgery_code_map_v1.csv` (verify their sha256 against the registry).
- QC to print: events with a prior admission at each offset (target at offset 0: 11,965 ± 0; at 12 h the Stage 1 value was 11,951); prevalence per feature among events with a prior admission; number of straddling admissions contributing codes (must be 0).

### 3C. OMR block

- `omr_height_in`, `omr_weight_lb`, `omr_bmi`, `omr_days_since_weight`.
- Use records with `chartdate < date(cutoff)` (strict, date-level). Take the latest valid record per variable.
- **Units:** accept only the labelled names "Height (Inches)", "Weight (Lbs)", "BMI (kg/m2)". For the unlabelled "Height", "Weight" and "BMI", accept them only if a cross-check passes: on dates where weight, height and BMI all exist, BMI computed as `703 × lb / in²` agrees within 10% for ≥ 90% of pairs. Otherwise ignore them. Print the cross-check result and the coverage with and without them.
- Plausibility (outside → NaN): height 40 to 90 in; weight 60 to 800 lb; BMI 10 to 100.
- If BMI is missing but valid height and weight exist, compute BMI from them (and set a flag column `omr_bmi_computed`).
- QC: coverage (Stage 1: 13,780 / 19,942 = 69.1% had any prior record).

### 3D. Prior-CTPA block

- `prior_ctpa_count` = number of earlier cohort events of the same subject with `charttime < cutoff` (strict). `days_since_prior_ctpa` (NaN if none).
- **Label-derived feature, kept out of the main table:** `prior_pe_confirmed_event` = 1 if an earlier event of the same subject has `pe_label == 1` and its `charttime ≤ cutoff − 24 h` (a conservative buffer for reporting delay; it uses `charttime`, never `storetime`). Write it to a **separate** file `sensitivity_features_v5.parquet` (D3.D). It is **excluded from the primary feature lists**. Run it only as a labelled sensitivity.
- QC: count of events with `prior_ctpa_count > 0`; confirm the 5 same-subject pairs < 72 h are counted correctly.

### 3E. Lab block

Source: `labs_cohort_filtered.parquet`, with the rules in `lab_cleaning_rules_v1.json`. Join on `subject_id` and time (not `hadm_id`).
- Analytes: D-dimer, troponin T, NT-proBNP {50963}, lactate, pH, pCO2, base excess, creatinine, hemoglobin, hematocrit, platelets, WBC, bicarbonate (plus any analyte added by D2.5.1; minus any dropped by D2.5.2).
- A result qualifies for an event when `charttime < cutoff`, `storetime < cutoff` (missing `storetime` excluded) and `charttime ≥ cutoff − window` (24 h or 72 h).
- Per analyte: `lab_<a>_value` (latest valid result after cleaning; tie-break: latest `charttime`, then latest `storetime`, then largest itemid), `lab_<a>_ordered` (any qualifying row, before plausibility filtering), `lab_<a>_hours_since` (cutoff minus the `charttime` of the value used), and `_below_limit` / `_above_limit` where D2.5.3 requires.
- The `ordered` flags are **ordering behaviour, not biology**. Say so in the data dictionary.
- **Regression targets** (events with at least one qualifying result, from the Step 2 report, at offsets 0 / 1 / 3 h; treat these as targets to explain, not as truth):

| Analyte | 0 h | 1 h | 3 h |
|---|---|---|---|
| D-dimer | 4,146 | 2,788 | 1,043 |
| Troponin T | 7,852 | 5,565 | 2,805 |
| NT-proBNP | 2,539 | 1,801 | 914 |
| Lactate | 5,799 | 5,078 | 3,018 |
| pH | 2,952 | 2,581 | 1,870 |
| pCO2 / base excess | 2,865 | 2,506 | 1,804 |
| Creatinine | 16,762 | 13,515 | 9,374 |
| Hemoglobin | 17,062 | 15,136 | 10,275 |
| Hematocrit | 17,085 | 15,164 | 10,308 |
| Platelets | 17,019 | 15,095 | 10,255 |
| WBC | 17,042 | 15,116 | 10,266 |
| Bicarbonate | 16,459 | 13,261 | 9,136 |

*Decision rule D3.E:* `ordered` counts must equal the target exactly. A difference is allowed only if fully explained by a documented change (for example the NT-proBNP target may have included 51921). Print the explanation as a count. An unexplained difference → fix the new code, or STOP S9 after two attempts.
- QC: coverage by ED-present vs ED-absent per analyte; the share of results with `storetime − charttime` > 6 h (report only).

### Step 3 gate

Each block passes its CHECK lines, the ED regression test is explained, and all block files are keyed on `note_id` with 19,942 unique rows per offset. Write `STEP_3_COMPLETE.md` (files, hashes, decisions D3.A, D3.D, D3.E, review queue) and append to the registry. Stop.

---

## STEP 4: Assemble the v5 tables, encoding and data dictionary

**Purpose:** merge the blocks into one table per cutoff offset, define the modeling lists, and freeze the data dictionary and leakage manifest. **Allowed folder:** `cohort\features_v5\`.

### Tasks

1. Merge on `note_id` (validate one-to-one) with `ehr_features.csv` columns `note_id, subject_id, hadm_id, pe_label, split, gender, age_at_index, yy09_ambiguous_timestamp, known_cxr_repeat_ctpa_within_72h`. Outputs: `ehr_features_v5_primary.csv/.parquet` (offset 0), `ehr_features_v5_buf1h.*`, `ehr_features_v5_buf3h.*`.
2. **Identity checks:** 19,942 rows; `note_id` unique; `pe_label` and `split` row-wise equal to v3 (0 differences).
3. **Encoded matrix** `ehr_features_v5_encoded_<offset>.parquet`:
   - `race` → `race_group` with the categories {WHITE, BLACK, HISPANIC, ASIAN, OTHER_UNKNOWN}. Any category with < 2% of ED-present events collapses into OTHER_UNKNOWN (counted on all ED-present events, label-free). One-hot encode with the category list fixed from the whole cohort.
   - `arrival_transport` → one-hot, with the category list fixed from the whole cohort. NaN (ED-absent) → all-zero.
   - `gender` → one binary column.
   - Categories are never re-derived inside a fold.
4. **Modeling lists:** write `v5_modeling_features_with_race.txt` and `v5_modeling_features_without_race.txt` (the second excludes all `race_group` columns). Both exclude: ids, `hadm_id`, `split`, `pe_label`, `ed_link_type`, `yy09_ambiguous_timestamp`, `known_cxr_repeat_ctpa_within_72h`, `omr_bmi_computed` and anything in the audit-only files. `hours_since_ed_arrival` stays in the lists (Step 6 tests it).
5. **Drop rules (label-free, logged):** drop a modeling column if (a) it has one distinct non-null value; (b) it is an exact duplicate of another column; (c) it is an indicator with fewer than 30 ones in the whole cohort; (d) a lab or OMR analyte has < 2% coverage. Do **not** drop for weak signal or high missingness.
6. **Data dictionary** `v5_data_dictionary.csv`: column, dtype, source table, time column, window, cutoff rule, NaN meaning, feature group, in-list flags.
7. **Leakage manifest** `v5_leakage_manifest.csv`: per feature group, the source-time audit column that proves `< cutoff` (consumed by Step 6).
8. **Coverage table:** per feature group and per offset, split by ED-present and ED-absent.
9. **Cross-offset consistency:** the three tables have identical columns and row order. Group counts differ by offset only as expected (more NaN at later cutoffs).

### Decision rules

| ID | Decision | Rule |
|---|---|---|
| D4.1 | Race in the primary model | Both lists are written. The choice is made once, in Step 7, using the Step 6 report. Default if Step 7 finds no basis for including it: **primary = without race**, and race is a labelled sensitivity. Log this default. |
| D4.2 | A feature fails a drop rule | Apply the rule, log it, and list it in the review queue. |
| D4.3 | A dtype is object | Convert to numeric if every non-null value parses, else it must be encoded (Item 3) or excluded. Never leave an object column in a modeling list. |

### Step 4 gate

PASS requires: identity checks 0 differences; every modeling column numeric; no modeling column in any audit-only file; ED-absent rows NaN in all ED-derived columns and `ed_stay_present` never NaN; `has_prior_admission` never NaN; history flags NaN exactly where `has_prior_admission == 0`; each list's size printed. Write `STEP_4_COMPLETE.md` with the **sha256 of every v5 table and list**. **From now on these files are frozen.** Append to the registry. Stop.

---

## STEP 5: Evaluation setup (folds)

**Purpose:** build the full-cohort subject-grouped stratified 5×5 CV folds and derive the CXR-subset folds from them. **Allowed folder:** `cohort\eval_v1\`.

### Tasks

1. Locate the 24 h CXR manifest in `cohort\readiness_audit\v3\`. Choose the file whose name contains `manifest` and `24`, with exactly 3,285 rows and a unique `note_id`. Print the candidates. If two candidates differ in content → STOP S6.
2. Build `cv_folds_full_5x5_v1.csv` (`note_id, subject_id, repeat, fold`) with `StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=GLOBAL_SEED + r)` for `r = 0..4`:
   - groups = `subject_id`;
   - stratum = `pe_label × cxr24_eligible` (four strata, so the CXR subset is balanced too; the manifest never uses the label).
3. Derive CXR-subset folds for each window (6 h, 24 h, 72 h, 7 d, if the manifests exist) as **filters of the full file**, never re-folded. Write them as new files.
4. Keep the frozen split intact: add an `is_frozen_test` column to the folds file (from `ehr_features.csv`).

### Checks (all computed by code)

- every event appears exactly once per repeat;
- no `subject_id` appears in more than one fold within a repeat;
- events per fold within ±10% of the mean; positives per fold within ±15% of the mean;
- CXR-24 h positives per fold ≥ 40 in every repeat;
- the five repeats are different assignments (print the fraction of events whose fold changes between repeats 0 and 1);
- determinism: rebuilding gives the same file hash;
- every CXR event's fold equals its fold in the full file.

### Decision rules

| ID | Decision | Rule |
|---|---|---|
| D5.1 | Balance check fails for a repeat | Try seed offsets `GLOBAL_SEED + r + 100·k` for `k = 1..10`, logging every attempt. If still failing → STOP S9. |
| D5.2 | Role of the frozen test split | Primary evaluation = outer CV over all events with nested tuning inside training folds only (Step 7 fixes the grid), so outer predictions are unbiased. The frozen test split is reported as a labelled **stratum** (metrics on `is_frozen_test` events) and as the one-time final confirmation. Log this as a deviation note; the owner may veto it in the review queue. |

Gate: all checks PASS. Write `STEP_5_COMPLETE.md` with file hashes. Append to the registry. Stop.

---

## STEP 6: Leakage and signal canaries

**Purpose:** prove that no feature uses post-cutoff information, and measure how much signal exists. **Allowed folder:** `cohort\canaries_v1\`. Label-using checks run on **development patients only** (`split != 'test'`).

### Tasks

**6.1 Timing assertions (no labels).** Using the audit-only source-time files, assert for every event and feature group that `max source time < cutoff`, at all three offsets. Print violation counts per group. Any violation → STOP S3, unless traced to an audit-side bug under P6.

**6.2 Independent re-derivation (no labels).** In a **separate script that imports no builder code (H8)**, re-derive for 300 fresh-seed events (print the seed): history flags, `n_prior_admissions`, `days_since_last_discharge`, surgery flag, OMR values, prior-CTPA count, and **labs** (re-extract these subjects' rows straight from raw `labevents.csv` in one streaming pass, so the extraction is also independent). Float tolerance 1e-9.
- Mismatch → trace the root cause (P6). An audit-side bug is fixed in a new audit-script version and the check rerun. A builder-side bug → STOP S5 (the builder is frozen).

**6.3 Univariate signal (labels, development patients).** For every modeling column, compute univariate AUROC on non-missing values, plus the AUROC of its missingness indicator.
- **> 0.85:** trace the feature's source and timing proof. Drop it only if it carries post-cutoff information. If it is time-valid but extreme → STOP S2.
- **0.70 to 0.85:** check the timing proof and the leakage manifest, log the result, keep.
- **< 0.70:** pass.

**6.4 Pipeline canaries (labels, development patients, fixed models, no tuning).** Using the Step 5 folds:
- (i) L2 logistic regression (C = 0.1; median imputation + standardization inside folds) and a depth-2 decision tree, on the without-race list;
- (ii) the same models with the labels permuted (5 permutations, subject-level shuffle);
- print pooled out-of-fold AUROC and AUPRC with subject-clustered bootstrap CIs (B = 500).

**6.5 Buffer sensitivity.** Repeat 6.4(i) on the offset 0, 1 and 3 h tables. Print AUROC and AUPRC per offset. Then ablate feature groups (ED triage, ED vitals, meds, complaints, history, OMR, labs, prior-CTPA) and print the AUROC change per group at each offset.

**6.6 Lab timing profile.** For each lab analyte, the distribution of `lab_*_hours_since` in bins (0 to 1 h, 1 to 3 h, 3 to 6 h, 6 to 12 h, 12 to 24 h, > 24 h) with event counts and positive rates.

**6.7 Coverage report.** Coverage per feature group by ED-present and ED-absent, at each offset.

### Decision rules

| ID | Evidence | Decision |
|---|---|---|
| D6.1 | Shuffled-label AUROC outside 0.47 to 0.53 (mean over permutations) | Pipeline bug → STOP S9 after a single root-cause trace. |
| D6.2 | AUROC at offset 3 h exceeds AUROC at offset 0 h by more than the 95% bootstrap half-width | Suspect leakage via a feature that behaves better with less data. Find the group by ablation; STOP S3 if the timing proof does not clear it. |
| D6.3 | AUROC(0 h) − AUROC(3 h) > 0.05 | Not an error. Identify the responsible groups by ablation, mark them "near-scan sensitive" in the report, keep the primary cutoff at 0 h, and require the buffer results in the write-up. |
| D6.4 | A lab bin 0 to 1 h before the cutoff has a positive rate more than 2× that of the other bins (confidence intervals not overlapping) | Mark as a suspected post-decision signal. Keep the features, flag it for Step 7 (the plan must include the 1 h and 3 h variants as co-primary sensitivities). |
| D6.5 | Overall development AUROC is about 0.55 to 0.65 | **Proceed.** A weak EHR signal is a finding, not a blocker. Never add features after seeing results, and never drop features for weak signal. |
| D6.6 | `hours_since_ed_arrival` or `race_group` columns have AUROC ≥ 0.60 | Log them. `hours_since_ed_arrival` stays (it is time-valid). Race remains governed by D4.1. |

### Step 6 gate

PASS requires: 6.1 zero violations; 6.2 zero unexplained mismatches; 6.3 no unexplained feature > 0.85; D6.1 passes. Write `STEP_6_COMPLETE.md` with a one-page table of group coverage and signal. Stop.

---

## STEP 7: Freeze the analysis plan

**Purpose:** write the pre-registered analysis plan, hash it, and lock it before any model training. **Allowed folder:** `cohort\analysis_plan\`. **No models are trained in this step.**

### Tasks

Write `ANALYSIS_PLAN_v1.md`, then compute its sha256 into `PLAN_HASH.txt`. Record the date and, if a git repository exists, the output of `git rev-parse HEAD`. The plan must contain, with these pre-registered defaults (change a default only if a Step 6 result forces it, and log why):

| Section | Pre-registered default |
|---|---|
| Frozen inputs | Names and sha256 of the v5 tables, modeling lists, folds, manifest, embeddings (Step 8 adds its hash later as an addendum before any fusion training), code maps. |
| Cutoff and windows | Offset 0 h primary. Offsets 1 h and 3 h as sensitivities (co-primary if D6.4 fired). Lab windows as in Section 3. |
| Primary hypothesis | On the identical 24 h CXR-subset events, EHR+CXR AUPRC is higher than EHR-only AUPRC. Primary statistic: the paired difference in pooled out-of-fold AUPRC, averaged over the 5 repeats. |
| Inference | Paired **subject-clustered bootstrap**, B = 2,000, percentile 95% CI, on identical events. CIs come from the bootstrap, not from the spread across repeats. One primary test; everything else is exploratory. |
| Reporting rule for a null result | If the CI includes 0, report "no evidence of gain", with the minimum detectable effect. A null result is a valid finding. |
| EHR feature set | `v5_modeling_features_without_race.txt` primary (see D4.1); `with_race` as a labelled sensitivity. |
| Models | (1) L2 logistic regression: C ∈ {0.01, 0.03, 0.1, 0.3, 1}; median imputation, standardization, missing indicators for columns with > 5% missing, all inside folds. (2) Random forest: 500 trees, `max_depth` ∈ {4, 8, None}, `min_samples_leaf` ∈ {5, 20}, `max_features = sqrt`. (3) XGBoost (`tree_method = hist`, native NaN handling): `max_depth` ∈ {2, 3, 4}, `learning_rate` ∈ {0.03, 0.1}, `n_estimators` ∈ {200, 400}, `min_child_weight` ∈ {5, 20}, `subsample = 0.8`, `colsample_bytree = 0.8`, no class reweighting. |
| Tuning | Inner 3-fold subject-grouped CV inside each outer training fold, selecting by AUPRC. Nothing is tuned on outer folds. |
| Floors | age+sex and view+portable baselines in every comparison. |
| Image control | A second EHR-only model **with view and portable metadata** as covariates: the image model must also beat this to claim image content. |
| CXR-only | Logistic regression (L2, C grid as above) on frozen embeddings; PCA is not applied. |
| Fusion | **Primary:** the selected EHR learner plus 32 PCA components of the embedding (PCA fit inside the training fold). **Secondary (stacking):** an inner-CV CXR-only prediction used as an extra feature. |
| Masked fusion (all events) | CXR features NaN plus a `cxr_present` indicator (XGBoost native NaN; logistic regression zero-fill plus indicator). Report CXR-present and CXR-absent separately. |
| Calibration | No recalibration in the primary analysis. Report the calibration slope and intercept and reliability plots. Platt scaling as a labelled secondary. |
| Thresholds | Operating points fixed from training-fold predictions: sensitivity ≥ 0.90 and ≥ 0.95. Report specificity and PPV at each. |
| Decision curves and value of information | Thresholds 0.02 to 0.30 in steps of 0.01. Strategies: treat-all, treat-none, EHR, EHR+CXR. Value of information = net benefit difference at 0.05, 0.10, 0.15 with bootstrap CIs. |
| Sensitivity analyses | Windows 6 h, 72 h, 7 d (7 d and 72 h only if the extra images exist); buffers 1 h, 3 h; exclude events with note lag > 24 h; exclude `yy09` events; equivocal handled as negative vs excluded; one event per admission cluster; with and without `prior_pe_confirmed_event`; with and without sensitive complaints (flagged rows from the v3 audit file); labs with values only (no `ordered` flags); the embeddings with the border mask (Step 8, E1). |
| Test split | Reported as a stratum and as the one-time final confirmation (D5.2). |
| Seeds | `GLOBAL_SEED + k`, with `k` per component listed in the plan. |
| Deviations | Every change after the freeze is appended to `deviations_log.md` with date, reason and effect. The training scripts must verify `PLAN_HASH.txt` and the frozen-input hashes at start and refuse to run on a mismatch. |

### Decision rules

| ID | Decision | Rule |
|---|---|---|
| D7.1 | Race in the primary model | Use D4.1 (primary = without race) unless Step 6 shows a leakage-style issue with it, in which case it is excluded everywhere and the sensitivity is dropped. |
| D7.2 | A default becomes impossible (for example a missing sensitivity manifest) | Record "NOT RUN" with the reason in the plan, not a silent change. |
| D7.3 | A default conflicts with a Step 6 result | Apply the smallest change that resolves it, log the change as a pre-freeze amendment with its evidence. |

### Step 7 gate

`ANALYSIS_PLAN_v1.md` exists with all rows above; `PLAN_HASH.txt` records its hash, the date and the commit; the frozen-input hashes match the registry. **Training starts only after Step 9.** Append to the registry. Stop.

---

## STEP 8: CXR embeddings

**Purpose:** compute frozen ImageNet DenseNet121 embeddings for the CXR-eligible subset with one fixed preprocessing policy. **Allowed folder:** `cohort\cxr_embeddings_v1\`. No image leaves the machine (principle 7).

### Policy (pre-registered)

| Item | Setting |
|---|---|
| Model | torchvision `densenet121` with `DenseNet121_Weights.IMAGENET1K_V1` (**ImageNet only**; never MIMIC-CXR-pretrained weights). Record the weight file sha256. If the weights are not available after one attempt → STOP S8 (the human must provide the file). |
| Input | The 3,284 unique JPEGs of the 24 h manifest. 6 h events use the same images; no extra files are needed. |
| Preprocessing **E0 (primary)** | Convert grayscale to 3 channels; resize the longer side to 224 keeping aspect ratio; pad to 224×224 with black; ImageNet mean/std normalization. No augmentation. |
| Preprocessing **E1 (sensitivity)** | E0 after zeroing the outer 7% of the image on every side before resizing (masks corner text and markers). Masking is never based on the label. |
| Features | The pooled 1,024-dimensional output (ReLU then global average pool), `float32`, `eval()` mode, `torch.no_grad()`, fixed thread count, single seed. |
| Keys | Rows keyed on `note_id` with 3,285 rows matching the manifest (two events share one image: the embeddings are identical). |
| Storage | `cxr_emb_E0_224.parquet` and `cxr_emb_E1_224.parquet` (`note_id`, `emb_0..emb_1023`), plus `preprocessing_config_E0.json` / `E1.json` and `model_provenance.json` (weights sha256, library versions). |

### Checks (all computed by code)

- row count 3,285 and `note_id` equal (as a set) to the manifest;
- all values finite, no all-zero row;
- the two events sharing a JPEG have identical embeddings;
- determinism: re-embed a fixed 50-image subset in a second pass, and also with a different batch size: max absolute difference < 1e-4;
- the image file hash list matches the manifest, and image size and mode distribution are printed;
- label-free shortcut summary: the share of images that are portable or AP (from metadata) is printed, not used for anything.

### Decision rules

| ID | Decision | Rule |
|---|---|---|
| D8.1 | Burned-in text masking | E0 is primary and E1 is the sensitivity (both computed, about 4 min each). The choice never uses the label. |
| D8.2 | Sensitivity windows 72 h and 7 d | Embed only images that exist. Write `cxr_extra_images_needed_72h_7d.csv` (`note_id`, `study_id`, `dicom_id` only) so the human can download them from PhysioNet manually. Log as non-blocking. |
| D8.3 | Runtime on CPU is too slow | Reduce nothing about the policy; run in chunks of 200 images with resume and a progress log. |

Gate: all checks PASS; the embeddings hash is written into an addendum `analysis_plan\PLAN_ADDENDUM_embeddings.md` (the plan file itself is not edited). Append to the registry. Stop.

---

## STEP 9: Pipeline smoke tests

**Purpose:** prove the training and evaluation code is correct before any real model is trained. **Allowed folder:** `cohort\smoke_tests_v1\`. Write the training and evaluation functions as new importable modules (`scripts\s09_pipeline.py`) that verify `PLAN_HASH.txt` and the frozen-input hashes on import.

### Tests (each is one CHECK line with a stated condition)

| Test | Condition |
|---|---|
| T1 Shuffled labels | Pooled out-of-fold AUROC of logistic regression and of XGBoost (fixed hyperparameters) on 5 label permutations: mean in 0.48 to 0.52, and every bootstrap CI contains 0.5. AUPRC within ±0.01 of prevalence. |
| T2 Planted EHR signal | Add a synthetic feature `x = N(0,1) + 0.7416·y` (target single-feature AUROC about 0.70). Recovered pooled AUROC within ±0.03 of 0.70, and the feature ranks in the top 3 by permutation importance. |
| T3 Planted image signal | Add `0.7416·y` to one random embedding coordinate. CXR-only and fusion recover AUROC ≥ 0.65. |
| T4 Key alignment | With the planted image signal, shuffling embedding rows relative to `note_id` drops AUROC to 0.5 ± 0.03, proving the merge keys matter and are correct. |
| T5 Determinism | Running the same seed twice gives identical fold files (hash) and identical predictions (max absolute difference ≤ 1e-7, with `n_jobs = 1` for the test). |
| T6 Fold integrity | No `subject_id` on both sides of any fold for any model and repeat; every event appears exactly once per repeat in the out-of-fold predictions; CXR-subset folds equal full-file folds. |
| T7 Metric correctness | AUROC and AUPRC match scikit-learn on small known examples; net benefit matches a hand-computed toy case; the subject-clustered bootstrap reproduces under a fixed seed. |
| T8 Bootstrap coverage | On simulated data with known AUROC, the 95% subject-clustered bootstrap CI covers the truth in 90 to 98% of 200 simulations. |
| T9 Frozen inputs | The pipeline refuses to run when a frozen file hash or the plan hash is altered (test on a copy: it must raise). |
| T10 Paired design | The paired comparison uses identical `note_id` sets in both arms (set equality printed). |

### Decision rules

| ID | Evidence | Decision |
|---|---|---|
| D9.1 | A test fails | One root-cause trace in the **new pipeline module** (never in frozen inputs); fix; rerun the whole step. A second failure of the same test → STOP S9. |
| D9.2 | T8 fails but T1 to T7 pass | Increase bootstrap B to 5,000 once and rerun T8. If it still fails, log it as a limitation and use percentile CIs with B = 5,000 in the final analysis. |

### Gate

All tests PASS. Write `STEP_9_COMPLETE.md` containing the line **"TRAINING MAY START"** and the training order from Section 5. Append to the registry. Stop.

---

## 5. After Step 9: training order (for reference; do not start without the human)

1. Floor baselines (age+sex, view+portable).
2. EHR-only on the full cohort (logistic regression, random forest, XGBoost).
3. EHR-only on the CXR subset (the paired comparison's control arm), plus EHR + view/portable.
4. CXR-only on frozen embeddings.
5. EHR+CXR fusion on identical events (the primary comparison).
6. Masked fusion on all events.
7. Sensitivity analyses, decision curves and value-of-information.

**Write-up limitations:** selection bias (the CXR subset is about 16.5% of the cohort and tied to ED presentation); a referred-to-CTPA population; repeat-CTPA non-independence; `yy09` ambiguity; charttime vs scan-time uncertainty; view and portable shortcuts; equivocal handling; date de-identification; single-hospital data (no prior admission means unknown); ED linkage covering only 58.4% of events; lab ordering-pattern effects; surgery during the current admission invisible by design.

---

## Appendix A: Decision register (pre-approved decisions)

The owner may veto any row by editing this table before the relevant step starts.

| ID | Decision | Step applied |
|---|---|---|
| A1 | v4c is kept untouched; all ED fixes are made in new code (Step 3A) | 3 |
| A2 | Temperature 30 to 45 treated as Celsius → °F; other out-of-range vitals → NaN | 3A |
| A3 | `ed_last_rhythm` dropped | 3A |
| A4 | Pain: plain numbers only, 0 to 10, otherwise NaN | 3A |
| A5 | Troponin I dropped (coverage < 2%); 51921 (pleural) excluded; NT-proBNP = {50963} | 3E |
| A6 | Censored lab results: `below_limit` / `above_limit` flags, below-limit value = L/2, above-limit value = L | 3E |
| A7 | Plausibility filtering before "latest value"; `ordered` defined before filtering | 3E |
| A8 | Missing `storetime` results excluded, never imputed | 3E |
| A9 | ICD groups split as in Section 2.6; superficial VTE separate; Budd-Chiari and migrans dropped; non-melanoma skin cancer dropped; COPD and asthma separate; bronchitis NOS dropped; unresolved codes excluded | 3B |
| A10 | Prior-admission filter is `dischtime < cutoff`, current `hadm_id` excluded | 3B |
| A11 | Chronic PE codes are a separate feature, never merged into VTE | 3B |
| A12 | Recent surgery = qualifying procedure in a prior admission within 28 days, by the code rules in Section 2.7 | 3B |
| A13 | `prior_pe_confirmed_event` uses `charttime ≤ cutoff − 24 h`, lives in a separate file, and is excluded from the primary feature lists | 3D |
| A14 | Primary feature list excludes race; race is a labelled sensitivity | 4, 7 |
| A15 | Folds are stratified by `pe_label × cxr24_eligible`; the frozen test split is a reported stratum | 5 |
| A16 | Audit-only keyed files (ids and numeric codes, no text) are permitted under `audit_only\` | all |
| A17 | Rule v3 adds thromb, clot, cta, angio, v/q and d-dimer variants; does not add troponin, BNP, anticoagulation or hypercoagulable terms | 2 |
| A18 | DenseNet121 ImageNet at 224 px, letterboxed; E0 primary, E1 border-masked sensitivity | 8 |

## Appendix B: Report skeleton (every step)

```
STEP <N> REPORT
run_id: <YYYYMMDD_HHMMSS>   timestamp: <ISO>
input table: <name> sha256: <...>   script sha256: <...>

CHECK <id> | condition: <text> | measured: <value> | status: PASS/FAIL/NOT RUN
...
DECISIONS: (see decisions_stepN.md)
REVIEW QUEUE: <count> items
NOT RUN: <list with reasons>
```

## Appendix C: Summary pasted into chat at the end of each step

- Run id and the verdict line (`STEP N: PASS` or `STEP N: STOP S<k>`).
- The CHECK table, copied verbatim from the report file.
- The decisions table (IDs and outcomes only).
- The review queue.
- The list of new files with their sha256.

## Appendix D: Lessons that shaped these rules

- A masking loop over a column list can silently blank an indicator column. Compute indicators after masking, and assert them.
- A check that compares a column to itself, or two derivations that share logic, proves nothing. Independent means no shared code (H8).
- Left joins create null rows. Count at the event level before drawing conclusions from row counts.
- A potential-coverage figure must be checked for post-cutoff data.
- Free-text columns with many spellings (rhythm, pain, race) need an explicit, label-free encoding rule.
- Chat summaries typed by hand have contained untraceable numbers. Only report files written by code count.
- Expect a realistic EHR AUROC of about 0.65 to 0.75 at best for a referred population. That is a guess, not a target. A weak signal is a finding, not a blocker.
