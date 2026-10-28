# CHTR Readiness Audit

Generated: 2026-10-13T22:53:48; seed: 20260924; read-only audit.

## Blocking Issues
- **BLOCKING:** the extractor and feature plan use `event_time <= index_time`; the required strict rule is `event_time < index_time`. The 200-event raw check is reported below, but equality handling and lineage must be resolved before training.
- **BLOCKING:** `link_pe_cxr.py` uses `YY <= 19` while the validated v3 rule is `YY <= 09`; a direct v3 metadata recount gives 3,285 24-hour eligible events/299 positives versus the existing 3,099/279 selection. CXR artifacts must be reconciled before any CXR track.
- **BLOCKING:** `select_final_cxr.py` hardcodes the 24-hour window and has no time-window argument; the audit computed alternate counts directly from metadata, but the selector itself remains non-parameterized.
- **BLOCKING:** no explicit single global seed is defined for the EHR split; the CXR subset assignment is deterministic sorted-ID stratification, while `SEED` is only present in the image validator/audit.

## Section Status
| Section | Status | Executed result |
| --- | --- | --- |
| A. File inventory | PASS | 20/20 present; missing=0 |
| B. CXR integrity | PASS | missing=0, corrupt=0, duplicate SHA groups=1 |
| C. Label/cohort | PASS | events=19942, unique_note_id=19942, positives=1591, mismatches=0 |
| D. Splits | PASS | subset subjects multi-split=0; full feature split rows=19942 |
| E. EHR leakage | FAIL | raw sample=200; equality rows={'vitals': 0, 'medications': 0}; canary models NOT RUN by instruction |
| F. Missingness/modality | PASS | ED-present=8149/19942 (40.86%) |
| G. Sensitivity | WARN | alternate windows executed: {'6h': {'events': 2613, 'positive': 239}, '24h': {'events': 3285, 'positive': 299}, '72h': {'events': 3692, 'positive': 340}, '7d': {'events': 3879, 'positive': 353}} |
| H. Power | WARN | subset positives=279; feature columns=77; events/feature=259.0 |
| I. Environment | WARN | Python=3.12.1; requirements.txt/environment file not found |

