#!/usr/bin/env python3
"""Build the released pH flat tables (metadata/ph/) from EQ-PH-SHARED-v1.0.1.

The released tables were previously the normalized output of the predecessor
EQ-PH-SHARED-v1.0.0, in which 155 of the 156 accepted Trip 4 values point at
field replicate 1. The laboratory confirmation of 10 Sep 2026
(metadata/samples/ph/versions/EQ-PH-SHARED-v1.0.1/confirmation.json) states
that replicate 2 was used for every Trip 4 assay; knowledge graph v3.0.1 loads
the v1.0.1 module that carries this correction.

This script
1. stages a temporary project root that exposes the package files under the
   paths expected by scripts/rdf/generate_ph_dataset.py,
2. runs that generator for EQ-PH-SHARED-v1.0.1 with the Trip 4 specimen
   reconciliation (its Turtle output is byte-identical to the v3.0.1 module,
   which the script checks), and
3. writes the released flat tables, in which sample_id, replicate and
   specimen_iri name the confirmed physical specimen and the workbook_* columns
   keep the identifier exactly as recorded in the workbook.

Values, dispositions and measurement IRIs are unchanged; only specimen links
change. Usage (from the repository root):

    python scripts/metadata/build_ph_release_tables.py \
        --work-dir <scratch dir> --output-dir metadata/ph

Requires rdflib and openpyxl (environment/requirements.lock.txt).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = "EQ-PH-SHARED-v1.0.1"
VERSION_DIR = ROOT / "metadata/samples/ph/versions" / VERSION
KG_MODULE_SHA256 = "4c3af7c30633822e7ce86cedd54247dbaba69a598cc9014cbc2c0cfab8a14811"
EVIDENCE_ID = "EQ-PH-TRIP4-REPLICATE-CONFIRMATION-20260910"

COMPARTMENT_CODE = {"Surface": "S", "Deep": "D", "Rhizosphere": "PR"}
COMPARTMENT_LABEL = {"S": "surface", "D": "shallow subsurface", "PR": "root-adjacent"}

# Column order of the released accepted/audit tables.
HEAD = ["source_sheet", "source_row", "trip", "sample_id", "specimen_iri", "site",
        "compartment", "compartment_code", "compartment_label", "replicate",
        "workbook_sample_id", "workbook_replicate", "workbook_specimen_iri",
        "specimen_link_status", "specimen_link_evidence"]
DROPPED = {"recorded_specimen_iri", "confirmed_specimen_id", "confirmed_replicate",
           "specimen_reconciliation_evidence", "specimen_reconciliation_status"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_tsv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        return list(reader.fieldnames or []), list(reader)


def write_tsv(path: Path, columns: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def stage(work: Path) -> Path:
    """Expose package files under the internal paths the generator reads."""
    stage_root = work / "stage"
    if stage_root.exists():
        shutil.rmtree(stage_root)
    links = {
        "data/release/sample_ledger.tsv": ROOT / "evidence/release/sample_ledger.tsv",
        "data/processed/semantics/ontology/rubalkhali_samples.owl": ROOT / "ontology/rubalkhali_samples.owl",
        "config/ph/ph_measurements.shex": ROOT / "shex/ph_measurements.shex",
    }
    for rel, target in links.items():
        dest = stage_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.symlink(target, dest)
    # The generator resolves the workbook directory, so copy the versions tree.
    shutil.copytree(ROOT / "metadata/samples/ph", stage_root / "data/metadata/samples/ph")
    return stage_root


def run_generator(stage_root: Path, work: Path) -> Path:
    out = work / "generator_output"
    if out.exists():
        shutil.rmtree(out)
    vdir = stage_root / "data/metadata/samples/ph/versions" / VERSION
    cmd = [sys.executable, str(ROOT / "scripts/rdf/generate_ph_dataset.py"),
           "--project-root", str(stage_root),
           "--workbook", str(vdir / "ph_measurements.xlsx"),
           "--output-dir", str(out), "--as-of", "2026-08-03",
           "--dataset-version", VERSION, "--dataset-status", "FROZEN",
           "--dataset-purpose", "shared-manuscripts", "--measurement-campaign-closed",
           "--specimen-reconciliation", str(vdir / "trip4_specimen_reconciliation.tsv")]
    with (work / "generator.log").open("w") as log:
        subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT)
    ttl = out / "kg/rubalkhali_ph_measurements.ttl"
    if sha256(ttl) != KG_MODULE_SHA256:
        raise SystemExit("v1.0.1 Turtle does not match the KG v3.0.1 module checksum")
    return out


def release_row(row: dict[str, str], recon: dict[tuple[str, str], dict[str, str]]) -> dict[str, str]:
    out = {k: v for k, v in row.items() if k not in DROPPED}
    out["workbook_sample_id"] = row["sample_id"]
    out["workbook_replicate"] = row["replicate"]
    out["workbook_specimen_iri"] = row.get("recorded_specimen_iri") or row["specimen_iri"]
    status = row.get("specimen_reconciliation_status", "")
    if row["trip"] == "4":
        item = recon[(row["source_sheet"], row["source_row"])]
        if out["workbook_specimen_iri"] != item["recorded_specimen_iri"]:
            raise SystemExit("workbook link differs from reconciliation: " + row["sample_id"])
        if status == "assay_specimen_confirmed":
            if row["specimen_iri"] != item["confirmed_specimen_iri"]:
                raise SystemExit("generator did not apply reconciliation: " + row["sample_id"])
            out["sample_id"] = row["confirmed_specimen_id"]
            out["replicate"] = row["confirmed_replicate"]
            out["specimen_link_status"] = "confirmed_replicate_2_laboratory_record"
            out["specimen_link_evidence"] = row["specimen_reconciliation_evidence"]
        else:
            out["specimen_link_status"] = "not_assayed_workbook_link_kept"
            out["specimen_link_evidence"] = EVIDENCE_ID
    else:
        out["specimen_link_status"] = "as_recorded_in_workbook"
        out["specimen_link_evidence"] = ""
    code = COMPARTMENT_CODE[row["compartment"]]
    out["compartment_code"] = code
    out["compartment_label"] = COMPARTMENT_LABEL[code]
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--work-dir", type=Path, required=True,
                        help="scratch directory for the staged root and generator output")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "metadata/ph")
    parser.add_argument("--generator-output", type=Path,
                        help="reuse an existing v1.0.1 generator output instead of running it")
    args = parser.parse_args()
    work = args.work_dir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    gen = args.generator_output or run_generator(stage(work), work)
    norm = gen / "normalized"

    _, recon_rows = read_tsv(VERSION_DIR / "trip4_specimen_reconciliation.tsv")
    recon = {(r["source_sheet"], r["source_row"]): r for r in recon_rows}

    summary = {}
    for name in ("ph_observation_audit.tsv", "ph_accepted_measurements.tsv"):
        cols, rows = read_tsv(norm / name)
        released = [release_row(r, recon) for r in rows]
        columns = HEAD + [c for c in cols if c not in DROPPED and c not in HEAD]
        write_tsv(args.output_dir / name, columns, released)
        summary[name] = {
            "rows": len(released),
            "trip4_rows": sum(r["trip"] == "4" for r in released),
            "trip4_link_changed": sum(r["trip"] == "4" and r["specimen_iri"] != r["workbook_specimen_iri"]
                                      for r in released),
        }
    for name in ("ph_entity_registry.tsv", "ph_measurement_sessions.tsv"):
        shutil.copyfile(norm / name, args.output_dir / name)
    summary["dataset_version"] = VERSION
    summary["kg_module_sha256_checked"] = KG_MODULE_SHA256
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
