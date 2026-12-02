#!/usr/bin/env python3
"""Reconcile the portable amplicon samplesheet (deposited runs) with the canonical profile table.

Runs: metadata/amplicon/combined_samplesheet_accessions.tsv (one row per
deposited run). Profiles: evidence/contaminant-screen/removal_fraction_by_sample.tsv
(the 1,271 profiles of the canonical feature table). Names are compared after
removing the eNNNN_ prefix of profile names; reprocessed-aliquot suffixes
(O, T, R, RE) are kept, because they are submitted as their own samples.

Usage (repository root): python scripts/metadata/amplicon_bundle_accounting.py [--json out]
Stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = re.compile(r"^[TFSV]?\d+(PR|S|D)r\d$")
ALIQUOT = re.compile(r"^[TFSV]?\d+(PR|S|D)r\d(O|T|R|RE)$")


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as h:
        return list(csv.DictReader(h, delimiter="\t"))


def kind(name: str) -> str:
    if SPEC.match(name):
        return "specimen"
    if ALIQUOT.match(name):
        return "reprocessed_aliquot"
    return "control"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--json", type=Path)
    a = p.parse_args()
    runs = rows(a.root / "metadata/amplicon/combined_samplesheet_accessions.tsv")
    prof = rows(a.root / "evidence/contaminant-screen/removal_fraction_by_sample.tsv")
    run_names = Counter(r["source_sample_name"] for r in runs)
    prof_names = Counter(re.sub(r"^e\d+_", "", r["profile"]) for r in prof)
    shared = set(run_names) & set(prof_names)
    only_prof = sorted(set(prof_names) - set(run_names))
    only_run = sorted(set(run_names) - set(prof_names))
    res = {
        "runs": len(runs),
        "distinct_run_sample_names": len(run_names),
        "second_library_runs": sum(c - 1 for c in run_names.values()),
        "run_names_by_kind": dict(Counter(kind(n) for n in run_names)),
        "profiles": len(prof),
        "profiles_by_role": dict(Counter(r["role"] for r in prof)),
        "distinct_profile_names": len(prof_names),
        "second_profiles": sum(c - 1 for c in prof_names.values()),
        "profile_names_by_kind": dict(Counter(kind(n) for n in prof_names)),
        "names_shared": len(shared),
        "profile_names_without_run": only_prof,
        "run_names_without_profile": only_run,
        "names_with_two_runs_but_one_profile": sorted(n for n, c in run_names.items()
                                                      if c > 1 and prof_names.get(n, 0) < 2),
        "names_with_two_profiles_but_one_run": sorted(n for n, c in prof_names.items()
                                                      if c > 1 and run_names.get(n, 0) < 2),
    }
    text = json.dumps(res, indent=2)
    print(text)
    if a.json:
        a.json.write_text(text + "\n")


if __name__ == "__main__":
    main()
