# Decisions Log: Step 8

| ID | Question | Evidence (printed value) | Rule applied | Outcome | Reversible until Step 7? |
|---|---|---|---|---|---|
| D8.1 | Burned-in text masking | E0 computed (sha256=b1b3f76c...), E1 computed (sha256=3cfbf031...). | E0 is primary and E1 is the sensitivity (both computed, about 4 min each). The choice never uses the label. | PASS. E0 and E1 frozen. | Frozen |
| D8.2 | Sensitivity windows 72 h and 7 d | 24 h images present on disk (3,284 unique JPEGs). Extra images needed for 72h/7d: 590 rows (584 unique dicoms). | Embed only images that exist. Write `cxr_extra_images_needed_72h_7d.csv` so owner can download manually. Log as non-blocking. | PASS. Extra manifest written; 72h/7d conditional per D7.2. | Frozen |
| D8.3 | Runtime on CPU | Ran 3,284 unique images across 17 chunks of 200 with checkpointing and resume. 8 CPU threads utilized. | Reduce nothing about the policy; run in chunks of 200 images with resume and progress log. | PASS. Checkpointed pipeline executed without error. | Frozen |

## Review Queue
| ID | Item | Owner Action |
|---|---|---|
| D8.2 | Extra CXR images for 72 h and 7 d sensitivity (590 rows) | Non-blocking review. If manual download from PhysioNet is not conducted, 72h and 7d analyses remain marked NOT RUN per D7.2. |

