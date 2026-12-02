#!/usr/bin/env python3
"""Update metadata/DATA_DICTIONARY.tsv for the tables of the 2 Dec 2026 revision.

- metadata/ph/ph_accepted_measurements.tsv and ph_observation_audit.tsv: rows are
  rebuilt for the columns of the released v1.0.1 tables (existing descriptions
  are kept for unchanged columns);
- new tables: metadata/samples/specimen_assay_outcomes.tsv,
  metadata/samples/compartment_vocabulary.tsv,
  metadata/samples/laboratory_records/amplicon_laboratory_status.tsv,
  paper/updated_tables/assay_coverage_table.tsv, missingness_table.tsv,
  metadata/cohorts/source/protein_crosswalk/crosswalk_by_genome.tsv;
- evidence/release/sample_ledger.tsv: the meaning of the historical
  amplicon_flag / wgs_flag columns and of the compartment column;
- metadata/metagenome/canonical/*.tsv: rows regenerated from FIELDS/MISSING of
  scripts/release/prepare_mag_metadata.py, exactly as its register() step does
  (without touching the manifests).

Rows of other paths keep their order. Usage (repository root):
    python scripts/metadata/update_data_dictionary.py
Stdlib only.
"""
from __future__ import annotations

import csv
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DICT = ROOT / "metadata/DATA_DICTIONARY.tsv"
COLS = ["path", "field_or_pattern", "data_type", "unit", "missing_convention", "description"]
NB, NA = "never blank", "not applicable"
VOCAB = "metadata/samples/compartment_vocabulary.tsv"


def r(dtype, desc, missing=NB, unit=NA):
    return {"data_type": dtype, "unit": unit, "missing_convention": missing, "description": desc}


PH_NEW = {
    "sample_id": r("string", "Identifier of the physical specimen (tube) that was measured. Trip 4: field "
                   "replicate 2, as confirmed by the laboratory on 2026-09-10; other campaigns: as in the workbook."),
    "specimen_iri": r("string", "Graph IRI of the physical specimen that was measured (see sample_id)."),
    "replicate": r("integer", "Field replicate of the measured specimen (Trip 4: 2)."),
    "compartment": r("string", "Compartment term of the pH generator (Surface, Deep, Rhizosphere); see "
                     "compartment_label and " + VOCAB + "."),
    "compartment_code": r("string", "Compartment code S, D or PR (" + VOCAB + ")."),
    "compartment_label": r("string", "Controlled compartment label: surface, shallow subsurface or root-adjacent ("
                           + VOCAB + ")."),
    "workbook_sample_id": r("string", "Specimen identifier exactly as recorded in the pH workbook (Trip 4: replicate 1)."),
    "workbook_replicate": r("integer", "Field replicate as recorded in the pH workbook."),
    "workbook_specimen_iri": r("string", "Graph IRI of the specimen named in the workbook; differs from "
                               "specimen_iri for 155 admitted Trip 4 values."),
    "specimen_link_status": r("string", "confirmed_replicate_2_laboratory_record (Trip 4, measured), "
                              "not_assayed_workbook_link_kept (two unmeasured Trip 4 rows) or as_recorded_in_workbook."),
    "specimen_link_evidence": r("string", "Identifier of the laboratory confirmation used for the specimen link.",
                                "blank: link as recorded in the workbook"),
}

