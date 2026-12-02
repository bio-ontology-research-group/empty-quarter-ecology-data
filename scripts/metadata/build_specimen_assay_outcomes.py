#!/usr/bin/env python3
"""Per-specimen final assay outcomes for every record of the specimen catalogue.

evidence/release/sample_ledger.tsv is an input of knowledge graph v3.0.1 and is
not changed. Its amplicon_flag and wgs_flag columns are the master-sheet flags
recorded during the laboratory work ("16S Sequencing" / "WGS Sequencing"); they
are not the final outcomes. This script writes
metadata/samples/specimen_assay_outcomes.tsv, one row per catalogue record,
with the historical flags under explicit names and the final outcomes:

  has_any_amplicon_profile       specimen has >=1 biological profile in the
                                 canonical feature table (1,247 biological profiles)
  has_retained_amplicon_profile  specimen is in the 1,186-specimen cohort
  has_shotgun_library            specimen is in the 551-library shotgun accounting
  in_546_core_transect           shotgun library in the 546 core set
  has_accepted_ph                admitted pH value on this physical tube
                                 (EQ-PH-SHARED-v1.0.1 specimen links)
  has_lab_xrf                    laboratory XRF record for this tube
  amplicon_workflow_exit         step at which a primary-site soil specimen
                                 left the 16S workflow (laboratory records)

Usage (repository root): python scripts/metadata/build_specimen_assay_outcomes.py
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
SPEC = re.compile(r"^(T|F|S|V)?(\d+)(PR|S|D)r(\d)$")
TRIP = {"": 1, "T": 2, "F": 3, "S": 4, "V": 5}
LABEL = {"S": "surface", "D": "shallow subsurface", "PR": "root-adjacent"}

# exit step -> manuscript column (Table tab:missingness)
EXIT_COLUMN = {
    "not_extracted": "No extract", "no_material": "No extract", "no_record": "No extract",
    "extracted_no_PCR_band": "No PCR product",
    "PCR_band_no_profile": "No profile", "extracted_not_processed": "No profile",
    "profile_below_1000_reads": "Below 1,000 reads", "retained_profile": "Retained profile",
}

COLUMNS = [
    "trip", "sample_id", "site", "record_type", "is_control", "campaign_role", "primary_site_soil",
    "compartment_code", "compartment_label",
    "legacy_mastersheet_amplicon_flag", "legacy_mastersheet_wgs_flag",
    "has_any_amplicon_profile", "amplicon_profile_count", "amplicon_profile_reads_max",
    "has_retained_amplicon_profile",
    "has_shotgun_library", "in_546_core_transect",
    "has_accepted_ph", "has_lab_xrf",
    "lab_extract_status", "lab_16S_pcr_status", "lab_16S_library_sequenced",
    "amplicon_workflow_exit", "amplicon_workflow_exit_table_column",
]


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as h:
        return list(csv.DictReader(h, delimiter="\t"))


def strip_profile(name: str) -> str:
    return re.sub(r"(O|T|R|RE)$", "", re.sub(r"^e\d+_", "", name))


def lab_status(records: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """Replicates build_missingness.py of 24 Nov 2026: last record per specimen wins."""
    out: dict[str, dict[str, str]] = {}
    for r in sorted(records, key=lambda x: int(x["record_order"])):
        sid, sheet = r["specimen_id"], r["source_sheet"]
        dna, lib = r["dna_status_raw"], r["amplicon_status_raw"]
        st = out.setdefault(sid, {"extract": "", "pcr": "", "sequenced": "False"})
        if sheet in ("Trip1", "Trip2", "Trip3"):
            st["extract"] = ("yes" if dna in ("Measured", "Done") else
                             "depleted_or_not_found" if dna in ("Depleted", "NOT FOUND") else
                             "not_recorded" if dna in ("", "Not started") else dna)
            st["pcr"] = "no_band" if lib in ("No band", "Indexing Failed") else ("band" if lib else "")
            st["sequenced"] = str(lib == "Sequenced")
            if lib in ("Gel done", "Sequenced", "Indexed", "Library done") and st["extract"] != "yes":
                st["extract"] = "yes (inferred from 16S library)"
        elif sheet == "Sheet12":
            st["extract"] = "yes" if dna == "Measured" else ""
            st["pcr"] = "band" if lib == "True" else ("not_sequenced" if dna == "Measured" else "")
        elif sheet == "All Samples":
            st["extract"] = "yes" if dna in ("Measured", "Extracted") else ""
            st["pcr"] = "no_band" if lib == "Failed" else ("band" if lib.startswith("Passed") else "")
        else:
            raise ValueError(sheet)
    return out


def exit_step(sid: str, retained: bool, has_profile: bool, extract: str, pcr: str) -> str:
    if retained:
        return "retained_profile"
    if has_profile:
        return "profile_below_1000_reads"
    if extract == "not_extracted":
        return "not_extracted"
    if extract == "depleted_or_not_found":
        return "no_material"
    if pcr == "no_band":
        return "extracted_no_PCR_band"
    if extract.startswith("yes") and pcr == "band":
        return "PCR_band_no_profile"
    if extract.startswith("yes") and pcr in ("not_sequenced", ""):
        return "extracted_not_processed"
    return "no_record"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    root = a.root
    output = a.output or root / "metadata/samples/specimen_assay_outcomes.tsv"

    ledger = rows(root / "evidence/release/sample_ledger.tsv")
    prof = [r for r in rows(root / "evidence/contaminant-screen/removal_fraction_by_sample.tsv")
            if r["role"] == "biological"]
    pcount, preads = Counter(), defaultdict(int)
    for r in prof:
        s = strip_profile(r["profile"])
        pcount[s] += 1
        preads[s] = max(preads[s], int(r["total_reads"]))
    cohort = {strip_profile(r["library_id"]) for r in
              rows(root / "metadata/cohorts/source/included_samples_1186.tsv")}
    shot = {r["sample"]: r for r in rows(root / "metadata/cohorts/shotgun_cohort_accounting.tsv")}
    ph = Counter(r["sample_id"] for r in rows(root / "metadata/ph/ph_accepted_measurements.tsv")
                 if r["disposition"] == "ADMITTED_MEASUREMENT")
    xrf = set()
    for name in ("xrf_lab_table_trips1-4.tsv", "xrf_lab_table_filtered.tsv"):
        xrf |= {r["SampleID"].strip() for r in rows(root / "metadata/geochemistry" / name)}
    lab = lab_status(rows(root / "metadata/samples/laboratory_records/amplicon_laboratory_status.tsv"))

    out = []
    for r in ledger:
        sid = r["sample_id"].strip()
        m = SPEC.match(sid)
        trip = int(r["trip"].replace("Trip", ""))
        is_control = r["is_control"] == "True"
        rtype = "laboratory_control" if is_control else ("plant" if r["source"] == "plants.tsv" else "soil")
        primary = (rtype == "soil" and m is not None and int(m.group(2)) <= 60
                   and r["campaign_role"] == "core_sites_1_60")
        code = m.group(3) if (m and rtype == "soil") else ""
        row = {
            "trip": trip, "sample_id": sid, "site": r["site"], "record_type": rtype,
            "is_control": r["is_control"], "campaign_role": r["campaign_role"],
            "primary_site_soil": str(primary), "compartment_code": code,
            "compartment_label": LABEL.get(code, ""),
            "legacy_mastersheet_amplicon_flag": r["amplicon_flag"],
            "legacy_mastersheet_wgs_flag": r["wgs_flag"],
            "has_any_amplicon_profile": "False", "amplicon_profile_count": 0,
            "amplicon_profile_reads_max": "", "has_retained_amplicon_profile": "False",
            "has_shotgun_library": "False", "in_546_core_transect": "False",
            "has_accepted_ph": "False", "has_lab_xrf": "False",
            "lab_extract_status": "", "lab_16S_pcr_status": "", "lab_16S_library_sequenced": "",
            "amplicon_workflow_exit": "", "amplicon_workflow_exit_table_column": "",
        }
        if rtype == "soil":
            n = pcount.get(sid, 0)
            row.update(has_any_amplicon_profile=str(n > 0), amplicon_profile_count=n,
                       amplicon_profile_reads_max=preads[sid] if n else "",
                       has_retained_amplicon_profile=str(sid in cohort),
                       has_shotgun_library=str(sid in shot),
                       in_546_core_transect=str(sid in shot and shot[sid]["in_546_core_transect"] == "1"),
                       has_accepted_ph=str(ph.get(sid, 0) > 0), has_lab_xrf=str(sid in xrf))
        if primary:
            st = lab.get(sid, {"extract": "", "pcr": "", "sequenced": "False"})
            extract = st["extract"]
            if not extract:
                extract = "not_extracted" if trip in (4, 5) else "not_recorded"
            step = exit_step(sid, sid in cohort, n > 0, extract, st["pcr"])
            if n > 0 and not extract.startswith("yes"):
                extract = "yes (inferred from 16S profile)"
            row.update(lab_extract_status=extract, lab_16S_pcr_status=st["pcr"],
                       lab_16S_library_sequenced=st["sequenced"] if trip in (1, 2, 3) else "",
                       amplicon_workflow_exit=step, amplicon_workflow_exit_table_column=EXIT_COLUMN[step])
        out.append(row)

    with output.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(out)

    prim = [r for r in out if r["primary_site_soil"] == "True"]
    t = lambda rs, c: sum(r[c] == "True" for r in rs)  # noqa: E731
    summary = {
        "records": len(out), "primary_site_soil": len(prim),
        "primary_legacy_amplicon_flag": t(prim, "legacy_mastersheet_amplicon_flag"),
        "primary_legacy_wgs_flag": t(prim, "legacy_mastersheet_wgs_flag"),
        "primary_has_any_amplicon_profile": t(prim, "has_any_amplicon_profile"),
        "primary_has_retained_amplicon_profile": t(prim, "has_retained_amplicon_profile"),
        "primary_has_shotgun_library": t(prim, "has_shotgun_library"),
        "primary_in_546_core": t(prim, "in_546_core_transect"),
        "primary_has_accepted_ph": t(prim, "has_accepted_ph"),
        "primary_has_lab_xrf": t(prim, "has_lab_xrf"),
        "all_soil_has_any_amplicon_profile": t(out, "has_any_amplicon_profile"),
        "all_soil_has_retained_amplicon_profile": t(out, "has_retained_amplicon_profile"),
        "all_soil_has_shotgun_library": t(out, "has_shotgun_library"),
        "all_soil_has_accepted_ph": t(out, "has_accepted_ph"),
        "all_soil_has_lab_xrf": t(out, "has_lab_xrf"),
        "accepted_ph_values_without_catalogue_record": sum(ph.values()) - sum(
            ph.get(r["sample_id"], 0) for r in out if r["record_type"] == "soil"),
        "exit_steps": dict(Counter(r["amplicon_workflow_exit"] for r in prim)),
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
