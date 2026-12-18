"""Extract frozen RAD-DINO CLS embeddings for the existing CXR selection.

The cohort/image linkage is intentionally the same as Step 8 DenseNet extraction.
RAD-DINO's model-native processor is used because its resize/crop and normalization
were learned for chest radiographs.
"""

import csv
import datetime
import hashlib
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
import torch
from transformers import AutoImageProcessor, AutoModel


BASE_DIR = Path("F:/CHTR/CODE")
COHORT_DIR = BASE_DIR / "cohort"
EMB_DIR = COHORT_DIR / "cxr_embeddings_v1"
CKPT_DIR = EMB_DIR / "rad_dino_checkpoints"
CXR_IMAGES_DIR = BASE_DIR / "cxr_images"
FINAL_SEL_PATH = COHORT_DIR / "pe_cxr_final_selection.csv"
MANIFEST_PATH = COHORT_DIR / "cxr_download_manifest.csv"
REGISTRY_PATH = COHORT_DIR / "FROZEN_REGISTRY.csv"

MODEL_ID = "microsoft/rad-dino"
GLOBAL_SEED = 20260924
NUM_THREADS = 8
CHUNK_SIZE = 100
BATCH_SIZE = 8


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def verify_frozen_registry() -> None:
    mismatches = []
    with REGISTRY_PATH.open("r", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            path = BASE_DIR / row["path"]
            if not path.exists():
                mismatches.append(f"MISSING: {row['path']}")
            elif sha256_file(path) != row["sha256"]:
                mismatches.append(f"MISMATCH: {row['path']}")
    if mismatches:
        raise RuntimeError("Frozen registry verification failed: " + "; ".join(mismatches))


def load_unique_items() -> tuple[pd.DataFrame, list[dict]]:
    selection = pd.read_csv(FINAL_SEL_PATH)
    manifest = pd.read_csv(MANIFEST_PATH).drop_duplicates(subset=["dicom_id"])
    merged = selection.merge(
        manifest[["dicom_id", "jpeg_relative_path"]],
        left_on="selected_dicom_id",
        right_on="dicom_id",
        how="left",
    )
    if merged["jpeg_relative_path"].isna().any():
        raise ValueError("Some selected CXRs are missing a JPEG path in the manifest.")

    unique_items = []
    seen_dicoms = set()
    for _, row in merged.iterrows():
        dicom_id = row["selected_dicom_id"]
        if dicom_id in seen_dicoms:
            continue
        seen_dicoms.add(dicom_id)
        full_path = CXR_IMAGES_DIR / row["jpeg_relative_path"]
        if not full_path.exists():
            raise FileNotFoundError(f"Missing selected CXR image: {full_path}")
        unique_items.append(
            {"dicom_id": dicom_id, "rel_path": row["jpeg_relative_path"], "full_path": full_path}
        )
    return selection, unique_items


def encode_batch(model, processor, items: list[dict]) -> torch.Tensor:
    images = []
    try:
        for item in items:
            with Image.open(item["full_path"]) as image:
                images.append(image.convert("RGB"))
        inputs = processor(images=images, return_tensors="pt")
    finally:
        for image in images:
            image.close()

    with torch.inference_mode():
        outputs = model(**inputs)
    return outputs.last_hidden_state[:, 0].cpu()


def extract_embeddings(model, processor, unique_items: list[dict]) -> dict[str, np.ndarray]:
    CKPT_DIR.mkdir(parents=True, exist_ok=True)
    n_chunks = (len(unique_items) + CHUNK_SIZE - 1) // CHUNK_SIZE
    embeddings = []
    started = time.time()
    for chunk_index in range(n_chunks):
        start = chunk_index * CHUNK_SIZE
        end = min(start + CHUNK_SIZE, len(unique_items))
        checkpoint = CKPT_DIR / f"chunk_{chunk_index:03d}.pt"
        if checkpoint.exists():
            chunk = torch.load(checkpoint, map_location="cpu", weights_only=True)
            print(f"Chunk {chunk_index + 1}/{n_chunks}: loaded checkpoint", flush=True)
        else:
            batches = []
            chunk_started = time.time()
            for batch_start in range(start, end, BATCH_SIZE):
                batch_end = min(batch_start + BATCH_SIZE, end)
                batches.append(encode_batch(model, processor, unique_items[batch_start:batch_end]))
            chunk = torch.cat(batches, dim=0)
            torch.save(chunk, checkpoint)
            elapsed = time.time() - chunk_started
            print(
                f"Chunk {chunk_index + 1}/{n_chunks}: {end - start} images "
                f"in {elapsed:.1f}s ({(end - start) / elapsed:.2f} img/s)",
                flush=True,
            )
        embeddings.append(chunk.numpy())

    matrix = np.concatenate(embeddings, axis=0)
    print(f"Embedding extraction completed in {time.time() - started:.1f}s", flush=True)
    return {unique_items[index]["dicom_id"]: matrix[index] for index in range(len(unique_items))}


def main() -> None:
    run_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    EMB_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Starting RAD-DINO extraction, run_id={run_id}", flush=True)

    verify_frozen_registry()
    torch.set_num_threads(NUM_THREADS)
    torch.manual_seed(GLOBAL_SEED)
    np.random.seed(GLOBAL_SEED)

    print(f"Loading {MODEL_ID}...", flush=True)
    processor = AutoImageProcessor.from_pretrained(MODEL_ID, use_fast=False)
    model = AutoModel.from_pretrained(MODEL_ID)
    model.eval()

    selection, unique_items = load_unique_items()
    print(
        f"Verified {len(unique_items)} unique images for {len(selection)} selected events.",
        flush=True,
    )
    dicom_embeddings = extract_embeddings(model, processor, unique_items)

    matrix = np.asarray(
        [dicom_embeddings[dicom_id] for dicom_id in selection["selected_dicom_id"]],
        dtype=np.float32,
    )
    columns = [f"emb_{index}" for index in range(matrix.shape[1])]
    output = pd.DataFrame(matrix, columns=columns)
    output.insert(0, "note_id", selection["note_id"].values)
    output_path = EMB_DIR / "cxr_emb_RAD_DINO_cls_518.parquet"
    output.to_parquet(output_path, index=False)

    finite = bool(np.isfinite(matrix).all())
    zero_rows = int((np.abs(matrix).sum(axis=1) == 0).sum())
    duplicate_rows = selection.duplicated(subset=["selected_dicom_id"], keep=False)
    duplicate_indices = np.flatnonzero(duplicate_rows.to_numpy())
    duplicate_max_diff = 0.0
    if len(duplicate_indices) >= 2:
        duplicate_max_diff = float(
            np.max(np.abs(matrix[duplicate_indices[0]] - matrix[duplicate_indices[1]]))
        )
    checks = {
        "row_count": len(output),
        "unique_note_ids_match_selection": set(output["note_id"]) == set(selection["note_id"]),
        "embedding_dimension": int(matrix.shape[1]),
        "all_values_finite": finite,
        "zero_rows": zero_rows,
        "shared_image_max_abs_diff": duplicate_max_diff,
    }
    if (
        len(output) != len(selection)
        or not checks["unique_note_ids_match_selection"]
        or not finite
        or zero_rows != 0
        or duplicate_max_diff != 0.0
    ):
        raise RuntimeError(f"RAD-DINO output checks failed: {checks}")

    config = {
        "model": MODEL_ID,
        "processor": "AutoImageProcessor.from_pretrained(microsoft/rad-dino)",
        "processor_config": processor.to_dict(),
        "input_selection": "cohort/pe_cxr_final_selection.csv",
        "image_linkage": "cohort/cxr_download_manifest.csv via selected_dicom_id",
        "augmentation": "None",
        "output": "CLS token from outputs.last_hidden_state[:, 0]",
        "output_dimension": int(matrix.shape[1]),
        "dtype": "float32",
        "device": "cpu",
        "num_threads": NUM_THREADS,
        "global_seed": GLOBAL_SEED,
    }
    config_path = EMB_DIR / "rad_dino_preprocessing_config.json"
    config_path.write_text(json.dumps(config, indent=2, default=str) + "\n", encoding="utf-8")

    provenance = {
        "model_id": MODEL_ID,
        "model_class": model.__class__.__name__,
        "model_config": model.config.to_dict(),
        "huggingface_commit_hash": getattr(model.config, "_commit_hash", None),
        "transformers_version": __import__("transformers").__version__,
        "torch_version": torch.__version__,
        "pillow_version": __import__("PIL").__version__,
        "numpy_version": np.__version__,
        "python_version": platform.python_version(),
        "device": "cpu",
        "num_threads": NUM_THREADS,
        "global_seed": GLOBAL_SEED,
        "pooling": "CLS token (last_hidden_state[:, 0])",
        "output_dimension": int(matrix.shape[1]),
    }
    provenance_path = EMB_DIR / "rad_dino_model_provenance.json"
    provenance_path.write_text(json.dumps(provenance, indent=2, default=str) + "\n", encoding="utf-8")

    report = [
        "RAD-DINO CXR EMBEDDING REPORT",
        f"run_id: {run_id}",
        f"output: {output_path.as_posix()}",
        f"output_sha256: {sha256_file(output_path)}",
        f"checks: {json.dumps(checks, sort_keys=True)}",
        "preprocessing: official microsoft/rad-dino AutoImageProcessor; 518x518 center crop; CXR-specific normalization",
        "model: microsoft/rad-dino; frozen eval mode; no training",
    ]
    report_path = EMB_DIR / "rad_dino_extraction_report.txt"
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Saved {output_path} ({len(output)} rows, {matrix.shape[1]} dimensions)", flush=True)
    print(f"Saved {config_path}, {provenance_path}, and {report_path}", flush=True)


if __name__ == "__main__":
    main()
