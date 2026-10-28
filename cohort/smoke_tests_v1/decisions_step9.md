# Decisions Log: Step 9

| ID | Question | Evidence (printed value) | Rule applied | Outcome | Reversible until Step 7? |
|---|---|---|---|---|---|
| D9.1 | Test execution & failures | One root-cause trace: T9 test logic originally tampered with row 0 (base cohort) rather than critical modeling tables; updated target to ehr_features_v5_encoded_0h.parquet. On rerun, all 10 tests passed cleanly. | One root-cause trace in new module if failed; fix; rerun. Second failure -> STOP S9. | PASS. All 10 tests passed. | No |
| D9.2 | Bootstrap coverage T8 | T8 coverage = 95.0% (in range 90-98%). | If T8 fails but T1-T7 pass, increase B to 5,000 once. | PASS. Coverage satisfied with standard B. | No |

## Review Queue
| ID | Item | Owner Action |
|---|---|---|
| None | Zero review queue items carried forward. All pipeline verification complete. | Proceed to model training upon human confirmation. |

