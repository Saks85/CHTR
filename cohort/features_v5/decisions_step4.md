# Decisions Log: Step 4

| ID | Question | Evidence (printed value) | Rule applied | Outcome | Reversible until Step 7? |
|---|---|---|---|---|---|
| D4.1 | Race in primary model feature list | Both modeling lists generated: v5_modeling_features_with_race.txt (118 features) and v5_modeling_features_without_race.txt (113 features). | Default per manual: primary = without race; race is a labelled sensitivity. Final choice confirmed in Step 7. | PASS. Both lists written and frozen. | Yes (until Step 7) |
| D4.2 | Feature drop rules application | 3 columns dropped label-free: lab_base_excess_ordered and lab_base_excess_hours_since (rule b: exact duplicates of pCO2), arrival_transport_OTHER (rule c: indicator with 21 ones < 30). | Apply rules (a-d), log, and list in review queue. | PASS. 3 features dropped. | No |
| D4.3 | Object / categorical dtype conversion | All modeling columns in encoded matrices are strictly numeric (float64 or int8). Gender binary-encoded as gender_male. Race and arrival_transport one-hot encoded. | Never leave an object column in a modeling list. | PASS. All modeling features are numeric. | No |
