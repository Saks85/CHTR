#!/usr/bin/env python3
"""Aggregate-only enrichment audit for the Ext-PE cohort."""

from __future__ import annotations

import gzip
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd


BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE / "scripts"))
from ext_pe_time import parse_ext_pe_timestamp


COHORT = BASE / "cohort" / "pe_cohort.csv"
EXT_PE = BASE / "mimic-iv-ext-pe-pulmonary-embolism-labels-for-ct-pulmonary-angiography-radiology-reports-1.0.0" / "MIMIC-IV-Ext-PE.csv"
HOSP = BASE / "mimic-iv-3.1" / "hosp"
ED = BASE / "mimic-iv-ed-2.2" / "ed"
OUT = Path(__file__).resolve().parent / "enrichment_v1_report.txt"


def quantiles(series: pd.Series) -> str:
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return "n=0"
    q = values.quantile([0.25, 0.50, 0.75, 0.90, 0.95])
    return "n={:,}; p25={:.3f}; p50={:.3f}; p75={:.3f}; p90={:.3f}; p95={:.3f}".format(
        len(values), q[0.25], q[0.50], q[0.75], q[0.90], q[0.95]
    )


def fmt_counts(values: pd.Series) -> str:
    counts = values.value_counts().sort_index()
    return ", ".join(f"{int(k)}:{int(v):,}" for k, v in counts.items()) or "none"


def parse_events() -> tuple[pd.DataFrame, int]:
    cohort = pd.read_csv(
        COHORT,
        dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "ctpa_time": "string"},
    )
    raw = pd.read_csv(
        EXT_PE,
        usecols=["note_id", "charttime"],
        dtype={"note_id": "string", "charttime": "string"},
    )
    raw["parsed"] = raw["charttime"].map(parse_ext_pe_timestamp)
    cohort["parsed"] = cohort["ctpa_time"].map(parse_ext_pe_timestamp)
    comparison = cohort[["note_id", "parsed"]].merge(
        raw[["note_id", "parsed"]].rename(columns={"parsed": "raw_parsed"}),
        on="note_id",
        how="outer",
        indicator=True,
    )
    mismatch = int(
        (
            (comparison["_merge"] != "both")
            | (comparison["parsed"] != comparison["raw_parsed"])
        ).sum()
    )
    events = cohort.rename(columns={"parsed": "index_time"}).copy()
    events["index_date"] = events["index_time"].dt.normalize()
    return events, mismatch


def file_inventory() -> list[tuple[str, int, str]]:
    names = [
        "labevents.csv",
        "d_labitems.csv",
        "diagnoses_icd.csv",
        "d_icd_diagnoses.csv",
        "procedures_icd.csv",
        "d_icd_procedures.csv",
        "admissions.csv",
        "omr.csv",
    ]
    rows = []
    for name in names:
        path = HOSP / name
        with path.open("rb") as handle:
            header = handle.readline().decode("utf-8").rstrip("\r\n")
        rows.append((name, path.stat().st_size, header))
    return rows


def labitem_matches() -> pd.DataFrame:
    labels = pd.read_csv(HOSP / "d_labitems.csv", dtype="string")
    pattern = re.compile(
        r"\b(?:d-?dimer|troponin|bnp|natriuretic|lactate|creatinine|hemoglobin|hematocrit|"
        r"platelet|white blood|wbc|ph|pco2|po2|base excess|bicarbonate|sodium|"
        r"potassium|glucose|inr|pt|ptt)\b",
        flags=re.IGNORECASE,
    )
    return labels[labels["label"].fillna("").str.contains(pattern, regex=True)].copy()