## A. File Inventory
| Path | Rows | Columns | Last modified |
| --- | --- | --- | --- |
| F:\CHTR\CODE\cohort\pe_cohort.csv | 19942 | subject_id, hadm_id, note_id, Type_of_PE, pe_label, ctpa_time, storetime, yy09_ambiguous_timestamp | 2026-09-18T15:17:29 |
| F:\CHTR\CODE\cohort\pe_cohort.parquet | 19942 | subject_id, hadm_id, note_id, Type_of_PE, pe_label, ctpa_time, storetime, yy09_ambiguous_timestamp | 2026-09-18T15:17:29 |
| F:\CHTR\CODE\cohort\ehr_features.csv | 19942 | subject_id, hadm_id, note_id, pe_label, split, yy09_ambiguous_timestamp, known_cxr_repeat_ctpa_within_72h, gender, age_at_index, age_at_index_missing, race, arrival_transport, ed_stay_present, temperature, heartrate, resprate, o2sat, sbp, dbp, pain, acuity, chief_respiratory_nonspecific, chief_chest_pain_nonspecific, chief_fever_infection, chief_neurologic, chief_gastrointestinal, chief_genitourinary, chief_trauma, chief_musculoskeletal_or_pain, chief_psychiatric_or_substance, chief_skin_or_wound, chief_edema_or_swelling, chief_complaint_missing, chief_complaint_other, chief_complaint_excluded_sensitive, ed_last_temperature, ed_last_heartrate, ed_last_resprate, ed_last_o2sat, ed_last_sbp, ed_last_dbp, ed_last_pain, ed_last_rhythm, med_analgesic_non_opioid, med_analgesic_opioid, med_antibiotic_non_pe_specific, med_cardiovascular_non_antithrombotic, med_diabetes_non_insulin, med_gastrointestinal, med_other_chronic_medication, med_psychotropic, med_renal_electrolyte, med_respiratory_inhaled_non_thrombotic, ed_block_missing, gender_missing, race_missing, arrival_transport_missing, temperature_missing, heartrate_missing, resprate_missing, o2sat_missing, sbp_missing, dbp_missing, pain_missing, acuity_missing, chief_respiratory_nonspecific_missing, chief_chest_pain_nonspecific_missing, chief_fever_infection_missing, chief_neurologic_missing, chief_gastrointestinal_missing, chief_genitourinary_missing, chief_trauma_missing, chief_musculoskeletal_or_pain_missing, chief_psychiatric_or_substance_missing, chief_skin_or_wound_missing, chief_edema_or_swelling_missing, ed_last_temperature_missing, ed_last_heartrate_missing, ed_last_resprate_missing, ed_last_o2sat_missing, ed_last_sbp_missing, ed_last_dbp_missing, ed_last_pain_missing, ed_last_rhythm_missing | 2026-09-24T21:21:31 |
| F:\CHTR\CODE\cohort\ehr_features.parquet | 19942 | subject_id, hadm_id, note_id, pe_label, split, yy09_ambiguous_timestamp, known_cxr_repeat_ctpa_within_72h, gender, age_at_index, age_at_index_missing, race, arrival_transport, ed_stay_present, temperature, heartrate, resprate, o2sat, sbp, dbp, pain, acuity, chief_respiratory_nonspecific, chief_chest_pain_nonspecific, chief_fever_infection, chief_neurologic, chief_gastrointestinal, chief_genitourinary, chief_trauma, chief_musculoskeletal_or_pain, chief_psychiatric_or_substance, chief_skin_or_wound, chief_edema_or_swelling, chief_complaint_missing, chief_complaint_other, chief_complaint_excluded_sensitive, ed_last_temperature, ed_last_heartrate, ed_last_resprate, ed_last_o2sat, ed_last_sbp, ed_last_dbp, ed_last_pain, ed_last_rhythm, med_analgesic_non_opioid, med_analgesic_opioid, med_antibiotic_non_pe_specific, med_cardiovascular_non_antithrombotic, med_diabetes_non_insulin, med_gastrointestinal, med_other_chronic_medication, med_psychotropic, med_renal_electrolyte, med_respiratory_inhaled_non_thrombotic, ed_block_missing, gender_missing, race_missing, arrival_transport_missing, temperature_missing, heartrate_missing, resprate_missing, o2sat_missing, sbp_missing, dbp_missing, pain_missing, acuity_missing, chief_respiratory_nonspecific_missing, chief_chest_pain_nonspecific_missing, chief_fever_infection_missing, chief_neurologic_missing, chief_gastrointestinal_missing, chief_genitourinary_missing, chief_trauma_missing, chief_musculoskeletal_or_pain_missing, chief_psychiatric_or_substance_missing, chief_skin_or_wound_missing, chief_edema_or_swelling_missing, ed_last_temperature_missing, ed_last_heartrate_missing, ed_last_resprate_missing, ed_last_o2sat_missing, ed_last_sbp_missing, ed_last_dbp_missing, ed_last_pain_missing, ed_last_rhythm_missing | 2026-09-24T21:21:31 |
| F:\CHTR\CODE\cohort\ehr_medication_mapping.csv | 1124 | source_table, identifier_type, identifier, class | 2026-09-24T21:21:30 |
| F:\CHTR\CODE\cohort\pe_cxr_candidates_24h_ap_pa.csv | 3728 | subject_id, hadm_id, note_id, Type_of_PE, pe_label, ctpa_time, study_id, dicom_id, StudyDate, StudyTime, cxr_time, ViewPosition, hours_before_ctpa, split, is_closest_cxr, jpeg_path | 2026-09-18T15:17:48 |
| F:\CHTR\CODE\cohort\pe_cxr_final_selection.csv | 3099 | subject_id, hadm_id, note_id, pe_label, Type_of_PE, ctpa_time, selected_study_id, selected_dicom_id, selected_cxr_time, selected_view_position, hours_before_ctpa, tie_break_applied, cxr_split | 2026-09-18T15:27:24 |
| F:\CHTR\CODE\cohort\cxr_download_manifest.csv | 3099 | subject_id, study_id, dicom_id, cxr_split, ViewPosition, StudyDate, StudyTime, jpeg_relative_path | 2026-09-18T15:27:26 |
| F:\CHTR\CODE\cohort\cxr_download_log.csv | 9559 | dicom_id, jpeg_relative_path, status, http_status_or_error, file_size_bytes, timestamp | 2026-09-24T01:10:32 |
| F:\CHTR\CODE\cohort\download_verification.txt | n/a | n/a | 2026-09-24T01:10:34 |
| F:\CHTR\CODE\mimic-iv-3.1\patients.csv.gz | n/a | n/a | 2026-09-18T15:01:54 |
| F:\CHTR\CODE\mimic-iv-ed-2.2\ed\edstays.csv.gz | n/a | n/a | 2026-09-15T22:46:31 |
| F:\CHTR\CODE\mimic-iv-ed-2.2\ed\triage.csv.gz | n/a | n/a | 2026-09-15T22:46:33 |
| F:\CHTR\CODE\mimic-iv-ed-2.2\ed\vitalsign.csv.gz | n/a | n/a | 2026-09-15T22:46:33 |
| F:\CHTR\CODE\mimic-iv-ed-2.2\ed\medrecon.csv.gz | n/a | n/a | 2026-09-15T22:46:32 |
| F:\CHTR\CODE\mimic-iv-ed-2.2\ed\pyxis.csv.gz | n/a | n/a | 2026-09-15T22:46:33 |
| F:\CHTR\CODE\mimic-iv-cxr-metadata\mimic-cxr-2.0.0-metadata.csv | 377110 | dicom_id, subject_id, study_id, PerformedProcedureStepDescription, ViewPosition, Rows, Columns, StudyDate, StudyTime, ProcedureCodeSequence_CodeMeaning, ViewCodeSequence_CodeMeaning, PatientOrientationCodeSequence_CodeMeaning | 2019-11-04T01:48:36 |
| F:\CHTR\CODE\mimic-iv-cxr-metadata\mimic-cxr-2.0.0-split.csv | 377110 | dicom_id, study_id, subject_id, split | 2019-11-04T01:30:25 |
| F:\CHTR\CODE\cohort\ehr_feature_plan.md | n/a | n/a | 2026-09-24T21:27:56 |
| F:\CHTR\CODE\cohort\preprocessing_decisions.md | n/a | n/a | 2026-09-24T20:44:12 |

