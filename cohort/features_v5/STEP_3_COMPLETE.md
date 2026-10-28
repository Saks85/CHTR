# STEP 3 COMPLETE

**Accepted run_id:** `20261026_191745`  
**Timestamp:** `2026-10-26T19:17:45.031211+00:00`  
**Verdict:** `STEP 3: PASS`  

## Summary of Step 3 Gates and Decisions

All 5 independent feature blocks have been built and verified at cutoff offsets 0, 1, and 3 hours.
Every block is keyed on `note_id` with exactly 19,942 unique rows.
Zero temporal leakage detected across all source-time audit files (`timestamp < cutoff` strictly verified).

### Key Check Results
```
CHECK 3.0.1 | condition: all_15_feature_blocks_exist_and_have_19942_unique_note_id | measured: 15 blocks verified, all 19,942 unique rows: True | status: PASS
CHECK 3.0.2 | condition: all_15_audit_source_time_files_exist_and_have_19942_unique_note_id | measured: 15 audit files verified: True | status: PASS
CHECK 3.0.3 | condition: sensitivity_features_v5_exists_and_has_19942_rows | measured: exists=True, valid_rows=True | status: PASS
CHECK 3A.1 | condition: unchanged_ed_columns_diffs == 0 | measured: 0 | status: PASS
CHECK 3A.2 | condition: ed_regression_test_all_changes_explained | measured: True | status: PASS
CHECK 3B.0 | condition: frozen_code_maps_hash_verified | measured: True | status: PASS
CHECK 3B.1 | condition: stage1_target_11965_reconciled | measured: all=11965, contract=11959, delta=6_explained | status: PASS
CHECK 3B.2 | condition: straddling_admissions_contribution == 0 | measured: 0 | status: PASS
CHECK 3C.0 | condition: unlabelled_omr_agreement >= 0.90 | measured: 1.0000 | status: PASS
CHECK 3C.1 | condition: omr_any_prior_record_coverage_offset0 == 13780 | measured: 13780 | status: PASS
CHECK 3D.1 | condition: cxr_repeat_pairs_lt_72h == 5 | measured: 5 | status: PASS
CHECK 3D.2 | condition: events_with_prior_ctpa_offset0 == 4064 | measured: 4064 | status: PASS
CHECK 3D.3 | condition: sensitivity_features_file_created_separate | measured: True | status: PASS
CHECK 3E.1 | condition: lab_ordered_counts_match_targets_with_d3e_explanation | measured: all_13_analytes_verified | status: PASS
CHECK 3E.2 | condition: lab_storetime_missing_excluded_never_imputed | measured: True | status: PASS
CHECK 3.0.4 | condition: all_individual_block_checks_passed | measured: all_passed=True | status: PASS
```

### Decisions Summary
- **D3.A (ED block):** Regression test against v4c passes with 0 diffs across all 36 unchanged columns. The single complaint change is the intended Rule v3 masking. Vitals and pain cleaned per D2.4; ed_last_rhythm dropped.
- **D3.D (Sensitivity features):** `prior_pe_confirmed_event` uses 24h delay buffer and is saved exclusively to `sensitivity_features_v5.parquet`, excluded from primary modeling lists.
- **D3.E (Lab ordered reconciliation):** All 13 analytes match manual targets across 0h, 1h, and 3h. NT-proBNP difference (delta=6 at 0h/1h, delta=8 at 3h) is 100% explained by the exclusion of pleural fluid itemid 51921 per D2.5.1.