def history_report(events: pd.DataFrame) -> list[str]:
    admissions = pd.read_csv(
        HOSP / "admissions.csv",
        usecols=["subject_id", "hadm_id", "admittime", "dischtime"],
        dtype={"subject_id": "Int64", "hadm_id": "Int64"},
        parse_dates=["admittime", "dischtime"],
    )
    diagnoses = pd.read_csv(
        HOSP / "diagnoses_icd.csv",
        usecols=["hadm_id", "icd_version"],
        dtype={"hadm_id": "Int64", "icd_version": "Int64"},
    )
    procedures = pd.read_csv(
        HOSP / "procedures_icd.csv",
        usecols=["hadm_id", "icd_version"],
        dtype={"hadm_id": "Int64", "icd_version": "Int64"},
    )
    admission_groups = {
        subject: frame.sort_values("dischtime").reset_index(drop=True)
        for subject, frame in admissions.groupby("subject_id", dropna=True)
    }
    output = []
    for buffer_hours in (0, 1, 3, 6, 12):
        counts = []
        gaps = []
        prior_hadm_by_event = {}
        for row in events.itertuples(index=False):
            frame = admission_groups.get(row.subject_id)
            if frame is None:
                prior_hadm_by_event[row.note_id] = []
                counts.append(0)
                continue
            cutoff = row.index_time - pd.Timedelta(hours=buffer_hours)
            eligible = frame[frame["dischtime"] < cutoff]
            hadms = eligible["hadm_id"].dropna().astype("int64").tolist()
            prior_hadm_by_event[row.note_id] = hadms
            counts.append(len(hadms))
            if hadms:
                gaps.append((row.index_time - eligible.iloc[-1]["dischtime"]).total_seconds() / 3600)
        all_prior = sorted({hadm for hadms in prior_hadm_by_event.values() for hadm in hadms})
        dx = diagnoses[diagnoses["hadm_id"].isin(all_prior)]
        px = procedures[procedures["hadm_id"].isin(all_prior)]
        dx_versions = dx["icd_version"].value_counts().sort_index()
        px_versions = px["icd_version"].value_counts().sort_index()
        dx_text = ", ".join(f"v{int(k)}:{int(v):,}" for k, v in dx_versions.items()) or "none"
        px_text = ", ".join(f"v{int(k)}:{int(v):,}" for k, v in px_versions.items()) or "none"
        output.extend(
            [
                f"Buffer {buffer_hours} h:",
                f"  events with >=1 prior admission: {sum(value > 0 for value in counts):,} / {len(events):,}",
                f"  prior-admission count distribution: {fmt_counts(pd.Series(counts))}",
                f"  hours from latest prior dischtime to index: {quantiles(pd.Series(gaps))}",
                f"  prior diagnoses_icd rows by ICD version: {dx_text}",
                f"  prior procedures_icd rows by ICD version: {px_text}",
            ]
        )
    return output


def same_hadm_report(events: pd.DataFrame) -> tuple[int, int]:
    admissions = pd.read_csv(
        HOSP / "admissions.csv",
        usecols=["hadm_id", "admittime"],
        dtype={"hadm_id": "Int64"},
        parse_dates=["admittime"],
    ).drop_duplicates("hadm_id")
    joined = events.loc[events["hadm_id"].notna(), ["hadm_id", "index_time"]].merge(admissions, on="hadm_id", how="left")
    return int((joined["admittime"] >= joined["index_time"]).sum()), int((joined["admittime"] < joined["index_time"]).sum())


def omr_report(events: pd.DataFrame) -> tuple[int, float | None]:
    omr = pd.read_csv(
        HOSP / "omr.csv",
        usecols=["subject_id", "chartdate", "result_name"],
        dtype={"subject_id": "Int64", "result_name": "string"},
        parse_dates=["chartdate"],
    )
    pattern = re.compile(r"weight|bmi|height", re.IGNORECASE)
    omr = omr[omr["result_name"].fillna("").str.contains(pattern, regex=True)].copy()
    joined = events[["note_id", "subject_id", "index_date"]].merge(omr, on="subject_id", how="left")
    joined = joined[joined["chartdate"] < joined["index_date"]]
    latest = joined.sort_values("chartdate").drop_duplicates("note_id", keep="last")
    ages = (events.set_index("note_id").loc[latest["note_id"], "index_date"].to_numpy() - latest["chartdate"].to_numpy()).astype("timedelta64[D]").astype(int)
    return latest["note_id"].nunique(), float(np.median(ages)) if len(ages) else None


