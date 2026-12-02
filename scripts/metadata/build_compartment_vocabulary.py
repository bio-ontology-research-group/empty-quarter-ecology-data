#!/usr/bin/env python3
"""Inventory the soil-compartment names used in released tables and write one vocabulary.

Scans every .tsv/.csv under metadata/, evidence/ and paper/ (raw instrument
exports under metadata/xrf/ are skipped) for columns named like a compartment
(compartment*, *_compartment, SoilType, Type), collects the distinct values
that denote one of the three soil compartments, and writes
metadata/samples/compartment_vocabulary.tsv: one row per (compartment, synonym)
with the files and columns where the synonym occurs. Columns of historical,
checksummed evidence keep their values; this table maps them.

Usage (repository root): python scripts/metadata/build_compartment_vocabulary.py
Stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COLUMN_RE = re.compile(r"(?i)^(compartment\w*|\w*_compartment|soiltype|type)$")
SKIP = ("metadata/xrf/", "metadata/geochemistry/xrf/", "metadata/samples/laboratory_records/")
CANON = {
    "S": {"recommended_label": "surface", "graph_class_iri": "https://rubalkhali.science/kb/RAK_0000020",
          "graph_class_label": "surface soil sample", "identifier_letter": "S"},
    "D": {"recommended_label": "shallow subsurface", "graph_class_iri": "https://rubalkhali.science/kb/RAK_0000021",
          "graph_class_label": "deep soil sample", "identifier_letter": "D"},
    "PR": {"recommended_label": "root-adjacent", "graph_class_iri": "https://rubalkhali.science/kb/RAK_0000022",
           "graph_class_label": "rhizosphere sample", "identifier_letter": "PR (P in a few source rows)"},
}
# normalised value -> code
SYN = {
    "surface": "S", "s": "S", "surface soil": "S",
    "deep": "D", "d": "D", "subsurface": "D", "shallow subsurface": "D", "shallow_subsurface": "D",
    "deep soil": "D",
    "rhizosphere": "PR", "rootadjacent": "PR", "root-adjacent": "PR", "root adjacent": "PR",
    "root_adjacent": "PR", "pr": "PR", "p": "PR", "rhizosphere soil": "PR",
}


def norm(v: str) -> str:
    return v.strip().lower()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    root = a.root
    output = a.output or root / "metadata/samples/compartment_vocabulary.tsv"
    csv.field_size_limit(sys.maxsize)
    found: dict[tuple[str, str], set[str]] = defaultdict(set)
    unmapped: dict[str, set[str]] = defaultdict(set)
    for path in sorted(list((root / "metadata").rglob("*")) + list((root / "evidence").rglob("*"))
                       + list((root / "paper").rglob("*"))):
        rel = path.relative_to(root).as_posix()
        if path.suffix not in (".tsv", ".csv") or not path.is_file() or rel.startswith(SKIP):
            continue
        if rel == output.relative_to(root).as_posix():
            continue
        delim = "\t" if path.suffix == ".tsv" else ","
        try:
            with path.open(encoding="utf-8", newline="") as h:
                reader = csv.DictReader(h, delimiter=delim)
                cols = [c for c in (reader.fieldnames or []) if c and COLUMN_RE.match(c)]
                if not cols:
                    continue
                for row in reader:
                    for c in cols:
                        v = (row.get(c) or "").strip()
                        if not v:
                            continue
                        code = SYN.get(norm(v))
                        if code:
                            found[(code, v)].add(f"{rel}:{c}")
                        elif len(unmapped[f"{rel}:{c}"]) < 10:
                            unmapped[f"{rel}:{c}"].add(v)
        except (UnicodeDecodeError, csv.Error):
            continue
    out = []
    for (code, value), where in sorted(found.items()):
        row = {"code": code, **CANON[code], "synonym": value, "occurrences": len(where),
               "files_and_columns": ";".join(sorted(where))}
        out.append(row)
    cols = ["code", "recommended_label", "graph_class_iri", "graph_class_label", "identifier_letter",
            "synonym", "occurrences", "files_and_columns"]
    with output.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=cols, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    summary = {"synonyms": {f"{r['code']}:{r['synonym']}": r["occurrences"] for r in out},
               "columns_with_other_values": {k: sorted(v) for k, v in unmapped.items()}}
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
