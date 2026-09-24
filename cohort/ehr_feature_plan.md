# EHR feature extraction plan

Status: approved and implemented on 2026-09-24.

## Index and linkage

`index_time` is the event-level CTPA `ctpa_time` from `pe_cohort.csv`. Its year is parsed with the validated v3 rule: raw `YY <= 09` maps to `2200 + YY`; raw `YY >= 10` maps to `2100 + YY`. No independent timestamp reconstruction is permitted.

Every timestamped feature must satisfy `feature_time <= index_time`. The CTPA event (`note_id`) remains the unit of analysis.

The non-predictor output metadata retains `yy09_ambiguous_timestamp` and `known_cxr_repeat_ctpa_within_72h`. The latter flags both events in each of the five documented CXR-subset repeat pairs for later robustness analyses.

ED linkage uses an exact `subject_id + hadm_id` match when `hadm_id` is non-null and requires `intime <= index_time <= outtime`. For null `hadm_id`, it uses a same-subject ED stay containing `index_time`. No unrelated ED stay is substituted.

## Age audit

The proposed age formula is:

`age_at_index = anchor_age + (index_time.year - anchor_year)`

Both years are in the same v3 de-identified year space. The current audit found 15 ages outside 18--120; 1 is `yy09_ambiguous_timestamp=1` and 14 are not. The 15 events will have null age plus an age-missing indicator until reviewed; they will not be clipped.

## Proposed feature groups

- Demographics: gender and `age_at_index`.
- ED context: race and arrival transport. ED disposition is excluded because zero linked stays have `outtime <= index_time`.
- Triage: temperature, heart rate, respiratory rate, oxygen saturation, systolic/diastolic blood pressure, pain, and acuity.
- Serial ED vitals: most recent pre-index temperature, heart rate, respiratory rate, oxygen saturation, systolic/diastolic blood pressure, pain, and rhythm from `vitalsign.charttime`.
- Medication reconciliation and ED-administered medication class indicators, using only the allowlist below.
- Chief-complaint category indicators, using only the non-PE-adjacent dictionary below; raw complaint text is never exported.
- Feature-level missingness indicators and an `ed_stay_present` indicator.

The local files do not provide inpatient labs, inpatient vitals, or trustworthy pre-index inpatient diagnosis timestamps. Those features remain excluded.

## Chief-complaint dictionary

Normalize only for matching: lowercase ASCII text, replace punctuation with spaces, collapse whitespace, and match whole words or exact phrases. Non-ASCII text is treated as unmatched. No fuzzy matching, embeddings, report text, PE label, or post-index data is used. A complaint may activate multiple categories. Matching uses this fixed priority only to resolve overlapping phrases; all resulting indicators are deterministic.

| Category                   | Exact phrases/tokens after normalization                                                |
| -------------------------- | --------------------------------------------------------------------------------------- |
| `respiratory_nonspecific`  | `cough`, `shortness of breath`, `difficulty breathing`, `trouble breathing`, `wheezing` |
| `chest_pain_nonspecific`   | `chest pain`, `chest pressure`, `chest tightness`                                       |
| `fever_infection`          | `fever`, `chills`, `infection`, `pneumonia`, `flu`, `covid`                             |
| `neurologic`               | `headache`, `weakness`, `dizziness`, `syncope`, `seizure`, `confusion`, `stroke`        |
| `gastrointestinal`         | `abdominal pain`, `nausea`, `vomiting`, `diarrhea`, `constipation`, `gi bleed`          |
| `genitourinary`            | `dysuria`, `hematuria`, `flank pain`, `urinary`, `pregnancy`, `vaginal bleeding`        |
| `trauma`                   | `fall`, `motor vehicle`, `mvc`, `assault`, `injury`, `laceration`, `fracture`           |
| `musculoskeletal_or_pain`  | `back pain`, `neck pain`, `joint pain`, `leg pain`, `arm pain`, `pain`                  |
| `psychiatric_or_substance` | `anxiety`, `depression`, `suicidal`, `overdose`, `intoxication`, `withdrawal`           |
| `skin_or_wound`            | `rash`, `cellulitis`, `wound`, `abscess`                                                |
| `edema_or_swelling`        | `swelling`                                                                              |

The following PE-adjacent terms are an exclusion rule, not a feature category: `pulmonary embol`, `embolism`, `deep vein thromb`, `dvt`, `venous throm`, `blood clot`, `pe`, and `clot`. If any exclusion term is present, all chief-complaint category indicators for that event are null and `chief_complaint_excluded_sensitive=1`; the raw text is not retained. Unmatched non-empty complaints receive `chief_complaint_other=1`. Empty complaints receive only missingness indicators.

The accepted symptom categories are expected to correlate with PE suspicion itself: clinicians may order CTPA because of symptoms such as shortness of breath, chest pain, or swelling. This is an intentional part of a pre-CTPA EHR baseline rather than a leakage defect, but strong performance from these features should not be interpreted as evidence of uniformly rich EHR data; it may partly reflect that the ED already suspected PE.

## Medication class dictionary

Medication classes are multi-hot indicators. The mapping is a versioned exact lookup table with columns `source_table`, `identifier_type`, `identifier`, and `class`. Matching precedence is exact 11-digit normalized NDC, then exact six-digit GSN, then exact normalized medication name. NDCs are zero-padded to 11 digits; GSNs are zero-padded to 6 digits. No substring, fuzzy, or post-index lookup is allowed. Unmapped products are ignored and counted in the audit.

The fixed class allowlist is:

- `cardiovascular_non_antithrombotic`
- `respiratory_inhaled_non_thrombotic`
- `diabetes_non_insulin`
- `analgesic_non_opioid`
- `analgesic_opioid`
- `psychotropic`
- `antibiotic_non_pe_specific`
- `gastrointestinal`
- `renal_electrolyte`
- `other_chronic_medication`

The following classes are deliberately excluded from features because they can be direct PE workup/treatment or imaging signals: anticoagulants, thrombolytics, antiplatelets, contrast agents, and explicit PE/DVT treatment products. Their rows may be counted in the audit but cannot activate a model feature. The generated mapping table is stored as `ehr_medication_mapping.csv` alongside the extraction outputs.

Medication timestamps are `medrecon.charttime` and `pyxis.charttime`; each mapped row must satisfy `charttime <= index_time` and belong to the linked ED stay.

## Coverage and missingness

The current ED linkage audit found 8,149 / 19,942 events with an associated ED stay (40.86%) and 11,793 / 19,942 without one (59.14%). Events without an ED stay retain demographics, while ED context, triage, serial vitals, medications, and chief-complaint features are null with explicit missingness indicators. This is a partial-ED feature set, not a uniformly observed full EHR feature set; ED-stay presence is non-random and may itself be informative.
