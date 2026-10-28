# CHTR Readiness Audit v3

Generated 2026-10-14T18:07:36. Diagnostic baselines/canaries only; no production model was trained.

## A. Feature-Label Alignment
{
  "feature_rows": 19942,
  "unique_feature_note_id": 19942,
  "cohort_rows": 19942,
  "cohort_unique_note_id": 19942,
  "join_missing_features": 0,
  "join_missing_cohort": 0,
  "row_order_note_id_equal": true
}
{
  "sample_size": 200,
  "checked_fields": {
    "age": 200,
    "triage": 736,
    "vitals": 696,
    "medications": 920,
    "ed_link": 200
  },
  "mismatch_count": 0,
  "mismatches": [],
  "independent_source": "raw patients, edstays, triage, vitalsign, medrecon, pyxis; no import from extract_ehr_features"
}
Every comparison was joined by note_id. The `row_order_note_id_equal` value is reported diagnostically and is not used for alignment.

## B. Coverage
{
  "per_feature": {
    "gender": {
      "ed_present_nonmissing_percent": 99.987728555651,
      "ed_absent_nonmissing_percent": 99.96608157381498
    },
    "age_at_index": {
      "ed_present_nonmissing_percent": 99.987728555651,
      "ed_absent_nonmissing_percent": 99.83888747562114
    },
    "age_at_index_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "race": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 0.0
    },
    "arrival_transport": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 0.0
    },
    "ed_stay_present": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "temperature": {
      "ed_present_nonmissing_percent": 93.15253405325808,
      "ed_absent_nonmissing_percent": 0.0
    },
    "heartrate": {
      "ed_present_nonmissing_percent": 95.23867959258806,
      "ed_absent_nonmissing_percent": 0.0
    },
    "resprate": {
      "ed_present_nonmissing_percent": 94.37967848815806,
      "ed_absent_nonmissing_percent": 0.0
    },
    "o2sat": {
      "ed_present_nonmissing_percent": 94.35513559946006,
      "ed_absent_nonmissing_percent": 0.0
    },
    "sbp": {
      "ed_present_nonmissing_percent": 95.01779359430606,
      "ed_absent_nonmissing_percent": 0.0
    },
    "dbp": {
      "ed_present_nonmissing_percent": 94.76009326297705,
      "ed_absent_nonmissing_percent": 0.0
    },
    "pain": {
      "ed_present_nonmissing_percent": 97.36163946496502,
      "ed_absent_nonmissing_percent": 0.0
    },
    "acuity": {
      "ed_present_nonmissing_percent": 98.55196956681802,
      "ed_absent_nonmissing_percent": 0.0
    },
    "chief_respiratory_nonspecific": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_chest_pain_nonspecific": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_fever_infection": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_neurologic": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_gastrointestinal": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_genitourinary": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_trauma": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_musculoskeletal_or_pain": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_psychiatric_or_substance": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_skin_or_wound": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_edema_or_swelling": {
      "ed_present_nonmissing_percent": 98.83421278684501,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_complaint_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_complaint_other": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_complaint_excluded_sensitive": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_last_temperature": {
      "ed_present_nonmissing_percent": 40.851638237820595,
      "ed_absent_nonmissing_percent": 0.0
    },
    "ed_last_heartrate": {
      "ed_present_nonmissing_percent": 90.2564731868941,
      "ed_absent_nonmissing_percent": 0.0
    },
    "ed_last_resprate": {
      "ed_present_nonmissing_percent": 89.47110074855811,
      "ed_absent_nonmissing_percent": 0.0
    },
    "ed_last_o2sat": {
      "ed_present_nonmissing_percent": 88.45257086759112,
      "ed_absent_nonmissing_percent": 0.0
    },
    "ed_last_sbp": {
      "ed_present_nonmissing_percent": 89.3361148607191,
      "ed_absent_nonmissing_percent": 0.0
    },
    "ed_last_dbp": {
      "ed_present_nonmissing_percent": 89.3361148607191,
      "ed_absent_nonmissing_percent": 0.0
    },
    "ed_last_pain": {
      "ed_present_nonmissing_percent": 66.03264204196833,
      "ed_absent_nonmissing_percent": 0.0
    },
    "ed_last_rhythm": {
      "ed_present_nonmissing_percent": 4.3686341882439566,
      "ed_absent_nonmissing_percent": 0.0
    },
    "med_analgesic_non_opioid": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "med_analgesic_opioid": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "med_antibiotic_non_pe_specific": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "med_cardiovascular_non_antithrombotic": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "med_diabetes_non_insulin": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "med_gastrointestinal": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "med_other_chronic_medication": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "med_psychotropic": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "med_renal_electrolyte": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "med_respiratory_inhaled_non_thrombotic": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_block_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "gender_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "race_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "arrival_transport_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "temperature_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "heartrate_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "resprate_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "o2sat_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "sbp_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "dbp_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "pain_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "acuity_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_respiratory_nonspecific_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_chest_pain_nonspecific_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_fever_infection_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_neurologic_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_gastrointestinal_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_genitourinary_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_trauma_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_musculoskeletal_or_pain_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_psychiatric_or_substance_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_skin_or_wound_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "chief_edema_or_swelling_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_last_temperature_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_last_heartrate_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_last_resprate_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_last_o2sat_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_last_sbp_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_last_dbp_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_last_pain_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    },
    "ed_last_rhythm_missing": {
      "ed_present_nonmissing_percent": 100.0,
      "ed_absent_nonmissing_percent": 100.0
    }
  },
  "only_age_and_sex_strict_count": 0,
  "definition": "All substantive non-missing values are age_at_index and gender; structural medication zeros count as observed."
}