OUTCOMES = {
    "trip": r("integer", "Sampling campaign, 1 to 5."),
    "sample_id": r("string", "Specimen identifier of the specimen catalogue (evidence/release/sample_ledger.tsv)."),
    "site": r("string", "Source site code of the catalogue (Control for laboratory controls)."),
    "record_type": r("string", "soil, plant or laboratory_control."),
    "is_control": r("boolean", "Laboratory control row of the catalogue."),
    "campaign_role": r("string", "core_sites_1_60, trip1_only_nonrevisited or laboratory_control."),
    "primary_site_soil": r("boolean", "Soil specimen of one of the 60 primary sites (the 2,232 specimens of the "
                           "manuscript coverage tables)."),
    "compartment_code": r("string", "S, D or PR (" + VOCAB + ").", "blank: plant or control"),
    "compartment_label": r("string", "surface, shallow subsurface or root-adjacent.", "blank: plant or control"),
    "legacy_mastersheet_amplicon_flag": r("boolean", "Historical master-sheet flag that 16S sequencing was "
                                          "planned or recorded (catalogue column amplicon_flag); not the final outcome."),
    "legacy_mastersheet_wgs_flag": r("boolean", "Historical master-sheet flag that shotgun sequencing was "
                                     "planned or recorded (catalogue column wgs_flag); not the final outcome."),
    "has_any_amplicon_profile": r("boolean", "At least one biological profile of this specimen (or of a "
                                  "reprocessed aliquot) in the canonical feature table of 1,271 profiles."),
    "amplicon_profile_count": r("integer", "Number of canonical profiles of the specimen, aliquots included."),
    "amplicon_profile_reads_max": r("integer", "Reads of the specimen's largest canonical profile.",
                                    "blank: no profile", "reads"),
    "has_retained_amplicon_profile": r("boolean", "Specimen in the 1,186-specimen amplicon cohort "
                                       "(metadata/cohorts/source/included_samples_1186.tsv)."),
    "has_shotgun_library": r("boolean", "Specimen in the 551-library shotgun accounting "
                             "(metadata/cohorts/shotgun_cohort_accounting.tsv)."),
    "in_546_core_transect": r("boolean", "Shotgun library in the 546 core-transect set."),
    "has_accepted_ph": r("boolean", "Admitted pH value on this physical tube (metadata/ph/, EQ-PH-SHARED-v1.0.1)."),
    "has_lab_xrf": r("boolean", "Laboratory XRF record for this tube (metadata/geochemistry/xrf_lab_table_trips1-4.tsv "
                     "or xrf_lab_table_filtered.tsv)."),
    "lab_extract_status": r("string", "DNA extract in the laboratory records: yes; yes (inferred from 16S library); "
                            "yes (inferred from 16S profile); not_extracted; depleted_or_not_found; not_recorded.",
                            "blank: not a primary-site soil specimen"),
    "lab_16S_pcr_status": r("string", "16S PCR in the laboratory records: band, no_band, not_sequenced.",
                            "blank: no PCR record or not a primary-site soil specimen"),
    "lab_16S_library_sequenced": r("boolean", "Trips 1-3 laboratory book records the 16S library as Sequenced.",
                                   "blank: Trips 4-5 or not a primary-site soil specimen"),
    "amplicon_workflow_exit": r("string", "Step at which the specimen left the 16S workflow: not_extracted, "
                                "no_material, no_record, extracted_no_PCR_band, PCR_band_no_profile, "
                                "extracted_not_processed, profile_below_1000_reads, retained_profile.",
                                "blank: not a primary-site soil specimen"),
    "amplicon_workflow_exit_table_column": r("string", "Column of the manuscript 16S workflow-outcome table: "
                                             "No extract, No PCR product, No profile, Below 1,000 reads, Retained profile.",
                                             "blank: not a primary-site soil specimen"),
}

VOCAB_ROWS = {
    "code": r("string", "Compartment code used in specimen identifiers: S, D, PR."),
    "recommended_label": r("string", "Label to use in new tables and text: surface, shallow subsurface, root-adjacent."),
    "graph_class_iri": r("string", "Class of the knowledge graph for specimens of the compartment."),
    "graph_class_label": r("string", "rdfs:label of that class."),
    "identifier_letter": r("string", "Letters that encode the compartment in specimen identifiers."),
    "synonym": r("string", "A compartment term found in a released table."),
    "occurrences": r("integer", "Number of file-column pairs in which the synonym occurs."),
    "files_and_columns": r("string", "Semicolon-separated path:column list where the synonym occurs."),
}

LAB_ROWS = {
    "specimen_id": r("string", "Specimen identifier (Trip 4 rows: S prefix added to the workbook name)."),
    "trip": r("integer", "Sampling campaign, 1 to 5."),
    "record_order": r("integer", "Order in which the records were read."),
    "source_workbook": r("string", "Laboratory workbook file name."),
    "source_sheet": r("string", "Sheet of the workbook."),
    "source_row": r("integer", "Spreadsheet row number."),
    "dna_status_raw": r("string", "DNA-extraction status cell as written.", "blank: empty cell"),
    "amplicon_status_raw": r("string", "16S PCR or library status cell as written.", "blank: empty cell"),
    "amplicon_status_column": r("string", "Workbook column of amplicon_status_raw."),
}

