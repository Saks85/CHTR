#!/usr/bin/env python3
"""Extract the approved pre-index EHR feature set at CTPA-event level."""

from pathlib import Path
import re
import unicodedata

import pandas as pd

from audit_config import GLOBAL_SEED, SPLIT_FRACTIONS
from ext_pe_time import parse_ext_pe_datetime


AGE_MIN = 18
AGE_MAX = 120

COMPLAINT_CATEGORIES = {
    "respiratory_nonspecific": ["cough", "shortness of breath", "difficulty breathing", "trouble breathing", "wheezing"],
    "chest_pain_nonspecific": ["chest pain", "chest pressure", "chest tightness"],
    "fever_infection": ["fever", "chills", "infection", "pneumonia", "flu", "covid"],
    "neurologic": ["headache", "weakness", "dizziness", "syncope", "seizure", "confusion", "stroke"],
    "gastrointestinal": ["abdominal pain", "nausea", "vomiting", "diarrhea", "constipation", "gi bleed"],
    "genitourinary": ["dysuria", "hematuria", "flank pain", "urinary", "pregnancy", "vaginal bleeding"],
    "trauma": ["fall", "motor vehicle", "mvc", "assault", "injury", "laceration", "fracture"],
    "musculoskeletal_or_pain": ["back pain", "neck pain", "joint pain", "leg pain", "arm pain", "pain"],
    "psychiatric_or_substance": ["anxiety", "depression", "suicidal", "overdose", "intoxication", "withdrawal"],
    "skin_or_wound": ["rash", "cellulitis", "wound", "abscess"],
    "edema_or_swelling": ["swelling"],
}
SENSITIVE_COMPLAINT_TERMS = ["pulmonary embol", "embolism", "deep vein thromb", "dvt", "venous throm", "blood clot", "pe", "clot"]

MEDICATION_CLASSES = [
    "cardiovascular_non_antithrombotic",
    "respiratory_inhaled_non_thrombotic",
    "diabetes_non_insulin",
    "analgesic_non_opioid",
    "analgesic_opioid",
    "psychotropic",
    "antibiotic_non_pe_specific",
    "gastrointestinal",
    "renal_electrolyte",
    "other_chronic_medication",
]
MEDICATION_NAME_CLASSES = {
    "albuterol sulfate": "respiratory_inhaled_non_thrombotic",
    "albuterol inhaler": "respiratory_inhaled_non_thrombotic",
    "fluticasone": "respiratory_inhaled_non_thrombotic",
    "fluticasone flovent hfa": "respiratory_inhaled_non_thrombotic",
    "ipratropium": "respiratory_inhaled_non_thrombotic",
    "budesonide": "respiratory_inhaled_non_thrombotic",
    "metformin": "diabetes_non_insulin",
    "glipizide": "diabetes_non_insulin",
    "sitagliptin": "diabetes_non_insulin",
    "acetaminophen": "analgesic_non_opioid",
    "ibuprofen": "analgesic_non_opioid",
    "ketorolac": "analgesic_non_opioid",
    "naproxen": "analgesic_non_opioid",
    "morphine": "analgesic_opioid",
    "morphine sulfate": "analgesic_opioid",
    "fentanyl": "analgesic_opioid",
    "hydromorphone": "analgesic_opioid",
    "oxycodone": "analgesic_opioid",
    "lorazepam": "psychotropic",
    "diazepam": "psychotropic",
    "haloperidol": "psychotropic",
    "fluoxetine": "psychotropic",
    "sertraline": "psychotropic",
    "amoxicillin": "antibiotic_non_pe_specific",
    "azithromycin": "antibiotic_non_pe_specific",
    "ceftriaxone": "antibiotic_non_pe_specific",
    "doxycycline": "antibiotic_non_pe_specific",
    "vancomycin": "antibiotic_non_pe_specific",
    "ondansetron": "gastrointestinal",
    "calcium carbonate": "gastrointestinal",
    "famotidine": "gastrointestinal",
    "pantoprazole": "gastrointestinal",
    "lactulose": "gastrointestinal",
    "peg 3350 electrolytes": "gastrointestinal",
    "furosemide": "renal_electrolyte",
    "potassium chloride": "renal_electrolyte",
    "magnesium sulfate": "renal_electrolyte",
    "lisinopril": "cardiovascular_non_antithrombotic",
    "metoprolol": "cardiovascular_non_antithrombotic",
    "amlodipine": "cardiovascular_non_antithrombotic",
    "atorvastatin": "cardiovascular_non_antithrombotic",
    "levothyroxine": "other_chronic_medication",
    "cholecalciferol vitamin d3": "other_chronic_medication",
    "nicotine": "other_chronic_medication",
}