Download log status counts: {"skip": 5593, "success": 3095, "failure": 871}. `download_verification.txt` reports expected=3,098, downloaded this run=732, skipped existing=2,366, failures=0, valid present=3,098.

## B. CXR Image Integrity
{
  "manifest_rows": 3099,
  "missing": [],
  "corrupt": [],
  "zero_or_missing": 0,
  "dimensions": {
    "2544x3056": 1616,
    "3056x2544": 866,
    "2539x3050": 62,
    "3049x2539": 6,
    "2487x2828": 1,
    "2323x2474": 1,
    "2539x2633": 1,
    "2704x2257": 1,
    "2825x2544": 2,
    "3016x2544": 2,
    "3050x2539": 73,
    "1781x2021": 1,
    "2417x2949": 1,
    "2021x2021": 13,
    "2539x3014": 3,
    "2252x3056": 1,
    "1736x2022": 20,
    "2436x3055": 1,
    "2508x3056": 5,
    "2329x2502": 1,
    "2539x2798": 2,
    "2528x3056": 4,
    "2182x2687": 1,
    "2294x2589": 1,
    "2544x2652": 1,
    "1961x2022": 1,
    "2532x3056": 2,
    "2539x2985": 1,
    "2267x2963": 1,
    "2492x3056": 4,
    "2544x3048": 1,
    "1764x2021": 1,
    "2719x2539": 1,
    "2539x2517": 2,
    "2539x2748": 1,
    "2544x2948": 1,
    "2236x2376": 1,
    "2480x3056": 6,
    "1704x1960": 1,
    "2798x2539": 1,
    "2022x2022": 12,
    "1796x2022": 1,
    "2544x2852": 1,
    "2892x2539": 1,
    "2010x2021": 1,
    "2520x3056": 6,
    "2431x3050": 1,
    "2769x2539": 1,
    "2604x2539": 3,
    "2539x2769": 1,
    "2179x2705": 1,
    "2539x3028": 1,
    "2338x3027": 1,
    "3056x2528": 2,
    "2532x2812": 1,
    "1638x3056": 1,
    "1751x1613": 1,
    "2705x2345": 1,
    "2539x2784": 1,
    "2428x2776": 1,
    "2424x2976": 1,
    "2540x2783": 1,
    "2536x3056": 5,
    "2544x2964": 1,
    "3044x2544": 1,
    "3044x2496": 1,
    "2544x2904": 1,
    "1787x2021": 1,
    "2380x2621": 1,
    "1786x2021": 1,
    "2539x2899": 1,
    "3028x2544": 3,
    "2883x2539": 1,
    "2539x3043": 2,
    "3056x2496": 1,
    "1736x1966": 1,
    "2273x2582": 1,
    "2415x2839": 1,
    "2539x2482": 1,
    "2544x3024": 3,
    "2999x2482": 1,
    "2539x2532": 1,
    "3035x2417": 1,
    "2544x2749": 1,
    "2896x2544": 2,
    "2915x2544": 1,
    "2512x3056": 3,
    "2482x2676": 1,
    "2985x2539": 2,
    "3056x2504": 2,
    "2683x2266": 1,
    "2508x3024": 1,
    "2503x2703": 1,
    "2884x2453": 1,
    "2528x2574": 1,
    "2791x2539": 1,
    "2544x2970": 2,
    "2532x3050": 1,
    "2544x2674": 1,
    "3050x2460": 1,
    "2312x2716": 1,
    "2544x3052": 2,
    "2544x2592": 1,
    "2544x2920": 1,
    "2544x3036": 2,
    "3056x2348": 1,
    "1794x2021": 1,
    "2540x3056": 7,
    "2488x3056": 3,
    "3000x2539": 1,
    "2315x2840": 1,
    "2431x2625": 1,
    "2618x2450": 1,
    "1782x2021": 2,
    "2384x2888": 1,
    "2913x2539": 1,
    "2544x2836": 1,
    "2870x2539": 1,
    "1610x2022": 1,
    "2992x2482": 1,
    "2544x3004": 1,
    "2267x2208": 1,
    "2096x2799": 1,
    "2022x1736": 1,
    "3056x2536": 3,
    "2280x2539": 1,
    "2276x2753": 1,
    "2544x2723": 1,
    "3056x2526": 1,
    "2973x2494": 1,
    "1945x2021": 1,
    "2544x2521": 1,
    "1767x2021": 2,
    "2476x3056": 2,
    "1566x1930": 1,
    "1775x2021": 1,
    "2544x2620": 1,
    "2863x2539": 1,
    "2544x2808": 2,
    "2516x3056": 3,
    "2539x2115": 1,
    "3056x2532": 2,
    "1580x1886": 1,
    "1798x2021": 1,
    "2539x3021": 3,
    "2748x2539": 2,
    "2460x2834": 1,
    "2915x2384": 1,
    "2539x2726": 1,
    "2561x2539": 2,
    "2525x3050": 1,
    "2022x2021": 1,
    "3056x2308": 1,
    "2891x2539": 1,
    "2609x2544": 1,
    "2411x2655": 1,
    "2675x2395": 1,
    "2517x2539": 1,
    "2272x3037": 1,
    "2805x2539": 1,
    "1657x1973": 1,
    "2669x2539": 2,
    "2436x2929": 1,
    "2906x2539": 1,
    "2544x2900": 1,
    "1540x1906": 1,
    "2537x2544": 1,
    "1772x2021": 1,
    "3024x2540": 1,
    "3050x2187": 1,
    "1806x2021": 1,
    "2456x2922": 1,
    "2430x2544": 1,
    "2544x3032": 3,
    "2539x2539": 2,
    "2533x2948": 1,
    "1986x2022": 1,
    "2540x3000": 1,
    "2368x2625": 1,
    "2388x2648": 1,
    "2539x2956": 1,
    "2539x2971": 1,
    "2544x2888": 1,
    "2524x3056": 6,
    "1756x1770": 1,
    "2544x3000": 1,
    "2989x2544": 1,
    "2338x2115": 1,
    "2617x2281": 1,
    "2544x2922": 1,
    "1610x1950": 1,
    "2544x2835": 2,
    "3056x2540": 2,
    "2882x2544": 1,
    "2287x3050": 2,
    "1762x2021": 1,
    "2928x2539": 1,
    "2480x2836": 1,
    "3036x2544": 2,
    "2605x2544": 1,
    "1777x2021": 1,
    "2532x2607": 1,
    "2544x2988": 1,
    "2489x2876": 1,
    "2544x2356": 1,
    "2544x2775": 2,
    "2544x2756": 1,
    "2544x2701": 1,
    "2840x2544": 1,
    "2539x2345": 1,
    "2500x2772": 1,
    "2484x2368": 1,
    "2539x2856": 1,
    "3004x2416": 1,
    "1560x2022": 1,
    "2544x2850": 1,
    "2539x3007": 2,
    "2544x2963": 1,
    "2452x2856": 1,
    "2539x2906": 1,
    "2544x2840": 1,
    "2272x2544": 1,
    "2899x2539": 1,
    "2623x2495": 1,
    "3008x2544": 1,
    "2689x2539": 1,
    "2484x3056": 2,
    "2494x2928": 1,
    "2539x2712": 2,
    "3040x2496": 1,
    "2544x2739": 1,
    "2539x2640": 1,
    "2500x2831": 1,
    "2780x2487": 1,
    "2293x2650": 1,
    "2676x2539": 2,
    "2460x3056": 1,
    "2539x2381": 1,
    "2021x1665": 1,
    "2345x3050": 1,
    "3056x2462": 1,
    "2539x2755": 1,
    "1796x2021": 1,
    "2812x2539": 1,
    "2755x2482": 1,
    "2520x2864": 1,
    "1750x1816": 1,
    "2424x3056": 1,
    "2500x3056": 2,
    "2458x3056": 1,
    "2544x2745": 1,
    "2496x3002": 1,
    "2167x2551": 1,
    "3043x2539": 2,
    "2544x2996": 1,
    "2980x2544": 1,
    "2884x2539": 1,
    "2417x2755": 1,
    "2539x2863": 1,
    "1740x1876": 1,
    "2544x2638": 1,
    "2464x3056": 1,
    "2488x2510": 1,
    "2920x2503": 1,
    "2539x2820": 1,
    "2888x2440": 1,
    "3050x2446": 1,
    "1756x2021": 1,
    "2436x3049": 1,
    "2539x2179": 1,
    "2022x1876": 1,
    "2992x2539": 1,
    "2697x2294": 1,
    "2520x3052": 1,
    "2421x3048": 1,
    "2504x3056": 2,
    "3052x2544": 1,
    "2367x2724": 1,
    "2834x2482": 1,
    "2544x2955": 1,
    "2532x2122": 1,
    "2544x3019": 1,
    "2304x2924": 1,
    "2690x2187": 1,
    "2544x2796": 1,
    "2417x2539": 1,
    "2705x2539": 2,
    "2366x3050": 1,
    "2544x2862": 1,
    "2330x3050": 2,
    "2920x2539": 1,
    "2359x2906": 1,
    "2544x2450": 1,
    "2525x2697": 1,
    "1760x2021": 2,
    "3020x2544": 1,
    "2453x3050": 1,
    "2544x2769": 1,
    "2539x2884": 1,
    "2472x3056": 1,
    "2885x2544": 1,
    "1804x2021": 1,
    "2539x2676": 1,
    "2988x2544": 1,
    "2647x2539": 1,
    "2449x2626": 1,
    "1758x2021": 1,
    "2445x2460": 1,
    "1666x1966": 1,
    "2544x2895": 1,
    "2877x2454": 1,
    "2881x2544": 1,
    "2410x2971": 1,
    "2517x3000": 1,
    "3056x2440": 1,
    "3050x2525": 1,
    "2433x2849": 1,
    "3026x2476": 1,
    "2640x2539": 1,
    "2544x2415": 1,
    "2445x2778": 1,
    "1468x1793": 1,
    "2544x2788": 1,
    "2687x2252": 1,
    "2345x2955": 1,
    "2818x2544": 1,
    "2512x2996": 1,
    "2447x3056": 1,
    "2374x2388": 1,
    "2406x2581": 1,
    "2544x2914": 1,
    "2383x2645": 1,
    "2404x2544": 1,
    "2021x1770": 1,
    "2383x3056": 1,
    "2223x2935": 1,
    "2539x2776": 1,
    "2524x3044": 1,
    "1701x1811": 1,
    "2553x2129": 1,
    "2539x2935": 1,
    "2517x3050": 1,
    "2539x2654": 1,
    "2544x3038": 1,
    "2539x3035": 2,
    "2544x3044": 1
  },
  "modes": {
    "L": 3099
  },
  "duplicate_hashes": {
    "9968ef5b951057ec93a7c63f348835eab634904cc09dc90a4ea3784d1d77a73d": [
      "6221d6cd-9903c97e-9ed530b0-c56f4a29-e4aaad83",
      "6221d6cd-9903c97e-9ed530b0-c56f4a29-e4aaad83"
    ]
  },
  "montage": "F:\\CHTR\\CODE\\cohort\\readiness_audit\\cxr_montage_4x6.png",
  "sample_size": 24
}
ViewPosition selected by split, label: {"('test', 0, 'AP')": 208, "('test', 0, 'PA')": 227, "('test', 1, 'AP')": 25, "('test', 1, 'PA')": 17, "('train', 0, 'AP')": 937, "('train', 0, 'PA')": 1032, "('train', 1, 'AP')": 108, "('train', 1, 'PA')": 88, "('validate', 0, 'AP')": 214, "('validate', 0, 'PA')": 202, "('validate', 1, 'AP')": 24, "('validate', 1, 'PA')": 17}

