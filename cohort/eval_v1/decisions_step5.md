# Decisions Log: Step 5

| ID | Question | Evidence (printed value) | Rule applied | Outcome | Reversible until Step 7? |
|---|---|---|---|---|---|
| D5.1 | Balance check outcome across repeats | All 5 repeats (r=0..4) passed balance checks on initial seed (k=0). Max event deviation: 1.97% (<=10%); max positive deviation: 12.95% (<=15%); min CXR-24h positives: 46 (>=40). No seed offsets needed. | If balance check fails, try seed offsets GLOBAL_SEED + r + 100*k. | PASS. k=0 succeeded for all repeats. | No |
| D5.2 | Role of the frozen test split in evaluation | Frozen test split preserved via is_frozen_test indicator (split == 'test'). Primary evaluation uses outer 5x5 CV with nested tuning inside folds; frozen test reported as a labelled stratum and final confirmation. | Log deviation note as per operating contract Appendix A / Section 5. | PASS. is_frozen_test preserved. | No |