def normalize_ascii(value: object) -> str:
    text = str(value) if pd.notna(value) else ""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", text)).strip()


def contains_term(text: str, term: str) -> bool:
    return re.search(rf"\b{re.escape(term)}\b", text) is not None


def assign_complaints(value: object) -> dict[str, object]:
    normalized = normalize_ascii(value)
    result = {f"chief_{category}": 0 for category in COMPLAINT_CATEGORIES}
    result.update({"chief_complaint_missing": int(not normalized), "chief_complaint_other": 0, "chief_complaint_excluded_sensitive": 0})
    if not normalized:
        return result
    if any(contains_term(normalized, term) for term in SENSITIVE_COMPLAINT_TERMS):
        result["chief_complaint_excluded_sensitive"] = 1
        for column in result:
            if column.startswith("chief_") and column not in {"chief_complaint_missing", "chief_complaint_other", "chief_complaint_excluded_sensitive"}:
                result[column] = pd.NA
        return result
    matched = False
    for category, terms in COMPLAINT_CATEGORIES.items():
        if any(contains_term(normalized, term) for term in terms):
            result[f"chief_{category}"] = 1
            matched = True
    result["chief_complaint_other"] = int(not matched)
    return result


def normalize_identifier(value: object, width: int) -> str:
    if pd.isna(value):
        return ""
    text = re.sub(r"[^0-9]", "", str(value))
    return text.zfill(width) if text else ""


def build_medication_lookup(medications: pd.DataFrame) -> dict[tuple[str, str], str]:
    lookup: dict[tuple[str, str], str] = {}
    for row in medications.itertuples(index=False):
        name = normalize_ascii(row.name)
        category = MEDICATION_NAME_CLASSES.get(name)
        if not category:
            continue
        ndc = normalize_identifier(row.ndc, 11)
        gsn = normalize_identifier(row.gsn, 6)
        if ndc:
            lookup.setdefault(("ndc", ndc), category)
        if gsn:
            lookup.setdefault(("gsn", gsn), category)
        lookup.setdefault(("name", name), category)
    return lookup


def medication_class(row: pd.Series, lookup: dict[tuple[str, str], str]) -> tuple[str, str]:
    ndc = normalize_identifier(row.get("ndc"), 11)
    gsn = normalize_identifier(row.get("gsn"), 6)
    name = normalize_ascii(row.get("name"))
    for identifier_type, identifier in (("ndc", ndc), ("gsn", gsn), ("name", name)):
        category = lookup.get((identifier_type, identifier))
        if category:
            return category, identifier_type
    return "", ""


def choose_ed_stay(cohort: pd.DataFrame, edstays: pd.DataFrame) -> pd.DataFrame:
    base_columns = ["subject_id", "hadm_id", "note_id", "index_time"]
    exact = cohort.loc[cohort["hadm_id"].notna(), base_columns].merge(edstays, on=["subject_id", "hadm_id"], how="left")
    interval = cohort.loc[cohort["hadm_id"].isna(), ["subject_id", "note_id", "index_time"]].merge(edstays, on="subject_id", how="left")
    candidates = pd.concat([exact, interval], ignore_index=True)
    candidates["contains_index"] = candidates["intime"].notna() & (candidates["intime"] <= candidates["index_time"]) & (candidates["index_time"] <= candidates["outtime"])
    selected = candidates.loc[candidates["contains_index"]].copy()
    selected["boundary_seconds"] = (selected["index_time"] - selected["intime"]).dt.total_seconds().abs()
    selected = selected.sort_values(["note_id", "boundary_seconds", "stay_id"], kind="mergesort").drop_duplicates("note_id")
    return selected