def ed_linkage(events: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int | float | str]]:
    ed = pd.read_csv(
        ED / "edstays.csv.gz",
        dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64"},
        parse_dates=["intime", "outtime"],
    )
    candidates = events[["note_id", "subject_id", "hadm_id", "index_time"]].merge(ed, on="subject_id", how="left")
    candidates = candidates[candidates["intime"].notna() & (candidates["intime"] <= candidates["index_time"])].copy()
    candidates["a"] = candidates["hadm_id_x"].notna() & (candidates["hadm_id_x"] == candidates["hadm_id_y"]) & (candidates["outtime"] < candidates["index_time"])
    candidates["b"] = (candidates["intime"] <= candidates["index_time"]) & (candidates["index_time"] <= candidates["outtime"])
    candidates["c"] = (candidates["outtime"] < candidates["index_time"]) & ((candidates["index_time"] - candidates["outtime"]) <= pd.Timedelta(hours=24))
    flags = candidates.groupby("note_id")[["a", "b", "c"]].any().reindex(events["note_id"], fill_value=False)
    selected = []
    for row in events[["note_id", "index_time"]].itertuples(index=False):
        subset = candidates[candidates["note_id"] == row.note_id]
        for kind in ("a", "b", "c"):
            chosen = subset[subset[kind]]
            if not chosen.empty:
                selected.append(chosen.sort_values(["outtime", "intime", "stay_id"], ascending=False).iloc[0])
                break
    linked = pd.DataFrame(selected)
    if linked.empty:
        linked = pd.DataFrame(columns=["note_id", "index_time", "stay_id"])
    linked = linked[["note_id", "index_time", "stay_id"]].copy()
    linked["hours_intime_to_index"] = (linked["index_time"] - linked["intime"]).dt.total_seconds() / 3600 if "intime" in linked else np.nan
    # Reattach intime for the selected rows without changing the report's event-level output.
    chosen_rows = []
    for row in events[["note_id", "index_time"]].itertuples(index=False):
        subset = candidates[candidates["note_id"] == row.note_id]
        selected_row = None
        for kind in ("a", "b", "c"):
            chosen = subset[subset[kind]]
            if not chosen.empty:
                selected_row = chosen.sort_values(["outtime", "intime", "stay_id"], ascending=False).iloc[0]
                break
        if selected_row is not None:
            chosen_rows.append((row.note_id, selected_row["stay_id"], selected_row["intime"], row.index_time))
    linked = pd.DataFrame(chosen_rows, columns=["note_id", "stay_id", "intime", "index_time"])
    linked["hours_intime_to_index"] = (linked["index_time"] - linked["intime"]).dt.total_seconds() / 3600
    metrics = {
        "a": int(flags["a"].sum()),
        "b": int(flags["b"].sum()),
        "c": int(flags["c"].sum()),
        "union": int(flags.any(axis=1).sum()),
        "a_c_overlap": int((flags["a"] & flags["c"]).sum()),
        "hours": quantiles(linked["hours_intime_to_index"]),
    }
    return linked, metrics


def medication_report(events: pd.DataFrame, linked: pd.DataFrame) -> tuple[int, int, int, int]:
    mapping = pd.read_csv(BASE / "cohort" / "ehr_medication_mapping.csv", dtype="string")
    lookup = {
        (row["identifier_type"], row["identifier"]): row["class"]
        for _, row in mapping.iterrows()
    }

    def norm_id(value: object, width: int) -> str:
        if pd.isna(value):
            return ""
        digits = re.sub(r"[^0-9]", "", str(value))
        return digits.zfill(width) if digits else ""

    def norm_name(value: object) -> str:
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", str(value).lower())).strip() if pd.notna(value) else ""

    stay_events = linked[["note_id", "stay_id", "index_time"]]
    results = []
    for filename, usecols in (
        ("medrecon.csv.gz", ["stay_id", "charttime", "name", "gsn", "ndc"]),
        ("pyxis.csv.gz", ["stay_id", "charttime", "name", "gsn"]),
    ):
        frame = pd.read_csv(ED / filename, usecols=usecols, dtype={"stay_id": "Int64", "name": "string", "gsn": "string", "ndc": "string"}, parse_dates=["charttime"])
        if "ndc" not in frame:
            frame["ndc"] = pd.NA
        results.append(stay_events.merge(frame, on="stay_id", how="left"))
    medrecon, pyxis = results
    totals = []
    for frame in (medrecon, pyxis):
        frame = frame[frame["charttime"].notna() & (frame["charttime"] <= frame["index_time"])].copy()
        frame["matched"] = frame.apply(
            lambda row: bool(
                lookup.get(("ndc", norm_id(row["ndc"], 11)))
                or lookup.get(("gsn", norm_id(row["gsn"], 6)))
                or lookup.get(("name", norm_name(row["name"])))
            ),
            axis=1,
        )
        grouped = frame.groupby("note_id").agg(rows=("charttime", "size"), matches=("matched", "sum"))
        totals.append(grouped.reindex(linked["note_id"]).fillna(0))
    return (
        int((totals[0]["rows"] == 0).sum()),
        int(((totals[0]["rows"] > 0) & (totals[0]["matches"] == 0)).sum()),
        int((totals[1]["rows"] == 0).sum()),
        int(((totals[1]["rows"] > 0) & (totals[1]["matches"] == 0)).sum()),
    )