## C. Sensitive-Complaint Flag
Exact existing rule terms: `pulmonary embol`, `embolism`, `deep vein thromb`, `dvt`, `venous throm`, `blood clot`, `pe`, `clot`. Matching uses normalized lowercase ASCII and whole-word/phrase matching. The rule includes PE/DVT terms, but not CT or D-dimer terms.
{
  "terms": [
    "pulmonary embol",
    "embolism",
    "deep vein thromb",
    "dvt",
    "venous throm",
    "blood clot",
    "pe",
    "clot"
  ],
  "counts_by_label": {
    "0": {
      "count": 18351,
      "sum": 46,
      "mean": 0.002506675385537573
    },
    "1": {
      "count": 1591,
      "sum": 49,
      "mean": 0.030798240100565682
    }
  },
  "includes_pe_dvt_cta_ddimer_terms": {
    "PE": true,
    "DVT": true,
    "CT": false,
    "D-dimer": false
  },
  "proposed_handling": "Drop chief_complaint_excluded_sensitive and treat excluded complaints as ordinary unknown: category indicators null/imputed under the same unknown policy, with no exclusion indicator."
}
Proposed handling: remove the exclusion indicator and make excluded complaints indistinguishable from ordinary unknown complaints; do not apply in this audit.

## D. EHR Enrichment Feasibility
[
  {
    "table": "labevents.csv.gz",
    "path": "F:\\CHTR\\CODE\\mimic-iv-3.1\\labevents.csv.gz",
    "available": false,
    "bytes": null
  },
  {
    "table": "d_labitems.csv.gz",
    "path": "F:\\CHTR\\CODE\\mimic-iv-3.1\\d_labitems.csv.gz",
    "available": false,
    "bytes": null
  },
  {
    "table": "diagnoses_icd.csv.gz",
    "path": "F:\\CHTR\\CODE\\mimic-iv-3.1\\diagnoses_icd.csv.gz",
    "available": false,
    "bytes": null
  },
  {
    "table": "d_icd_diagnoses.csv.gz",
    "path": "F:\\CHTR\\CODE\\mimic-iv-3.1\\d_icd_diagnoses.csv.gz",
    "available": false,
    "bytes": null
  },
  {
    "table": "admissions.csv.gz",
    "path": "F:\\CHTR\\CODE\\mimic-iv-3.1\\admissions.csv.gz",
    "available": false,
    "bytes": null
  },
  {
    "table": "procedures_icd.csv.gz",
    "path": "F:\\CHTR\\CODE\\mimic-iv-3.1\\procedures_icd.csv.gz",
    "available": false,
    "bytes": null
  }
]
BigQuery access could avoid full local downloads if it exposes the required MIMIC-IV tables and timestamp fields under the approved data-use environment. Proposed timing: labs require storetime < index_time within a predeclared lookback; diagnoses only from prior admissions with dischtime < index_time; never current-admission or ED-discharge diagnoses.
Candidate features: D-dimer, troponin, NT-proBNP, lactate, creatinine, WBC, hemoglobin, platelets, blood gases, prior VTE, cancer, heart failure, COPD/asthma, CKD, prior CTPA count, and recent surgery. Verify itemids in d_labitems. Current-admission labs, ED-workup labs, CTPA procedure/order codes, discharge diagnoses, and post-index treatment can leak and require exclusion or strict historical restriction.