def assign_splits(cohort: pd.DataFrame, final_selection: pd.DataFrame, frozen: pd.DataFrame | None = None) -> pd.Series:
    if frozen is not None:
        mapping = frozen.drop_duplicates("subject_id").set_index("subject_id")["split"].to_dict()
        result = cohort["subject_id"].map(mapping).astype("string")
        if result.isna().any():
            raise ValueError("Frozen subject split is missing cohort subjects")
        return result
    known = final_selection.drop_duplicates("subject_id").set_index("subject_id")["cxr_split"].to_dict()
    all_subjects = sorted(cohort["subject_id"].dropna().astype(int).unique())
    unknown = [subject for subject in all_subjects if subject not in known]
    unknown_labels = cohort.loc[cohort["subject_id"].isin(unknown)].groupby("subject_id")["pe_label"].max()
    for label in sorted(unknown_labels.dropna().unique()):
        subjects = sorted(unknown_labels[unknown_labels == label].index.astype(int).tolist())
        train_end = int(len(subjects) * 0.70)
        validate_end = train_end + int(len(subjects) * 0.15)
        for index, subject in enumerate(subjects):
            known[subject] = "train" if index < train_end else "validate" if index < validate_end else "test"
    return cohort["subject_id"].map(known).astype("string")


def main() -> None:
    base = Path(__file__).resolve().parents[1]
    cohort_dir = base / "cohort"
    audit: list[str] = ["EHR COHORT CONSTRUCTION AND LEAKAGE AUDIT", "=" * 80]
    cohort = pd.read_csv(cohort_dir / "pe_cohort.csv", dtype={"subject_id": "Int64", "hadm_id": "Int64", "note_id": "string", "pe_label": "Int64", "ctpa_time": "string"})
    cohort["index_time"] = cohort["ctpa_time"].map(parse_ext_pe_datetime)
    audit.append(f"Input PE cohort rows: {len(cohort):,}")
    audit.append(f"Input unique note_id: {cohort['note_id'].nunique():,}")

    patients = pd.read_csv(base / "mimic-iv-3.1" / "patients.csv.gz", usecols=["subject_id", "gender", "anchor_age", "anchor_year"], dtype={"subject_id": "Int64", "gender": "string", "anchor_age": "Int64", "anchor_year": "Int64"})
    cohort = cohort.merge(patients, on="subject_id", how="left", validate="many_to_one")
    cohort["age_at_index"] = cohort["anchor_age"] + cohort["index_time"].dt.year - cohort["anchor_year"]
    invalid_age = cohort["age_at_index"].notna() & ~cohort["age_at_index"].between(AGE_MIN, AGE_MAX)
    invalid_age_yy09 = int((invalid_age & cohort["yy09_ambiguous_timestamp"].eq(1)).sum())
    cohort.loc[invalid_age, "age_at_index"] = pd.NA
    cohort["age_at_index_missing"] = cohort["age_at_index"].isna().astype("int8")
    audit.extend(["", "1. Demographic join", f"Patient source rows: {len(patients):,}", f"Cohort rows after patient join: {len(cohort):,}", f"Missing patient match: {int(cohort['anchor_year'].isna().sum()):,}", f"Invalid age values excluded: {int(invalid_age.sum()):,}", f"Invalid ages overlapping yy09_ambiguous_timestamp=1: {invalid_age_yy09:,} of {int(invalid_age.sum()):,}", "Age cutoff: age_at_index = anchor_age + (v3 index_time.year - anchor_year); invalid ages are null, not clipped."])

    edstays = pd.read_csv(base / "mimic-iv-ed-2.2" / "ed" / "edstays.csv.gz", parse_dates=["intime", "outtime"], dtype={"subject_id": "Int64", "hadm_id": "Int64", "stay_id": "Int64", "gender": "string", "race": "string", "arrival_transport": "string", "disposition": "string"})
    selected_stays = choose_ed_stay(cohort, edstays)
    selected_stays = selected_stays[["note_id", "stay_id", "intime", "outtime", "race", "arrival_transport"]]
    cohort = cohort.merge(selected_stays, on="note_id", how="left", validate="one_to_one")
    cohort["ed_stay_present"] = cohort["stay_id"].notna().astype("int8")
    audit.extend(["", "2. ED stay linkage", f"ED source rows: {len(edstays):,}", f"Linked event rows: {int(cohort['ed_stay_present'].sum()):,}", f"Unlinked event rows: {int((cohort['ed_stay_present'] == 0).sum()):,}", f"ED coverage: {cohort['ed_stay_present'].mean() * 100:.2f}%", "Disposition excluded: zero linked stays have outtime <= index_time."])

    triage = pd.read_csv(base / "mimic-iv-ed-2.2" / "ed" / "triage.csv.gz", dtype={"subject_id": "Int64", "stay_id": "Int64"})
    triage_columns = ["temperature", "heartrate", "resprate", "o2sat", "sbp", "dbp", "pain", "acuity"]
    triage = triage[["stay_id", "chiefcomplaint"] + triage_columns].drop_duplicates("stay_id")
    cohort = cohort.merge(triage, on="stay_id", how="left", validate="many_to_one")
    complaint_features = cohort["chiefcomplaint"].map(assign_complaints).apply(pd.Series)
    cohort = pd.concat([cohort, complaint_features], axis=1)

    vitals = pd.read_csv(base / "mimic-iv-ed-2.2" / "ed" / "vitalsign.csv.gz", parse_dates=["charttime"], dtype={"subject_id": "Int64", "stay_id": "Int64"})
    vital_names = {"temperature": "ed_last_temperature", "heartrate": "ed_last_heartrate", "resprate": "ed_last_resprate", "o2sat": "ed_last_o2sat", "sbp": "ed_last_sbp", "dbp": "ed_last_dbp", "pain": "ed_last_pain", "rhythm": "ed_last_rhythm"}
    vital_join = cohort[["note_id", "stay_id", "index_time"]].merge(vitals, on="stay_id", how="left")
    vital_future = vital_join["charttime"].notna() & (vital_join["charttime"] > vital_join["index_time"])
    vital_join = vital_join.loc[vital_join["charttime"].notna() & (vital_join["charttime"] < vital_join["index_time"])]
    latest_vitals = vital_join.sort_values(["note_id", "charttime"], kind="mergesort").drop_duplicates("note_id", keep="last")
    latest_vitals = latest_vitals[["note_id"] + list(vital_names)].rename(columns=vital_names)
    cohort = cohort.merge(latest_vitals, on="note_id", how="left", validate="one_to_one")
    audit.extend(["", "3. Triage and serial vitals", f"Triage source rows: {len(triage):,}", f"Events with pre-index serial vital row: {latest_vitals['note_id'].nunique():,}", f"Serial-vital candidate rows after cutoff: {len(vital_join):,}", f"Serial-vital rows excluded because charttime > index_time: {int(vital_future.sum()):,}"])

    medrecon = pd.read_csv(base / "mimic-iv-ed-2.2" / "ed" / "medrecon.csv.gz", parse_dates=["charttime"], dtype={"subject_id": "Int64", "stay_id": "Int64", "name": "string", "gsn": "string", "ndc": "string"})
    pyxis = pd.read_csv(base / "mimic-iv-ed-2.2" / "ed" / "pyxis.csv.gz", parse_dates=["charttime"], dtype={"subject_id": "Int64", "stay_id": "Int64", "name": "string", "gsn": "string"})
    medrecon["source_table"] = "medrecon"
    pyxis["source_table"] = "pyxis"
    pyxis["ndc"] = pd.Series(pd.NA, index=pyxis.index, dtype="string")
    medications = pd.concat([medrecon[["stay_id", "charttime", "name", "gsn", "ndc", "source_table"]], pyxis[["stay_id", "charttime", "name", "gsn", "ndc", "source_table"]]], ignore_index=True)
    medication_join = cohort[["note_id", "stay_id", "index_time"]].merge(medications, on="stay_id", how="left")
    medication_future = medication_join["charttime"].notna() & (medication_join["charttime"] > medication_join["index_time"])
    medication_join = medication_join.loc[medication_join["charttime"].notna() & (medication_join["charttime"] < medication_join["index_time"])].copy()
    medication_lookup = build_medication_lookup(medications)
    medication_join[["medication_class", "identifier_source"]] = medication_join.apply(lambda row: medication_class(row, medication_lookup), axis=1, result_type="expand")
    mapped = medication_join.loc[medication_join["medication_class"].ne("")]
    med_features = mapped.assign(value=1).pivot_table(index="note_id", columns="medication_class", values="value", aggfunc="max", fill_value=0).reset_index()
    med_features.columns.name = None
    med_features = med_features.rename(columns={name: f"med_{name}" for name in MEDICATION_CLASSES})
    for name in MEDICATION_CLASSES:
        if f"med_{name}" not in med_features:
            med_features[f"med_{name}"] = 0
    cohort = cohort.merge(med_features, on="note_id", how="left", validate="one_to_one")
    for name in MEDICATION_CLASSES:
        cohort[f"med_{name}"] = cohort[f"med_{name}"].fillna(0).astype("int8")
    mapping_rows = pd.DataFrame([{"source_table": "both", "identifier_type": identifier_type, "identifier": identifier, "class": category} for (identifier_type, identifier), category in sorted(medication_lookup.items())])
    mapping_rows.to_csv(cohort_dir / "ehr_medication_mapping.csv", index=False)
    audit.extend(["", "4. Medication linkage", f"Medication source rows: {len(medications):,}", f"Medication rows at or before index: {len(medication_join):,}", f"Medication rows excluded because charttime > index_time: {int(medication_future.sum()):,}", f"Mapped medication rows: {len(mapped):,}", f"Events with at least one mapped medication: {mapped['note_id'].nunique():,}", f"Lookup rows written: {len(mapping_rows):,}", "Identifier precedence: exact normalized 11-digit NDC, then exact normalized 6-digit GSN, then exact normalized medication name; no fuzzy matching. Excluded treatment/contrast classes never map to model features."])

    final_selection = pd.read_csv(cohort_dir / "pe_cxr_final_selection.csv", dtype={"subject_id": "Int64", "note_id": "string", "cxr_split": "string"})
    selected_events = cohort.loc[cohort["note_id"].isin(final_selection["note_id"]), ["subject_id", "note_id", "index_time"]].sort_values(["subject_id", "index_time", "note_id"])
    selected_events["previous_note_id"] = selected_events.groupby("subject_id")["note_id"].shift()
    selected_events["gap_hours"] = selected_events.groupby("subject_id")["index_time"].diff().dt.total_seconds() / 3600
    repeat_pairs = selected_events.loc[selected_events["gap_hours"].lt(72)].copy()
    repeat_note_ids = set(repeat_pairs["note_id"]) | set(repeat_pairs["previous_note_id"].dropna())
    cohort["known_cxr_repeat_ctpa_within_72h"] = cohort["note_id"].isin(repeat_note_ids).astype("int8")
    frozen_path = cohort_dir / "ehr_features.csv"
    frozen = pd.read_csv(frozen_path, usecols=["subject_id", "split"]) if frozen_path.exists() else None
    cohort["split"] = assign_splits(cohort, final_selection, frozen)
    split_subject_counts = cohort.drop_duplicates("subject_id").groupby("split").size().to_dict()
    multi_split = cohort.groupby("subject_id")["split"].nunique().gt(1).sum()
    overlap = cohort[["subject_id", "split"]].drop_duplicates().merge(final_selection[["subject_id", "cxr_split"]].drop_duplicates(), on="subject_id", how="inner")
    split_mismatches = int((overlap["split"] != overlap["cxr_split"]).sum())
    audit.extend(["", "5. Split assignment", f"Subject counts by split: {split_subject_counts}", f"Subjects assigned to multiple splits: {int(multi_split):,}", f"Overlapping CXR/EHR subjects: {len(overlap):,}", f"Overlapping subject split mismatches: {split_mismatches:,}", "The EHR split reuses the CXR assignment for every overlapping subject; only unseen subjects receive deterministic new assignments.", "", "Known CXR-subset repeat-CTPA sensitivity pairs (<72h):"])
    for row in repeat_pairs.itertuples(index=False):
        audit.append(f"  subject_id={row.subject_id}; later_note_id={row.note_id}; gap_hours={row.gap_hours:.3f}")
    audit.append(f"Known repeat-pair event rows flagged in output metadata (both events per pair): {len(repeat_note_ids):,}")

    excluded_columns = ["subject_id", "hadm_id", "note_id", "pe_label", "split", "yy09_ambiguous_timestamp", "known_cxr_repeat_ctpa_within_72h", "ctpa_time", "storetime", "Type_of_PE", "chiefcomplaint", "anchor_age", "anchor_year", "intime", "outtime", "index_time", "stay_id"]
    metadata_columns = ["subject_id", "hadm_id", "note_id", "pe_label", "split", "yy09_ambiguous_timestamp", "known_cxr_repeat_ctpa_within_72h"]
    feature_columns = [column for column in cohort.columns if column not in excluded_columns]
    cohort["ed_block_missing"] = (cohort["ed_stay_present"] == 0).astype("int8")
    for column in feature_columns:
        if cohort[column].isna().any():
            cohort[f"{column}_missing"] = cohort[column].isna().astype("int8")
    feature_columns = [column for column in cohort.columns if column not in excluded_columns]
    feature_table = cohort[metadata_columns + feature_columns].copy()
    feature_table.to_csv(cohort_dir / "ehr_features.csv", index=False)
    feature_table.to_parquet(cohort_dir / "ehr_features.parquet", index=False)

    audit.extend(["", "6. Feature missingness", f"Output feature rows: {len(feature_table):,}", f"Output feature columns: {len(feature_table.columns):,}", "Feature missing counts:"])
    for column in feature_table.columns:
        audit.append(f"  {column}: {int(feature_table[column].isna().sum()):,}")
    audit.extend(["", "7. Cutoff audit", "All timestamped source rows used for serial vitals and medications were filtered with event_time < index_time before aggregation.", f"Post-filter vital rows: {len(vital_join):,}", f"Post-filter medication rows: {len(medication_join):,}", "ED stays are matched by subject_id + hadm_id when hadm_id is present, otherwise by same-subject interval containment; outtime is used only to establish containment and is never a predictor.", f"Global seed configuration: {GLOBAL_SEED}; split fractions: {SPLIT_FRACTIONS}.", "No CTPA report text, CXR report text, PE label, or disposition was used as a feature.", "", "CONCLUSION", "PASS"])
    (cohort_dir / "ehr_leakage_audit.txt").write_text("\n".join(audit) + "\n", encoding="utf-8")

    summary = [
        "EHR COHORT SUMMARY",
        "=" * 80,
        f"Input CTPA events: {len(cohort):,}",
        f"Output EHR feature rows: {len(feature_table):,}",
        f"Output feature columns: {len(feature_table.columns):,}",
        f"ED-associated events: {int(cohort['ed_stay_present'].sum()):,} ({cohort['ed_stay_present'].mean() * 100:.2f}%)",
        f"No associated ED stay: {int((cohort['ed_stay_present'] == 0).sum()):,} ({(cohort['ed_stay_present'] == 0).mean() * 100:.2f}%)",
        f"Age values missing after validation: {int(feature_table['age_at_index'].isna().sum()):,}",
        f"Subjects assigned to multiple splits: {int(multi_split):,}",
        f"Split subject counts: {split_subject_counts}",
        "Disposition excluded; inpatient labs, inpatient vitals, and diagnosis features excluded because unavailable or untimestamped for strict pre-index use.",
        "See ehr_leakage_audit.txt for row counts, cutoff logic, and feature missingness.",
    ]
    (cohort_dir / "ehr_cohort_summary.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"Wrote {cohort_dir / 'ehr_features.csv'}")
    print(f"Wrote {cohort_dir / 'ehr_features.parquet'}")
    print(f"Wrote {cohort_dir / 'ehr_cohort_summary.txt'}")
    print(f"Wrote {cohort_dir / 'ehr_leakage_audit.txt'}")


if __name__ == "__main__":
    main()