# STEP 8 COMPLETE

**Accepted run_id:** `20261027_181642`  
**Timestamp:** `2026-10-27T12:46:42.168358+00:00`  
**Verdict:** `STEP 8: PASS`  

## Summary of Frozen CXR Visual Embeddings

- **Model Architecture:** torchvision `densenet121` with `DenseNet121_Weights.IMAGENET1K_V1` (ImageNet only; strictly zero MIMIC-CXR pretraining).
- **Model Weights Digest:** `a639ec97d7c33b07ae66f0b5fb7d0192f95a3b11b7576c66c0126c2a727c4395` (32,342,954 bytes).
- **Embedding Dimension:** 1,024 features per event (ReLU then adaptive global average pooling).
- **Event Coverage:** Exactly 3,285 rows matching `pe_cxr_final_selection.csv` across 3,284 unique image files on disk.
- **Preprocessing E0 (Primary):** Convert grayscale to 3 channels (RGB); resize longer side to 224 keeping aspect ratio; pad to 224×224 with black (letterboxing); ImageNet mean/std normalization.
- **Preprocessing E1 (Sensitivity):** E0 after zeroing the outer 7% border on all sides before resizing (suppresses burned-in text and markers).
- **Determinism:** Verified across independent passes and batch sizes (max absolute difference < 1e-4).
- **Shared Image Consistency:** Identical embeddings verified for duplicate DICOM events (`12409604-RR-23` and `12409604-RR-24`, max abs diff = 0.0).
- **Operational Mandate:** **NO IMAGE LEAVES THE MACHINE (Principle 7). NO MODELS TRAINED IN THIS STEP.**

### Key Check Results
```
CHECK 8.1 | condition: row_count_3285_and_note_ids_match_manifest | measured: rows_e0=3285, rows_e1=3285, note_ids_match=True | status: PASS
CHECK 8.2 | condition: all_values_finite_no_zero_rows | measured: e0_finite=True, e1_finite=True, e0_zero_rows=0, e1_zero_rows=0 | status: PASS
CHECK 8.3 | condition: shared_jpeg_events_have_identical_embeddings | measured: events=['12409604-RR-23', '12409604-RR-24'], e0_max_diff=0.00e+00, e1_max_diff=0.00e+00 | status: PASS
CHECK 8.4 | condition: determinism_second_pass_diff_lt_1e-4 | measured: sample_size=50, batch_size_comp=(32_vs_10), max_abs_diff=0.00e+00 | status: PASS
CHECK 8.5 | condition: image_file_manifest_verified_sizes_modes_printed | measured: total_unique_images=3284, modes={'L': 3284}, top_dimension=(2544, 3056) | status: PASS
CHECK 8.6 | condition: label_free_shortcut_summary_printed | measured: n=3285, portable_share=38.1%, ap_share=49.3% | status: PASS
CHECK 8.7 | condition: decisions_d8_1_to_d8_3_evaluated | measured: outcomes=D8.1_PASS, D8.2_PASS, D8.3_PASS | status: PASS
```

### Decisions Summary
- **D8.1:** PASS. E0 primary and E1 border-masked sensitivity both computed (3285 rows each) and frozen.
- **D8.2:** PASS. 24 h images embedded; extra 590 events for 72 h/7 d logged to `cxr_extra_images_needed_72h_7d.csv`.
- **D8.3:** PASS. Checkpointed CPU execution across 17 chunks of 200 images with 8 threads; completed cleanly.

## Frozen Step 8 Artifacts
| Relative Path | SHA256 Hash |
|---|---|
| `scripts/s08_cxr_embeddings.py` | `a9511e3835992698b6bf6ae685848a2c5145b7564105ddd3ae5b4f29229d35bf` |
| `cohort/cxr_embeddings_v1/cxr_emb_E0_224.parquet` | `b1b3f76ce7db8d41edada5bab2bdb75f97dc3f48e2ce911a46860afde49eb598` |
| `cohort/cxr_embeddings_v1/cxr_emb_E1_224.parquet` | `3cfbf03126507d4c2982d6c5d48427b5d4ad50243bea9b93fd2d6df6cf3fef6c` |
| `cohort/cxr_embeddings_v1/preprocessing_config_E0.json` | `235a1dca8cacfaa796db2f1d7470ed89bb2fafa87fc9e34cbb9c01d130f877dc` |
| `cohort/cxr_embeddings_v1/preprocessing_config_E1.json` | `0273dccedaa29e0a16283c9037b5c1bc6c75ac37e5309cd927a0bc8a793a2fe7` |
| `cohort/cxr_embeddings_v1/model_provenance.json` | `8e7aa27caec54593ef650a30d5a851ef5dc0942fce5b1bde83437ee5bc0b78c9` |
| `cohort/cxr_embeddings_v1/cxr_extra_images_needed_72h_7d.csv` | `28faf9df9f71276d754671ab4ab4738d5695263928fc0584b38389ca94c91599` |
| `cohort/cxr_embeddings_v1/decisions_step8.md` | `439f946b9574f089fff247a7814425f22ae1343c3dd2e383427f09013220134b` |
| `cohort/cxr_embeddings_v1/master_report_v8.txt` | `d1acde392bcdd97dc133a145f1ac50251c47551942f33048e9b27164a43b3bda` |
| `cohort/analysis_plan/PLAN_ADDENDUM_embeddings.md` | `0e039b9523d9215867b8d67d5d58dd04282bed7f147391e444b2c18f8f390562` |