## E. Evaluation Plan
{
  "fold_file": "F:\\CHTR\\CODE\\cohort\\readiness_audit\\v3\\cxr_5x_repeated_grouped_folds.csv",
  "fold_counts": [
    {
      "repeat": 1,
      "fold": 1,
      "size": 647,
      "sum": 68
    },
    {
      "repeat": 1,
      "fold": 2,
      "size": 660,
      "sum": 60
    },
    {
      "repeat": 1,
      "fold": 3,
      "size": 661,
      "sum": 60
    },
    {
      "repeat": 1,
      "fold": 4,
      "size": 659,
      "sum": 59
    },
    {
      "repeat": 1,
      "fold": 5,
      "size": 658,
      "sum": 52
    },
    {
      "repeat": 2,
      "fold": 1,
      "size": 660,
      "sum": 61
    },
    {
      "repeat": 2,
      "fold": 2,
      "size": 663,
      "sum": 52
    },
    {
      "repeat": 2,
      "fold": 3,
      "size": 649,
      "sum": 57
    },
    {
      "repeat": 2,
      "fold": 4,
      "size": 656,
      "sum": 58
    },
    {
      "repeat": 2,
      "fold": 5,
      "size": 657,
      "sum": 71
    },
    {
      "repeat": 3,
      "fold": 1,
      "size": 642,
      "sum": 55
    },
    {
      "repeat": 3,
      "fold": 2,
      "size": 659,
      "sum": 63
    },
    {
      "repeat": 3,
      "fold": 3,
      "size": 664,
      "sum": 58
    },
    {
      "repeat": 3,
      "fold": 4,
      "size": 662,
      "sum": 60
    },
    {
      "repeat": 3,
      "fold": 5,
      "size": 658,
      "sum": 63
    },
    {
      "repeat": 4,
      "fold": 1,
      "size": 647,
      "sum": 75
    },
    {
      "repeat": 4,
      "fold": 2,
      "size": 667,
      "sum": 74
    },
    {
      "repeat": 4,
      "fold": 3,
      "size": 668,
      "sum": 50
    },
    {
      "repeat": 4,
      "fold": 4,
      "size": 662,
      "sum": 51
    },
    {
      "repeat": 4,
      "fold": 5,
      "size": 641,
      "sum": 49
    },
    {
      "repeat": 5,
      "fold": 1,
      "size": 661,
      "sum": 63
    },
    {
      "repeat": 5,
      "fold": 2,
      "size": 665,
      "sum": 66
    },
    {
      "repeat": 5,
      "fold": 3,
      "size": 657,
      "sum": 66
    },
    {
      "repeat": 5,
      "fold": 4,
      "size": 639,
      "sum": 55
    },
    {
      "repeat": 5,
      "fold": 5,
      "size": 663,
      "sum": 49
    }
  ],
  "bootstrap_dummy_predictor": {
    "test": {
      "n": 506,
      "positives": 46,
      "dummy_auroc_half_width_95": 0.0894811023801379,
      "dummy_auprc_half_width_95": 0.04135113602591258
    },
    "validate": {
      "n": 485,
      "positives": 46,
      "dummy_auroc_half_width_95": 0.07784706572433123,
      "dummy_auprc_half_width_95": 0.0493364291121597
    }
  }
}
Fold assignments are saved in `cxr_5x_repeated_grouped_folds.csv`; each fold is subject-grouped and stratified.

## F. Diagnostic Floor Baselines
{
  "age_sex": {
    "validate_n": 485,
    "validate_positives": 46,
    "auroc": 0.5273100921065663,
    "auprc": 0.0969720235091437,
    "auroc_ci_half_width": 0.08070798494004602,
    "auprc_ci_half_width": 0.032757073955769
  },
  "view_portable": {
    "validate_n": 485,
    "validate_positives": 46,
    "auroc": 0.5170595226304844,
    "auprc": 0.09611703692290452,
    "auroc_ci_half_width": 0.0796912123947747,
    "auprc_ci_half_width": 0.03106669609927503
  }
}
These are diagnostic floors on the frozen train/validate split, not production benchmarks.

## G. CPU Feasibility
{
  "device": "cpu",
  "images": 50,
  "model": "DenseNet121 weights=None, eval mode",
  "timings": {
    "224": {
      "seconds_for_50": 3.3536275000078604,
      "seconds_per_image": 0.0670725500001572,
      "extrapolated_hours_for_3285": 0.06120370187514346
    },
    "320": {
      "seconds_for_50": 7.501581900054589,
      "seconds_per_image": 0.1500316380010918,
      "extrapolated_hours_for_3285": 0.13690386967599624
    }
  },
  "proposal": "Decode JPEG, convert to RGB 3-channel, resize with aspect-ratio preservation and pad to a fixed square canvas; use training-only normalization and no validation/test augmentation. Benchmark batch size separately on CPU."
}

## Conclusion
This audit reports alignment, coverage, feasibility, evaluation uncertainty, diagnostic floors, and CPU timing. It intentionally makes no GO/NO-GO decision.