COVERAGE = {
    "trip": r("string", "Campaign 1-5 or All."),
    "compartment": r("string", "Surface, Shallow subsurface, Root-adjacent or All."),
    "collected": r("integer", "Primary-site soil specimens collected.", unit="specimens"),
    "profile_specimens": r("integer", "Specimens with a retained 16S profile.", unit="specimens"),
    "profile_pct": r("integer", "profile_specimens as percent of collected, rounded.", unit="percent"),
    "shotgun_specimens": r("integer", "Specimens with a shotgun library.", unit="specimens"),
    "shotgun_pct": r("integer", "shotgun_specimens as percent of collected, rounded.", unit="percent"),
}
MISSINGNESS = {
    "trip": r("string", "Campaign 1-5 or All."),
    "Collected": r("integer", "Primary-site soil specimens collected.", unit="specimens"),
    "No extract": r("integer", "Not extracted, no soil left or no extraction record.", unit="specimens"),
    "No PCR product": r("integer", "Extract without a band after the first PCR.", unit="specimens"),
    "No profile": r("integer", "Extract without a recorded PCR failure and without a canonical profile.",
                    unit="specimens"),
    "Below 1,000 reads": r("integer", "Canonical profile below 1,000 reads.", unit="specimens"),
    "Retained profile": r("integer", "Specimen in the 1,186 cohort.", unit="specimens"),
    "no_profile_with_sequenced_library_record": r("integer", "Of No profile: Trips 1-3 laboratory book records a "
                                                  "sequenced 16S library.", unit="specimens"),
}
XWALK = {
    "genome": r("string", "Representative genome identifier."),
    "pyrodigal_genes": r("integer", "Pyrodigal genes of the genome (EQ-PROT-PYRODIGAL-REP-v1.0.0).", unit="genes"),
    "bakta_cds": r("integer", "Bakta coding sequences of the genome (EQ-PROT-BAKTA-v1.0.0).", unit="genes"),
    "bakta_cds_matched": r("integer", "Bakta coding sequences matched to a Pyrodigal gene.", unit="genes"),
    "eggnog_records": r("integer", "eggNOG-mapper records of the genome.", unit="records"),
}
LEDGER_UPDATES = {
    "amplicon_flag": "Historical master-sheet flag that 16S sequencing was planned or recorded during the "
                     "laboratory work (1,009 of the 2,232 primary-site soil specimens); not the final outcome. "
                     "Final outcomes: metadata/samples/specimen_assay_outcomes.tsv.",
    "wgs_flag": "Historical master-sheet flag that shotgun sequencing was planned or recorded (143 of the 2,232 "
                "primary-site soil specimens); not the final outcome (547 shotgun libraries). Final outcomes: "
                "metadata/samples/specimen_assay_outcomes.tsv.",
    "compartment": "Compartment as written in the master sheet (Surface, Deep, Rhizosphere, plant); see " + VOCAB + ".",
}


def read() -> list[dict[str, str]]:
    with DICT.open(encoding="utf-8", newline="") as h:
        return list(csv.DictReader(h, delimiter="\t"))


def block(path: str, spec: dict[str, dict[str, str]], columns: list[str], old: dict[str, dict]) -> list[dict]:
    out = []
    for c in sorted(columns):
        if c in spec:
            out.append({"path": path, "field_or_pattern": c, **spec[c]})
        elif c in old:
            out.append(old[c])
        else:
            raise SystemExit(f"no dictionary entry for {path}:{c}")
    return out


def header(path: str) -> list[str]:
    with (ROOT / path).open(encoding="utf-8") as h:
        return h.readline().rstrip("\n").split("\t")


def main() -> None:
    rows = read()
    blocks: dict[str, list[dict]] = {}
    for p in ("metadata/ph/ph_accepted_measurements.tsv", "metadata/ph/ph_observation_audit.tsv"):
        old = {x["field_or_pattern"]: x for x in rows if x["path"] == p}
        spec = dict(PH_NEW)
        if p.endswith("audit.tsv"):
            spec["specimen_link_status"] = PH_NEW["specimen_link_status"]
        blocks[p] = block(p, spec, header(p), old)
    for p, spec in (("metadata/samples/specimen_assay_outcomes.tsv", OUTCOMES),
                    (VOCAB, VOCAB_ROWS),
                    ("metadata/samples/laboratory_records/amplicon_laboratory_status.tsv", LAB_ROWS),
                    ("paper/updated_tables/assay_coverage_table.tsv", COVERAGE),
                    ("paper/updated_tables/missingness_table.tsv", MISSINGNESS),
                    ("metadata/cohorts/source/protein_crosswalk/crosswalk_by_genome.tsv", XWALK)):
        blocks[p] = block(p, spec, header(p), {})

    for x in rows:
        if x["path"] == "evidence/release/sample_ledger.tsv" and x["field_or_pattern"] in LEDGER_UPDATES:
            x["description"] = LEDGER_UPDATES[x["field_or_pattern"]]

    out, placed = [], set()
    for x in rows:
        p = x["path"]
        if p.startswith("metadata/metagenome/canonical/"):
            continue  # regenerated below, as prepare_mag_metadata.register() does
        if p in blocks:
            if p not in placed:
                out.extend(blocks[p])
                placed.add(p)
            continue
        out.append(x)
    for p in sorted(set(blocks) - placed):  # new paths: insert at sorted position among sorted rows
        idx = next((i for i, x in enumerate(out) if x["path"] > p), len(out))
        out[idx:idx] = blocks[p]

    spec = importlib.util.spec_from_file_location("pmm", ROOT / "scripts/release/prepare_mag_metadata.py")
    pmm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pmm)
    for path in sorted((ROOT / pmm.DEST).glob("*.tsv")):
        for field in header(str(path.relative_to(ROOT))):
            dtype, unit, desc = pmm.FIELDS[field]
            out.append({"path": str(path.relative_to(ROOT)), "field_or_pattern": field, "data_type": dtype,
                        "unit": unit, "missing_convention": pmm.MISSING.get(field, NB), "description": desc})

    with DICT.open("w", encoding="utf-8", newline="") as h:
        w = csv.DictWriter(h, fieldnames=COLS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print(f"{len(rows)} -> {len(out)} dictionary rows")


if __name__ == "__main__":
    main()
