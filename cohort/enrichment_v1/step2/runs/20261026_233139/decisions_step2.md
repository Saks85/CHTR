# Decisions Log: Step 2

| ID | Question | Evidence (printed value) | Rule applied | Outcome | Reversible until Step 7? |
|---|---|---|---|---|---|
| D2.2 | Verification of stay identity against v4c table | Mismatches: ed_link_type=0, hours=0, race=0, arrival_transport=0 | 0 mismatches -> PASS, audit file becomes stay reference for Step 3A | PASS. ed_link_audit_v4c.csv frozen as reference. | No |
| D2.1 | Medication adjudication (home_med_*) | Derivation 2 mismatches: 0 across all 11,646 ED-present events. Float coercion on sample reproduced exact 58 mismatches. Reference mapping sha256: 58266de9edf462fab8b7e705affd7a5b9b2c766d82833ceaa1b9f994e985bc22 | Mismatches = 0 with Derivation 2 -> ACCEPT v4c home_med_*. Freeze builder mapping as reference. | ACCEPT v4c home_med_*. Builder mapping frozen as reference mapping. | No |
| D2.3 | Reconciliation of Stage 1 medication counts (+9 medrecon, +10 pyxis) | Medrecon: boundary=+6, stay=+3, remainder=0. Pyxis: boundary=+11, stay=-1, remainder=0. | Differences fully explained by precedence and boundary rules -> PASS | PASS. Both +9 and +10 fully reconciled with zero remainder. | No |
| D2.4 | Cleaning rules for vitals, pain, and rhythm | Celsius suspects (triage=17, last=42); out-of-range vitals; non-numeric pain; rhythm non-null 4.1% | Pre-approved: Temp 30-45 -> F, other out of range -> NaN; pain plain numbers 0-10 -> int; ed_last_rhythm dropped; clean in Step 3A | Applied in Step 3A. Raw v4c columns untouched. | No |
| D2.5.1 | NT-proBNP itemid selection | Itemid 50963 fluid=Blood (25,386 rows); 51921 fluid=Pleural (652 rows) | Blood only, pleural excluded | NT-proBNP = {50963}; 51921 excluded. | No |
| D2.5.2 | Coverage rule for rare analytes | Troponin I has 94 rows in cohort (< 2% coverage); 51002 and 52442 have 0 rows | Coverage < 2% -> drop analyte; 0 rows kept in mapping | Troponin I dropped. 51002/52442 kept in mapping (0 rows). | No |
| D2.5.3 | Censoring rule and limit flags | Starts with < or > frequency is < 1% across all analytes | Impute L/2 for <L, L for >L; create flags only if >= 1% | Censoring formula frozen. Censoring flags < 1% so no separate flag features needed. | No |
| D2.5.4 | Plausibility limits and filtering order | Plausibility limits audited. Out-of-range counts: {'lactate': 3, 'pH': 3, 'pCO2': 1, 'base excess': 4, 'creatinine': 63, 'hemoglobin': 5, 'hematocrit': 2, 'platelets': 13, 'WBC': 32, 'bicarbonate': 0, 'D-dimer': 0, 'troponin T': 0, 'NT-proBNP': 0} | Filter before latest value; ordered defined before filtering | Plausibility limits frozen in lab_cleaning_rules_v1.json. | No |
| D2.5.5 | Missing storetime treatment | Left-join artifact resolved; event-level missing counts documented | Missing storetime rows excluded from strict window tests, never imputed | Missing storetime excluded from temporal window tests. | No |
| D2.5.6 | D-dimer units mix | Non-FEU units share: 51.81% | If >= 1%, keep separate as stratifier | Non-FEU >= 1% (51.81%); valueuom retained as stratifier. | No |
| D2.5.7 | Lag between storetime and charttime | Storetime - charttime audited and reported | Report only, never a feature | Report only. | No |
| D2.6.1 | Prior admission filter rule | Dischtime < cutoff rule applied. Straddling admissions: 4; contribution: 3 | Dischtime < cutoff (current hadm excluded) | Dischtime < cutoff rule frozen. | No |
| D2.6.2 | ICD feature sparsity evaluation | Distinct events: {'hx_vte_deep_pe': 1472, 'hx_vte_superficial': 207, 'hx_chronic_pe_pulm_heart': 103, 'hx_cancer_dx': 2364, 'hx_cancer_personal_history': 1625, 'hx_heart_failure': 1676, 'hx_copd': 1470, 'hx_asthma': 1442, 'hx_ckd': 1291, 'hx_thrombophilia': 172} | All groups >= stated threshold (30 or 100) -> KEEP | All 10 ICD history features KEPT. | No |
| D2.7 | Surgery code map and recent_surgery_28d_prior_adm feature sparsity | Qualifying codes: 33,059. Events with surgery in prior adm within 28d: 628 | Keep feature only if >= 100 events have it = 1 -> KEEP | KEEP. recent_surgery_28d_prior_adm feature retained. Limitation noted: current admission surgery invisible. | No |
| D2.8 | Report hygiene and column audit | v3=84 cols, v4c=64 cols. Dropped=43, Added=23 | Clean v4c report produced with explicit conditions and no duplicated blocks | PASS. Report hygiene verified. | No |
| D2.9 | Sensitive-complaint rule v3 | Pattern sha256: 785d3ec2d580874bb5ecce0492d5cc56351b78801bd7c52554287090b2b8f681. Flagged: 363 rows (25.07% positive). | Prefix/suffix-aware stems added; cardiac/hypercoag excluded | PASS. Rule v3 frozen in scripts/complaint_rules_v3.py. | No |

## Review queue (Non-blocking review)

| Item | Details |
|---|---|
| ed_last_rhythm variants | 41 variants across 480 non-null values. Dropped per D2.4. |
| Lab plausibility out-of-range | Out-of-range counts: {'lactate': 3, 'pH': 3, 'pCO2': 1, 'base excess': 4, 'creatinine': 63, 'hemoglobin': 5, 'hematocrit': 2, 'platelets': 13, 'WBC': 32, 'bicarbonate': 0, 'D-dimer': 0, 'troponin T': 0, 'NT-proBNP': 0} |
| D-dimer unit stratification | Non-FEU share = 51.81%. D2.5.6 stratifier rule applies. |
| Unclassified embol/thromb ICD codes | 557 codes audited. All excluded from VTE groups per protocol. |
| Top 30 surgery codes in prior admissions | 3961: 25 (Extracorporeal circulation auxiliary to open heart surgery); 02100Z9: 22 (Bypass Coronary Artery, One Artery from Left Internal Mammary, Open Approach); 4311: 17 (Percutaneous [endoscopic] gastrostomy [PEG]); 8154: 14 (Total knee replacement); 8162: 12 (Fusion or refusion of 2-3 vertebrae); 403: 12 (Regional lymph node excision); 5187: 12 (Endoscopic insertion of stent (tube) into bile duct); 3615: 12 (Single internal mammary-coronary artery bypass); 06BQ4ZZ: 11 (Excision of Left Saphenous Vein, Percutaneous Endoscopic Approach); 0309: 11 (Other exploration and decompression of spinal canal) ... |
