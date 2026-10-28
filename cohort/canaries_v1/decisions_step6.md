# Decisions Log: Step 6

| ID | Evidence (printed value) | Rule applied | Outcome |
|---|---|---|---|
| D6.1 | Mean shuffled-label AUROC over 5 permutations: 0.5000 (target 0.47 to 0.53). AUPRC: 0.0824. | Shuffled-label AUROC outside 0.47 to 0.53 indicates pipeline bug -> STOP S9. | PASS. Pipeline is uncorrupted and verified null-calibrated. |
| D6.2 | AUROC(3h) - AUROC(0h) = -0.0415 vs 95% bootstrap half-width 0.0155. | AUROC at offset 3h exceeds offset 0h by > 95% bootstrap half-width indicates leakage. | PASS. No feature improves with less data; leakage suspect cleared. |
| D6.3 | AUROC(0h) - AUROC(3h) = +0.0415 (threshold > 0.05). | If AUROC(0h) - AUROC(3h) > 0.05, mark responsible groups 'near-scan sensitive', keep primary 0h. | PASS. Buffer drop is documented; primary remains 0h, buffers kept as sensitivities. |
| D6.4 | Flagged analytes with [0,1)h positive rate > 2x other bins and non-overlapping CIs: []. | Mark as suspected post-decision signal; keep features and flag for Step 7 plan. | PASS. Step 7 pre-registration will include 1h and 3h variants as sensitivities. |
| D6.5 | Overall development EHR model AUROC: LR=0.6670, DT=0.5576. | Overall development AUROC ~0.55 to 0.65 -> Proceed. Weak EHR signal is a finding, not a blocker. | PASS. Proceed without adding features or dropping for weak signal. |
| D6.6 | Columns evaluated (hours_since_ed_arrival or race_group >= 0.60): None >= 0.60. | Log them. hours_since_ed_arrival stays. Race remains governed by D4.1. | PASS. Logged; policy unchanged. |