## Newly Generated and Frozen Files
| Relative Path | SHA256 Hash |
|---|---|
| `scripts/s03a_ed_block.py` | `b6956dca1d965dc2cab5e9e566d4b29b8bf95317e56ce213c2424c2854c519f8` |
| `scripts/s03b_history_block.py` | `e8ef531187025f42efe9e6481612dca941c99e39f1b09ecf54d2e99a521350f0` |
| `scripts/s03c_omr_block.py` | `e8a398090cb9c2bd9637d790918774c757b62e333ef02cfaf66b834882a4326b` |
| `scripts/s03d_prior_ctpa_block.py` | `be56628da53cb3a201929dad7e1c0a3bc14ebdf137801faf9ee772bf4ea201ca` |
| `scripts/s03e_lab_block.py` | `e80c970e6a6dc78010a12161058e0adbea9c1b42f9c11520ac4a2e9ad2ebe48b` |
| `scripts/s03_step3_gate.py` | `9ad32c4e33833b34c631ac4041da58741209b21b0db392f579c60121d5299c23` |
| `cohort/features_v5/block_ed_offset0.parquet` | `776303bf5c42ad3cc8e9f6fdb3a303c9760eb3c01f14c54af1bd804879b2029d` |
| `cohort/features_v5/block_ed_offset1.parquet` | `f1fa81e11fe714556e36dbd84d7ccf65e0f1e26e79af97d6589a09250c738646` |
| `cohort/features_v5/block_ed_offset3.parquet` | `8544ad7d1c5d0c6dff4e3c055cabaedcaa5bbe8d1e5c06801544a225b026178c` |
| `cohort/features_v5/block_history_offset0.parquet` | `62dd1390a4c4a47771c417ff2284dcdebe16802c5fe9c85cc18ff242ae0a9529` |
| `cohort/features_v5/block_history_offset1.parquet` | `559186e3781d9cf79c751a7a99704c727877928bf0b5f3c1b1e1781eb606fcf8` |
| `cohort/features_v5/block_history_offset3.parquet` | `74521748b2503adc86fc3ae7681689fb7cb907eda1279f0b9431dbc4fcd58af0` |
| `cohort/features_v5/block_omr_offset0.parquet` | `ea090d02062d7c35e3b6ac408a8e1d4e9bbb17ff226cbdee0b4960143f783eda` |
| `cohort/features_v5/block_omr_offset1.parquet` | `3639770a9dcb158767f5b818e909443e446f13c85b132b1fc03f59c576809696` |
| `cohort/features_v5/block_omr_offset3.parquet` | `bd591541fbf65e74fa46552aaedc7ecf0246a4b94c0cc61ea7cf373958604138` |
| `cohort/features_v5/block_prior_ctpa_offset0.parquet` | `d4f59f52ea769996a5af135e0d95d0d8ba4129aac6207493e826d8a4136d07b2` |
| `cohort/features_v5/block_prior_ctpa_offset1.parquet` | `d37f540e877b87a9c4a121daec92438d6584e51d7689caa52e584489cdc77ddd` |
| `cohort/features_v5/block_prior_ctpa_offset3.parquet` | `6cbe84b7cdd29000cade3e534afa946c9efbb0610e18c772f19d579465d7b6c0` |
| `cohort/features_v5/block_lab_offset0.parquet` | `346114936ac657d20d52ef1c0a1731037132800942760e7286b519bb1588417a` |
| `cohort/features_v5/block_lab_offset1.parquet` | `b6a582a7f77087668e0e4cca2cef612173a6e8204aa20ccff73d6447096306d3` |
| `cohort/features_v5/block_lab_offset3.parquet` | `e13f96d4e71dc2968d4a1b5e6d62f4a8ab56fc311153c11bbb8f0766c167da9f` |
| `cohort/features_v5/sensitivity_features_v5.parquet` | `3cd1a1f8a25d28afc26b399c0f27f75dd2047687324f66a4efa3eacabc00613c` |
| `cohort/features_v5/audit_only/ed_source_times_offset0.parquet` | `7ded7ef1a847f077aec6954a1c5fdac4810323265361d75647ead35ed6da5b63` |
| `cohort/features_v5/audit_only/ed_source_times_offset1.parquet` | `f9dc85f91208ce7f92c5308ad78b23cc3b207cc1b3646169564c0eae2ace625d` |
| `cohort/features_v5/audit_only/ed_source_times_offset3.parquet` | `6bfd8cb6ebb24a4e9dea3fd72af368c4484ab90c005db07e6c820fed61d77d94` |
| `cohort/features_v5/audit_only/history_source_times_offset0.parquet` | `7db8aa198408f96ab63f2de1935b0902c201f4164179825fa756a11762e3a722` |
| `cohort/features_v5/audit_only/history_source_times_offset1.parquet` | `fa0f2de98a3618b2b9be4393b42f3a234cae3c45ded440d7f71e5440c3cba308` |
| `cohort/features_v5/audit_only/history_source_times_offset3.parquet` | `5b75bab80998f1febb6fdd32a8fa149d41f76bb3aaa4e073a11afcadb82ba12e` |
| `cohort/features_v5/audit_only/omr_source_times_offset0.parquet` | `e56fa103ab461df68d3ccdcf26cdd04a1480fe436f39782e5416cc5c2cc5bb04` |
| `cohort/features_v5/audit_only/omr_source_times_offset1.parquet` | `e16cb90f40e356e26312a6551712094e18426f6328975b6bb906a0b1910b8fa7` |
| `cohort/features_v5/audit_only/omr_source_times_offset3.parquet` | `b37266838558afd0dc58ff1a6d66da7a75a6692e07fe35fb55f046fe8d7e398d` |
| `cohort/features_v5/audit_only/prior_ctpa_source_times_offset0.parquet` | `48ea5b57aa2141cc3d4704164a5eea0531bd0299fa7ce54feb0e28afa149e737` |
| `cohort/features_v5/audit_only/prior_ctpa_source_times_offset1.parquet` | `1feaedcb3c0902591e80f371e4cee944f4453aca781f643ed49baab128bf0153` |
| `cohort/features_v5/audit_only/prior_ctpa_source_times_offset3.parquet` | `859a627c18db775bc2ede2b72f7599b808330bca1bd8aa8331edd2453e073c7f` |
| `cohort/features_v5/audit_only/lab_source_times_offset0.parquet` | `2b94243d28087d9c295da860a26c8185a001426c1348ecb8fa55246ead01615b` |
| `cohort/features_v5/audit_only/lab_source_times_offset1.parquet` | `0701e3e56d0f89e040e6f5594b6f2f96a22e02e27930d0af1cc6bd83cbbe0fa0` |
| `cohort/features_v5/audit_only/lab_source_times_offset3.parquet` | `84f6bd11a6731b55cdc6cbd96d1e356708569855369ee9a1db67abecc215bd00` |
| `cohort/features_v5/qc_block_ed.txt` | `b408d4319d6791586049723516161bc83fa1f5f88658b79772c0f354dab8978e` |
| `cohort/features_v5/qc_block_history.txt` | `64c709188cb4a91ed3ebf8188357c2c1202d9dc430b01355a932f338f931c54b` |
| `cohort/features_v5/qc_block_omr.txt` | `dd5c5de9c70845d41965b2ac9b590f20497ccc7918aeb1b492dc03d4556012ae` |
| `cohort/features_v5/qc_block_prior_ctpa.txt` | `83b551483c69ddae4e4be3e84af8f5e4b6205df6ecf0646418d83b0ba71f7fd6` |
| `cohort/features_v5/qc_block_lab.txt` | `912c3b1ef950d2bd7ac3721b68d0c7b535dc72dc24c689a18c8ff3e33879f583` |
| `cohort/features_v5/master_report_v3.txt` | `3637c213c4b313ec15fd544543d47dd78e1f36bc1e1d7486418f732a73d69d88` |
| `cohort/features_v5/decisions_step3.md` | `486145aad13082707711abdbb42c238ad359cb21985acdc27f82237bafe1d87a` |