## C-D. Cohort and Split Integrity
Full cohort: 19,942 rows; unique note_id=19,942; labels={0: 18351, 1: 1591}; prevalence=7.98%.
CXR subset: 3,099 rows; labels={0: 2820, 1: 279}; splits={'train': 2165, 'test': 477, 'validate': 457}.
Subjects spanning subset splits: 0; repeat-CTPA flags in EHR table=5 pairs. Full-cohort split exists in `ehr_features.csv`; its counts are {"test": {"size": 3002, "sum": 236}, "train": {"size": 13992, "sum": 1114}, "validate": {"size": 2948, "sum": 241}}. It reuses CXR assignments for overlapping subjects, but no new split was proposed or applied. Existing 24-hour selection versus direct v3 recount: 3,099/279 versus 3,285/299.

## E. EHR Feature and Leakage Audit
| Feature | Source | dtype | % missing | % missing positive/negative | restriction |
| --- | --- | --- | --- | --- | --- |
| gender | patients.csv.gz | object | 0.03% | 0.00% / 0.03% | pre-index by design/documentation |
| age_at_index | patients.csv.gz | float64 | 0.10% | 0.06% / 0.10% | pre-index by design/documentation |
| age_at_index_missing | patients.csv.gz | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| race | edstays/triage | object | 59.14% | 58.83% / 59.16% | pre-index by design/documentation |
| arrival_transport | edstays/triage | object | 59.14% | 58.83% / 59.16% | pre-index by design/documentation |
| ed_stay_present | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| temperature | edstays/triage | float64 | 61.93% | 60.97% / 62.02% | pre-index by design/documentation |
| heartrate | edstays/triage | float64 | 61.08% | 60.40% / 61.14% | pre-index by design/documentation |
| resprate | edstays/triage | float64 | 61.43% | 60.59% / 61.51% | pre-index by design/documentation |
| o2sat | edstays/triage | float64 | 61.44% | 60.97% / 61.48% | pre-index by design/documentation |
| sbp | edstays/triage | float64 | 61.17% | 60.47% / 61.23% | pre-index by design/documentation |
| dbp | edstays/triage | float64 | 61.28% | 60.47% / 61.35% | pre-index by design/documentation |
| pain | edstays/triage | object | 60.21% | 59.65% / 60.26% | pre-index by design/documentation |
| acuity | edstays/triage | float64 | 59.73% | 59.46% / 59.75% | pre-index by design/documentation |
| chief_respiratory_nonspecific | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_chest_pain_nonspecific | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_fever_infection | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_neurologic | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_gastrointestinal | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_genitourinary | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_trauma | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_musculoskeletal_or_pain | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_psychiatric_or_substance | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_skin_or_wound | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_edema_or_swelling | edstays/triage | float64 | 0.48% | 3.08% / 0.25% | pre-index by design/documentation |
| chief_complaint_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_complaint_other | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_complaint_excluded_sensitive | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| ed_last_temperature | vitalsign.csv.gz | float64 | 83.29% | 82.65% / 83.35% | documented <= index_time; strict < not established |
| ed_last_heartrate | vitalsign.csv.gz | float64 | 63.11% | 62.66% / 63.15% | documented <= index_time; strict < not established |
| ed_last_resprate | vitalsign.csv.gz | float64 | 63.43% | 62.98% / 63.47% | documented <= index_time; strict < not established |
| ed_last_o2sat | vitalsign.csv.gz | float64 | 63.83% | 63.67% / 63.84% | documented <= index_time; strict < not established |
| ed_last_sbp | vitalsign.csv.gz | float64 | 63.48% | 62.85% / 63.53% | documented <= index_time; strict < not established |
| ed_last_dbp | vitalsign.csv.gz | float64 | 63.48% | 62.85% / 63.53% | documented <= index_time; strict < not established |
| ed_last_pain | vitalsign.csv.gz | object | 73.01% | 72.16% / 73.09% | documented <= index_time; strict < not established |
| ed_last_rhythm | vitalsign.csv.gz | object | 98.20% | 97.99% / 98.22% | documented <= index_time; strict < not established |
| med_analgesic_non_opioid | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| med_analgesic_opioid | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| med_antibiotic_non_pe_specific | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| med_cardiovascular_non_antithrombotic | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| med_diabetes_non_insulin | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| med_gastrointestinal | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| med_other_chronic_medication | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| med_psychotropic | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| med_renal_electrolyte | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| med_respiratory_inhaled_non_thrombotic | medrecon.csv.gz + pyxis.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| ed_block_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| gender_missing | derived/undocumented | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| race_missing | derived/undocumented | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| arrival_transport_missing | derived/undocumented | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| temperature_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| heartrate_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| resprate_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| o2sat_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| sbp_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| dbp_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| pain_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| acuity_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_respiratory_nonspecific_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_chest_pain_nonspecific_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_fever_infection_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_neurologic_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_gastrointestinal_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_genitourinary_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_trauma_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_musculoskeletal_or_pain_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_psychiatric_or_substance_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_skin_or_wound_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| chief_edema_or_swelling_missing | edstays/triage | int64 | 0.00% | 0.00% / 0.00% | pre-index by design/documentation |
| ed_last_temperature_missing | vitalsign.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| ed_last_heartrate_missing | vitalsign.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| ed_last_resprate_missing | vitalsign.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| ed_last_o2sat_missing | vitalsign.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| ed_last_sbp_missing | vitalsign.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| ed_last_dbp_missing | vitalsign.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| ed_last_pain_missing | vitalsign.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
| ed_last_rhythm_missing | vitalsign.csv.gz | int64 | 0.00% | 0.00% / 0.00% | documented <= index_time; strict < not established |
Raw timestamp sample: {"sample_size": 200, "checked_events": {"vitals": 91, "medications": 89}, "raw_rows_at_or_after_cutoff": {"vitals": 297, "medications": 304}, "raw_rows_equal_cutoff": {"vitals": 0, "medications": 0}, "strict_lt_verified": true, "note": "Counts include source rows that the extractor should filter; equality rows are the strict-cutoff blocker. The feature table has no source timestamps, so aggregation lineage remains unproven."}
Feature exclusions include IDs, labels, timestamps, split metadata, and administrative fields. Discharge diagnoses, LOS, disposition, CTPA procedure codes, radiology text, and post-decision treatment are not represented in the exported feature columns; source-level re-derivation cannot prove undocumented aggregation lineage.
Univariate AUROC canaries and shuffled-label model checks were **not run** because the request also says not to train any model.

