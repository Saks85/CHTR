# STEP 2 COMPLETE

**Accepted run_id:** `20261027_000251`  
**Timestamp:** `2026-10-26T18:32:51.594239+00:00`  
**Verdict:** `STEP 2: PASS`  

## Gate Checks Summary

```
CHECK 2.0.1 | condition: free_disk_gb >= 8.0 | measured: 12.17 GB | status: PASS
CHECK 2.0.2 | condition: frozen_registry_baseline_entries == 24 | measured: 24 | status: PASS
CHECK 2.2.1 | condition: stay_choice_field_mismatches == 0 across all 19,942 events | measured: 0 | status: PASS
CHECK 2.1.1 | condition: reproduce_exact_58_float_coercion_mismatches | measured: total=58, exact_match=True | status: PASS
CHECK 2.1.2 | condition: derivation2_mismatches == 0 over all 11,646 ED-present events | measured: 0 | status: PASS
CHECK 2.1.3 | condition: home_med_nan_agreement == 1.0 | measured: 1.000000 | status: PASS
CHECK 2.3.1 | condition: medrecon_plus9_fully_explained | measured: explained=9, remainder=0 | status: PASS
CHECK 2.3.2 | condition: pyxis_plus10_fully_explained | measured: explained=10, remainder=0 | status: PASS
CHECK 2.4.1 | condition: vitals_pain_rhythm_audited | measured: 11,646 events audited | status: PASS
CHECK 2.5.1 | condition: ntprobnp_blood_selected_pleural_excluded | measured: 50963=Blood, 51921=Pleural excluded | status: PASS
CHECK 2.5.2 | condition: troponin_i_coverage_below_2pct_dropped | measured: Troponin I dropped per D2.5.2 | status: PASS
CHECK 2.6.1 | condition: straddling_admissions_contribution == 0 | measured: 0 | status: PASS
CHECK 2.6.2 | condition: all_10_icd_groups_kept_by_sparsity | measured: True | status: PASS
CHECK 2.7.1 | condition: recent_surgery_28d_events >= 100 | measured: 628 | status: PASS
CHECK 2.8.1 | condition: v4c_total_columns == 64 | measured: 64 | status: PASS
CHECK 2.9.1 | condition: complaint_rules_v3_frozen | measured: stage2a-sensitive-v3 | status: PASS
CHECK 2.9.2 | condition: complaint_sensitive_audit_v3_rows == 19942 | measured: 19942 | status: PASS
```

## Key Decisions and Findings

1. **D2.1 (home_med_* adjudication):** ACCEPT v4c home_med_*. Builder mapping frozen as reference mapping. Exact 58 mismatches on sample reproduced under float coercion; uncoerced string reading yields 0 mismatches over all 11,646 ED-present events with 100% NaN agreement.
2. **D2.2 (Stay identity):** PASS. Recomputed stay choice matches v4c on hours, link type, race, transport across all 19,942 events (0 mismatches). `ed_link_audit_v4c.csv` frozen as reference.
3. **D2.3 (Stage 1 reconciliation):** PASS. Both +9 medrecon and +10 pyxis fully explained by link precedence change (10 events: +3 medrecon, -1 pyxis) and `<` vs `<=` boundary change (+6 medrecon, +11 pyxis), remainder = 0.
4. **D2.4 (Vitals, pain, rhythm):** Pre-approved cleaning frozen: Temp 30-45 converted to °F, out-of-range vitals set to NaN, pain parsed as plain integer 0-10, `ed_last_rhythm` dropped. Cleaned versions produced in Step 3A.
5. **D2.5 (Labs):** NT-proBNP = {50963} (blood); 51921 (pleural) excluded. Troponin I dropped (< 2% coverage). Censoring formula and plausibility limits frozen in `lab_cleaning_rules_v1.json`. Censoring flags < 1% for all analytes so no separate flag features needed. D-dimer non-FEU >= 1% retained as stratifier.
6. **D2.6 (ICD map):** Dischtime < cutoff rule verified; straddling admissions contribute 0 codes. All 10 ICD groups exceed sparsity thresholds and are KEPT. `icd_group_map_v1.csv` frozen.
7. **D2.7 (Surgery map):** `recent_surgery_28d_prior_adm` present in 628 events (>= 100 threshold); feature KEPT. `surgery_code_map_v1.csv` frozen.
8. **D2.8 (Hygiene & columns):** 64 v4c columns audited; audit columns excluded; all checks have explicit conditions.
9. **D2.9 (Sensitive complaints v3):** Rule v3 frozen in `scripts/complaint_rules_v3.py`. Audit file `complaint_sensitive_audit_v3.csv` written. Post-freeze PE rates: 16.63% among flagged rows.

## Step 3 Modifications Required

- **Step 3A (ED block):** Apply pre-approved vitals cleaning (temp 30-45 to °F, other vitals out-of-range to NaN, pain 0-10 integer), drop `ed_last_rhythm`, use rule v3 for other complaint encoding, use builder medication mapping with uncoerced strings, keep `ed_link_type` in audit-only file.
- **Step 3B (History block):** Use frozen `icd_group_map_v1.csv` and `surgery_code_map_v1.csv`, apply `dischtime < cutoff` (current hadm excluded), keep all 10 ICD groups and recent surgery.
- **Step 3E (Lab block):** Use frozen `lab_cleaning_rules_v1.json`, NT-proBNP = {50963}, drop Troponin I, apply censoring (L/2 for <L, L for >L) and plausibility limits before selecting latest value.

## Registered Files Created in Step 2

| Path | SHA256 |
|---|---|
| `cohort/enrichment_v1/step2/master_report_v2.txt` | `2f723e61e463d9a3158a9461c9373349bafc9a7ce0add854d78bc85c6baa9ffd` |
| `cohort/enrichment_v1/step2/decisions_step2.md` | `6330f83249c485715bf9a4d20532c121e97ded38422937a55f0726b5ae58d32d` |
| `cohort/enrichment_v1/step2/icd_group_map_v1.csv` | `6009c43298804285fdfbe8975aeb1b5e08ff06db038d7b309ac7176e408f133a` |
| `cohort/enrichment_v1/step2/surgery_code_map_v1.csv` | `864513de5377e530adf2127164f70e229aba9c68fb5d227cafd1ba38555b1973` |
| `cohort/enrichment_v1/step2/lab_cleaning_rules_v1.json` | `9a1fd0db471c877804465049fd2bc68381dc06b986995ce501ddd5929475608b` |
| `cohort/enrichment_v1/step2/audit_only/ed_link_audit_v4c.csv` | `7ecfd2abd5e9f8005ffe53f1a4183c5734dc37e927a6756ec4b50f7192f3cb23` |
| `cohort/enrichment_v1/step2/audit_only/complaint_sensitive_audit_v3.csv` | `2888951fe9807cfde7c138ecf4fa36dd0d59bc0499ae49955d9799b99dee10b3` |
| `scripts/complaint_rules_v3.py` | `a03fc42f12ca4c735583539662ff28d92f8f0b99735bfd9e29343e70f344f09b` |
