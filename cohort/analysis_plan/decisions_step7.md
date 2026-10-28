# Decisions Log: Step 7

| ID | Question | Evidence (printed value) | Rule applied | Outcome | Reversible until Step 7? |
|---|---|---|---|---|---|
| D7.1 | Race in the primary model | Step 6 canaries confirmed race features have no leakage signal (univariate AUROCs ~0.508) and no clinical triage justification. D4.1 approved defaults. | Primary = without race (`v5_modeling_features_without_race.txt`), and `with_race` is retained as a labelled sensitivity. | PASS. Primary feature set set to without-race. | No (frozen in Step 7) |
| D7.2 | Sensitivity defaults feasibility (72h and 7d CXR windows) | CXR image folder contains targeted 24h/6h images (3,314 files). Full 72h/7d image files not downloaded locally. | If a default becomes impossible, record 'NOT RUN' with reason in the plan, not a silent change. | PASS. 72h and 7d CXR sensitivity analyses recorded as conditional; if image files absent at execution, marked NOT RUN. | No (frozen in Step 7) |
| D7.3 | Defaults conflicting with Step 6 results | Step 6 passed all canaries (D6.1 null AUROC 0.5000, D6.2 no leakage, D6.3 buffer drop 0.0415 <= 0.05, D6.4 post-decision lab rate clean). | Apply smallest change if conflict; else keep pre-registered defaults. | PASS. No conflicts exist; all pre-registered defaults confirmed and frozen. | No (frozen in Step 7) |

## Review Queue
| ID | Item | Owner Action |
|---|---|---|
| D4.1 / D7.1 | Primary feature set excludes race; with-race is a labelled sensitivity | Verified per ethics and clinical triage guidelines. |
| D5.2 | Role of frozen test split: reported as stratum and one-time final confirmation | Verified; primary inference uses outer 5x5 CV with nested tuning inside folds. |
| D7.2 | CXR 72h and 7d sensitivity analyses conditional on image download | Acceptable limitation; primary comparison is 24h window (16,458 events). |

