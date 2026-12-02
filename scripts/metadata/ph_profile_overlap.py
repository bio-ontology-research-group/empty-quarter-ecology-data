#!/usr/bin/env python3
"""Count how released pH values overlap with amplicon profiles and shotgun libraries.

Specimen key = (campaign, site, compartment code, field replicate).
"Before" uses the workbook identifier (workbook_sample_id, the link released
until EQ-PH-SHARED-v1.0.0); "after" uses the confirmed physical specimen
(sample_id, EQ-PH-SHARED-v1.0.1).

Reports, per campaign:
  (a) pH values on a specimen with a retained amplicon profile (1,186 cohort),
      before and after the Trip 4 correction;
  (b) specimens with retained amplicon profile + shotgun library + pH on the same tube;
  (c) pH values and retained profiles per compartment (to see whether pH was
      measured only where a profile exists).

Usage (repository root):  python scripts/metadata/ph_profile_overlap.py [--json out.json]
Stdlib only.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_RE = re.compile(r"^(?P<prefix>[TFSV])?(?P<site>\d+)(?P<comp>PR|P|D|S)r(?P<rep>\d+)$")
PREFIX_TRIP = {"": 1, "T": 2, "F": 3, "S": 4, "V": 5}
COMP_CODE = {"S": "S", "D": "D", "P": "PR", "PR": "PR",
             "Surface": "S", "Deep": "D", "Rhizosphere": "PR"}


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def key_from_sample(trip: int, sample_id: str) -> tuple[int, int, str, int]:
    m = SAMPLE_RE.fullmatch(sample_id.strip())
    if m is None:
        raise ValueError(sample_id)
    if PREFIX_TRIP[m.group("prefix") or ""] != trip:
        raise ValueError(f"prefix/trip mismatch {trip} {sample_id}")
    return trip, int(m.group("site")), COMP_CODE[m.group("comp")], int(m.group("rep"))


def key_from_specimen(spec: str) -> tuple[int, int, str, int]:
    trip, site, comp, rep = spec.split("_")
    return int(trip), int(site), COMP_CODE[comp], int(rep)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    root = args.root

    ph = rows(root / "metadata/ph/ph_accepted_measurements.tsv")
    profiles = rows(root / "metadata/cohorts/source/included_samples_1186.tsv")
    shotgun = rows(root / "metadata/cohorts/shotgun_cohort_accounting.tsv")

    profiled = {key_from_specimen(r["specimen"]) for r in profiles}
    profile_count = Counter((k[0], k[2]) for k in profiled)
    shot_all = {key_from_sample(int(r["trip"]), r["sample"]) for r in shotgun}
    shot_core = {key_from_sample(int(r["trip"]), r["sample"]) for r in shotgun
                 if r["in_546_core_transect"] == "1"}

    before = [key_from_sample(int(r["trip"]), r["workbook_sample_id"]) for r in ph]
    after = [key_from_sample(int(r["trip"]), r["sample_id"]) for r in ph]

    res: dict = {"ph_values": len(ph), "retained_profiles": len(profiles),
                 "retained_profile_specimens": len(profiled),
                 "shotgun_libraries": len(shot_all), "shotgun_core_546": len(shot_core)}
    per = defaultdict(dict)
    for trip in range(1, 6):
        b = [k for k in before if k[0] == trip]
        a = [k for k in after if k[0] == trip]
        per[trip] = {
            "ph_values": len(a),
            "ph_on_profiled_specimen_before": sum(k in profiled for k in b),
            "ph_on_profiled_specimen_after": sum(k in profiled for k in a),
            "profile_ph_shotgun_same_tube_after": len({k for k in a if k in profiled and k in shot_all}),
            "profile_ph_shotgun_same_tube_before": len({k for k in b if k in profiled and k in shot_all}),
            "profile_ph_core546_same_tube_after": len({k for k in a if k in profiled and k in shot_core}),
        }
        comps = {}
        for code in ("S", "D", "PR"):
            comps[code] = {
                "ph_values": sum(k[2] == code for k in a),
                "retained_profiles": profile_count[(trip, code)],
                "ph_on_profiled_specimen_after": sum(k[2] == code and k in profiled for k in a),
            }
        per[trip]["by_compartment"] = comps
    res["per_campaign"] = per
    tot = lambda f: sum(v[f] for v in per.values())  # noqa: E731
    res["totals"] = {f: tot(f) for f in ("ph_on_profiled_specimen_before", "ph_on_profiled_specimen_after",
                                         "profile_ph_shotgun_same_tube_before",
                                         "profile_ph_shotgun_same_tube_after",
                                         "profile_ph_core546_same_tube_after")}
    # pH specimens (after) with a shotgun library at all
    res["totals"]["ph_shotgun_same_tube_after"] = len({k for k in after if k in shot_all})
    res["totals"]["ph_shotgun_same_tube_before"] = len({k for k in before if k in shot_all})
    text = json.dumps(res, indent=2, sort_keys=True)
    print(text)
    if args.json:
        args.json.write_text(text + "\n")


if __name__ == "__main__":
    main()
