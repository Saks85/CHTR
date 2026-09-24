# CXR preprocessing decisions

This document records the intended image preprocessing for the eventual CXR model. It does not alter the downloaded source JPEGs.

- Preserve the selected image identity and event-level linkage in the cohort tables; do not replace an image based on its appearance.
- Decode JPEGs with Pillow and convert to a single-channel grayscale tensor because the source radiographs are grayscale. Retain the original pixel intensities until the model pipeline applies normalization.
- Resize with aspect ratio preserved so the full radiograph remains visible. Pad to the model input canvas rather than center-cropping anatomy. The initial model configuration will use a fixed 512 x 512 canvas, with zero or dataset-training-set background padding documented in the training configuration.
- Estimate normalization parameters from the training split only. Do not compute them using validation/test images or images selected after the CTPA index time.
- Apply no random augmentation during validation or test. Any training augmentation must be deterministic under a recorded seed and must not change the event split.
- Keep the original JPEG and image dimensions available for audit; the contact sheet is for manual inspection only and is not a model input artifact.
