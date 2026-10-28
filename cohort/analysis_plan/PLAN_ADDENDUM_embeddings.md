# Pre-Registration Analysis Plan Addendum: CXR Visual Embeddings

**Date:** `2026-10-27T12:46:42.168358+00:00`  
**Referenced Plan Document:** `cohort/analysis_plan/ANALYSIS_PLAN_v1.md`  
**Plan Hash:** `8431ad95ea53eaf886f26810bd226a1ca7f7a9f8f8c60c6665de4d066944c1ab`  

In accordance with Step 7 and Step 8 of `AGENT_MANUAL_CHTR_PREPROCESSING_v1.md`, this addendum records the formal SHA256 hashes of the frozen DenseNet121 ImageNet chest radiograph visual representations prior to pipeline smoke testing (Step 9) and fusion modeling.

## Frozen CXR Embeddings Artifacts
| Artifact Description | Relative File Path | SHA256 Digest |
|---|---|---|
| Primary Embeddings (E0, 224px letterboxed) | `cohort/cxr_embeddings_v1/cxr_emb_E0_224.parquet` | `b1b3f76ce7db8d41edada5bab2bdb75f97dc3f48e2ce911a46860afde49eb598` |
| Sensitivity Embeddings (E1, 7% border mask) | `cohort/cxr_embeddings_v1/cxr_emb_E1_224.parquet` | `3cfbf03126507d4c2982d6c5d48427b5d4ad50243bea9b93fd2d6df6cf3fef6c` |
| Preprocessing Configuration (E0) | `cohort/cxr_embeddings_v1/preprocessing_config_E0.json` | `235a1dca8cacfaa796db2f1d7470ed89bb2fafa87fc9e34cbb9c01d130f877dc` |
| Preprocessing Configuration (E1) | `cohort/cxr_embeddings_v1/preprocessing_config_E1.json` | `0273dccedaa29e0a16283c9037b5c1bc6c75ac37e5309cd927a0bc8a793a2fe7` |
| Model Provenance & Weights Hash | `cohort/cxr_embeddings_v1/model_provenance.json` | `8e7aa27caec54593ef650a30d5a851ef5dc0942fce5b1bde83437ee5bc0b78c9` |

All visual representations are locked and immutable. No training has occurred.