def main() -> None:
    events, mismatch = parse_events()
    inventory = file_inventory()
    labitems = labitem_matches()
    history = history_report(events)
    same_hadm = same_hadm_report(events)
    omr = omr_report(events)
    linked, ed_metrics = ed_linkage(events)
    med_counts = medication_report(events, linked)

    with OUT.open("w", encoding="utf-8") as report:
        report.write("COHORT ENRICHMENT V1 AGGREGATE REPORT\n")
        report.write("No patient-level rows or free-text fields are included.\n\n")
        report.write("0. Parser check\n")
        report.write(f"Events in cohort: {len(events):,}\n")
        report.write(f"Timestamp mismatches versus parse_ext_pe_timestamp(raw charttime): {mismatch:,}\n\n")
        report.write("1. MIMIC-IV-3.1 hosp file inventory\n")
        for name, size, header in inventory:
            report.write(f"{name}\t{size:,} bytes\t{header}\n")
        report.write("\n2. Matching d_labitems rows\n")
        report.write("itemid\tlabel\tfluid\tcategory\n")
        for row in labitems.itertuples(index=False):
            report.write(f"{row.itemid}\t{row.label}\t{row.fluid}\t{row.category}\n")
        report.write("\n3. History coverage by dischtime buffer\n")
        report.write("\n".join(history) + "\n\n")
        report.write("4. Same-hadm rule\n")
        report.write(f"Events with non-null hadm_id and current admittime >= index: {same_hadm[0]:,}\n")
        report.write(f"Events with non-null hadm_id and current admittime < index: {same_hadm[1]:,}\n\n")
        report.write("5. OMR prior anthropometrics\n")
        report.write(f"Events with prior weight/BMI/height record: {omr[0]:,} / {len(events):,}\n")
        report.write(f"Median age in days of latest prior record: {omr[1] if omr[1] is not None else 'n/a'}\n\n")
        report.write("6. ED linkage v2\n")
        report.write(f"Precedence (a) exact hadm stay ending before index: {ed_metrics['a']:,}\n")
        report.write(f"Precedence (b) containing stay: {ed_metrics['b']:,}\n")
        report.write(f"Precedence (c) same-subject stay ending within 24 h before index: {ed_metrics['c']:,}\n")
        report.write(f"Union count: {ed_metrics['union']:,}\n")
        report.write(f"Overlap between (a) and (c): {ed_metrics['a_c_overlap']:,}\n")
        report.write(f"Hours from selected ED intime to index: {ed_metrics['hours']}\n\n")
        report.write("7. ED-present medication coverage\n")
        report.write(f"ED-present events: {len(linked):,}\n")
        report.write(f"medrecon: zero pre-index rows={med_counts[0]:,}; rows present but zero class matches={med_counts[1]:,}\n")
        report.write(f"pyxis: zero pre-index rows={med_counts[2]:,}; rows present but zero class matches={med_counts[3]:,}\n")


if __name__ == "__main__":
    main()