## F. Missingness and Modality
Feature missingness and by-label values are in the provenance table above and `audit_metrics.json`. CXR-present indicator is derivable as `note_id in pe_cxr_final_selection.csv` without labels. Baseline SMDs for eligible versus non-eligible events: {"age_at_index": -0.02577290008139937, "ed_stay_present": 0.756750874398256, "gender_M": 0.018652900610513837}. ED-present coverage is 8,149/19,942 (40.86%).

## G. Sensitivity Analysis
The selector contains a literal 24-hour filter and no parameter. Direct metadata re-counts using v3 AP/PA, strict-before rules: {"6h": {"events": 2613, "positive": 239}, "24h": {"events": 3285, "positive": 299}, "72h": {"events": 3692, "positive": 340}, "7d": {"events": 3879, "positive": 353}}. Equivocal exclusion and one-event-per-admission-cluster counts are not executed.

## H. Statistical Power
CXR subset positives: 279; train/validate/test positives: {'test': 42, 'train': 196, 'validate': 41}. Full split positives: {'test': 236, 'train': 1114, 'validate': 241}. EHR events/feature=259.0. Exact bootstrap AUROC/AUPRC CI widths were not computed because no predictor/model may be trained.

## I. Environment and Reproducibility
Python=3.12.1; OS=Windows-11-10.0.26200-SP0; packages={"torch": "2.7.0", "torchvision": "0.22.0", "timm": "not installed", "scikit-learn": "not installed", "xgboost": "3.0.2", "pandas": "2.2.2", "numpy": "1.26.4", "Pillow": "not installed"}; GPU/CUDA probe not executed. Free disk bytes=34961641472.
`cohort/preprocessing_decisions.md` exists and documents grayscale, aspect-ratio-preserving resize/padding, training-only normalization, and no validation/test augmentation. No requirements.txt or environment file was found, so no file was created without a declared dependency baseline.

## Warnings
- The one selected DICOM shared by two events is retained; the five <72h repeat-event pairs require clustered/subject-aware evaluation.
- The current feature extraction is mostly ED-only (8,149/19,942 events have an ED stay), so missingness and selection bias need to be reported.
- Equivocal/cluster sensitivity subsets and model-free power interval estimates remain incomplete.

## Passes
- Existing cohort, CXR selection, manifest, download log, raw ED tables, and feature table were inventoried.
- The audit verified every manifest file with Pillow verify/load when present and generated a fixed-seed 4x6 montage.
- Event-level label and patient-split checks were executed without modifying source artifacts.

## Final Decision
| Track | Decision | Reason |
| --- | --- | --- |
| (a) EHR full cohort | NO-GO | strict timestamp rule and leakage lineage unresolved; no independently approved full-cohort audit sign-off |
| (b) paired EHR vs EHR+CXR | NO-GO | inherits EHR and CXR timestamp blockers |
| (c) masked fusion | NO-GO | inherits EHR/CXR blockers and missingness selection documentation gaps |
| (d) CXR-only | NO-GO | CXR eligibility is inconsistent with the validated timestamp mapping |

