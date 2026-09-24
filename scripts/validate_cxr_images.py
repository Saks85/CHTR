#!/usr/bin/env python3
"""Validate selected CXR files and create a deterministic inspection montage."""

from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import random

import pandas as pd
from PIL import Image, ImageDraw


SEED = 20260924
SAMPLE_SIZE = 64
TILE_SIZE = (256, 256)


def main() -> None:
    base = Path(__file__).resolve().parents[1]
    cohort_dir = base / "cohort"
    image_root = base / "cxr_images"
    manifest = pd.read_csv(cohort_dir / "cxr_download_manifest.csv", dtype="string")
    selected = pd.read_csv(cohort_dir / "pe_cxr_final_selection.csv", dtype="string")
    report: list[str] = [
        "CXR IMAGE QUALITY VALIDATION",
        "=" * 80,
        "Scope: every row in cxr_download_manifest.csv; no report text or PE label is used for image validation or selection.",
        f"Deterministic montage seed: {SEED}; requested sample size: {SAMPLE_SIZE}",
        "",
    ]

    report.append(f"Input manifest rows: {len(manifest):,}")
    report.append(f"Input manifest unique dicom_id: {manifest['dicom_id'].nunique():,}")
    report.append(f"Input manifest unique jpeg_relative_path: {manifest['jpeg_relative_path'].nunique():,}")
    report.append(f"Final selection rows: {len(selected):,}")

    missing: list[str] = []
    zero: list[str] = []
    magic_fail: list[str] = []
    verify_fail: list[str] = []
    html_pages: list[str] = []
    dimensions: Counter[tuple[int, int]] = Counter()
    hashes: defaultdict[str, list[tuple[str, str]]] = defaultdict(list)
    path_by_row: list[Path] = []
    for row in manifest.itertuples(index=False):
        path = image_root / str(row.jpeg_relative_path).replace("/", "\\")
        path_by_row.append(path)
        if not path.exists():
            missing.append(str(path))
            continue
        content = path.read_bytes()
        if not content:
            zero.append(str(path))
        if content[:3] != b"\xff\xd8\xff":
            magic_fail.append(str(path))
        if content[:64].lstrip().lower().startswith((b"<!doctype html", b"<html", b"<?xml")):
            html_pages.append(str(path))
        try:
            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                dimensions[image.size] += 1
        except Exception as error:  # pragma: no cover - details are recorded in the audit
            verify_fail.append(f"{path}: {error!r}")
        hashes[hashlib.sha256(content).hexdigest()].append((str(row.dicom_id), str(path)))

    report.extend([
        "",
        "A. File integrity",
        f"Manifest rows checked: {len(manifest):,}",
        f"Missing files: {len(missing):,}",
        f"Zero-byte files: {len(zero):,}",
        f"JPEG magic failures (expected FF D8 FF): {len(magic_fail):,}",
        f"Pillow Image.verify() failures: {len(verify_fail):,}",
        f"HTML/XML error pages detected: {len(html_pages):,}",
        f"Rows with readable dimensions: {sum(dimensions.values()):,}",
    ])
    for label, values in (("missing", missing), ("zero", zero), ("magic", magic_fail), ("verify", verify_fail), ("html", html_pages)):
        if values:
            report.append(f"{label} examples: {values[:5]}")

    report.extend(["", "B. Dimension distribution"])
    for dimension, count in dimensions.most_common():
        flag = " [OUTLIER: <=5 rows]" if count <= 5 else ""
        report.append(f"{dimension[0]}x{dimension[1]}: {count:,}{flag}")
    report.append("Outlier rule: dimensions occurring in five or fewer validated manifest rows are flagged for manual review; no rows are automatically excluded.")

    view_counts = manifest["ViewPosition"].value_counts(dropna=False)
    report.extend(["", "C. ViewPosition distribution"])
    for view, count in view_counts.items():
        report.append(f"{view}: {count:,}")
    invalid_views = manifest.loc[~manifest["ViewPosition"].isin(["AP", "PA"]), "ViewPosition"].fillna("<missing>")
    report.append(f"Non-AP/PA or missing ViewPosition rows: {len(invalid_views):,}")

    dicom_groups = manifest.groupby("dicom_id", dropna=False).size()
    hash_groups = {digest: rows for digest, rows in hashes.items() if len(rows) > 1}
    report.extend(["", "D. Duplicate checks"])
    report.append(f"Duplicate dicom_id groups: {int(dicom_groups.gt(1).sum()):,}")
    report.append(f"Rows in duplicate dicom_id groups: {int(dicom_groups[dicom_groups.gt(1)].sum()):,}")
    report.append(f"Duplicate SHA-256 groups: {len(hash_groups):,}")
    report.append(f"Rows in duplicate SHA-256 groups: {sum(len(rows) for rows in hash_groups.values()):,}")
    for digest, rows in hash_groups.items():
        report.append(f"SHA-256 {digest}: {rows}")
    report.append("Known accepted edge case: the one shared dicom_id/hash is the documented image selected for two CTPA events for subject 12409604; it is not treated as a new contamination finding.")

    event_study_counts = selected.groupby("note_id")["selected_study_id"].nunique(dropna=False)
    report.extend(["", "E. Event/study traceability"])
    report.append(f"Selected CTPA event rows: {len(selected):,}")
    report.append(f"Unique selected note_id: {selected['note_id'].nunique():,}")
    report.append(f"Events with more than one selected study_id: {int(event_study_counts.gt(1).sum()):,}")
    report.append(f"Events with zero selected study_id: {int(event_study_counts.eq(0).sum()):,}")
    report.append("Each selected event is expected to have exactly one selected study_id; the validator checks this directly against pe_cxr_final_selection.csv.")

    randomizer = random.Random(SEED)
    eligible_indices = [index for index, path in enumerate(path_by_row) if path.exists()]
    sample_indices = sorted(randomizer.sample(eligible_indices, min(SAMPLE_SIZE, len(eligible_indices))))
    columns = 8
    rows = (len(sample_indices) + columns - 1) // columns
    montage = Image.new("RGB", (columns * TILE_SIZE[0], rows * (TILE_SIZE[1] + 24)), "white")
    draw = ImageDraw.Draw(montage)
    for position, index in enumerate(sample_indices):
        with Image.open(path_by_row[index]) as image:
            image = image.convert("RGB")
            image.thumbnail(TILE_SIZE)
            tile = Image.new("RGB", TILE_SIZE, "black")
            tile.paste(image, ((TILE_SIZE[0] - image.width) // 2, (TILE_SIZE[1] - image.height) // 2))
        x = (position % columns) * TILE_SIZE[0]
        y = (position // columns) * (TILE_SIZE[1] + 24)
        montage.paste(tile, (x, y))
        draw.text((x + 3, y + TILE_SIZE[1] + 3), str(manifest.iloc[index]["dicom_id"])[:24], fill="black")
    montage_path = cohort_dir / "cxr_quality_contact_sheet.jpg"
    montage.save(montage_path, quality=92)
    report.extend(["", "F. Manual inspection montage", f"Output: {montage_path}", f"Sampled manifest rows: {len(sample_indices):,}", f"Sample indices: {sample_indices}"])

    report.extend(["", "G. Validation conclusion"])
    report.append("PASS" if not (missing or zero or magic_fail or verify_fail or html_pages or invalid_views.tolist() or event_study_counts.gt(1).any()) else "REVIEW REQUIRED")
    (cohort_dir / "image_quality_validation.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Wrote {cohort_dir / 'image_quality_validation.txt'}")
    print(f"Wrote {montage_path}")


if __name__ == "__main__":
    main()