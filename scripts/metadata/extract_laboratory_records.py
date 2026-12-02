#!/usr/bin/env python3
"""Extract the per-specimen DNA-extraction and 16S-PCR status from the laboratory workbooks.

The laboratory workbooks are not part of the repository. This script copies
only the two status cells per specimen row (no names, dates of people,
concentrations or free-text notes) into
metadata/samples/laboratory_records/amplicon_laboratory_status.tsv, which
scripts/metadata/build_specimen_assay_outcomes.py reads.

Sources (as used for the manuscript tables on 23-24 Nov 2026):
  --labbook     EmptyQuarterSamples_All.xlsx, tabs Trip1, Trip2, Trip3
                ("DNA extraction", "16S library")
  --mastersheet Copy_of_Sample_Mastersheet.xlsx, tab Sheet12 = Trip 4
                ("DNA", "16S Sequencing"); identifiers lack the "S" prefix
  --trip5       EQ_Fifth_trip_Oct2025.xlsx, tab "All Samples"
                ("DNA", "Gel electrophoresis")

Usage: python scripts/metadata/extract_laboratory_records.py \
          --labbook X --mastersheet Y --trip5 Z --output <tsv>
Requires pandas and openpyxl.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

import pandas as pd

SPEC = re.compile(r"^(T|F|S|V)?(\d+)(PR|S|D)r(\d)$")
TRIP = {"": 1, "T": 2, "F": 3, "S": 4, "V": 5}
COLUMNS = ["specimen_id", "trip", "record_order", "source_workbook", "source_sheet", "source_row",
           "dna_status_raw", "amplicon_status_raw", "amplicon_status_column"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--labbook", type=Path, required=True)
    p.add_argument("--mastersheet", type=Path, required=True)
    p.add_argument("--trip5", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()

    # (workbook, sheet, id column, id prefix, dna column, amplicon column)
    plan = [(a.labbook, t, "Sample", "", "DNA extraction", "16S library") for t in ("Trip1", "Trip2", "Trip3")]
    plan.append((a.mastersheet, "Sheet12", "Name", "S", "DNA", "16S Sequencing"))
    plan.append((a.trip5, "All Samples", "Sample", "", "DNA", "Gel electrophoresis"))

    out, order = [], 0
    for book, sheet, idcol, prefix, dnacol, ampcol in plan:
        df = pd.read_excel(book, sheet_name=sheet, dtype=str).fillna("")
        for idx, r in df.iterrows():
            sid = prefix + r[idcol].strip()
            m = SPEC.match(sid)
            if not m:
                continue
            order += 1
            out.append({"specimen_id": sid, "trip": TRIP[m.group(1) or ""], "record_order": order,
                        "source_workbook": book.name, "source_sheet": sheet, "source_row": idx + 2,
                        "dna_status_raw": r[dnacol].strip() if sheet != "All Samples" else r[dnacol],
                        "amplicon_status_raw": r[ampcol].strip() if sheet != "All Samples" else r[ampcol],
                        "amplicon_status_column": ampcol})
    a.output.parent.mkdir(parents=True, exist_ok=True)
    with a.output.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    receipt = {"rows": len(out),
               "sources": {str(b.name): sha256(b) for b in {a.labbook, a.mastersheet, a.trip5}}}
    a.output.with_suffix(".sources.json").write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
