"""Item 6: assay survival of the 2,232 primary-site soil specimens by campaign and compartment, and the
per-site completeness matrix (site x campaign x compartment x assay, replicate counts) for Figure 1.

pH: the Trip 4 specimens are taken from the confirmed specimen reconciliation of EQ-PH-SHARED-v1.0.1
(replicate 2, disposition ADMITTED_MEASUREMENT), so the result does not depend on whether the released
accepted-measurement table already carries the confirmed Trip 4 specimen; the other campaigns come from
metadata/ph/ph_accepted_measurements.tsv. Optional --lab-derived DIR with specimen_assay_outcomes.tsv
(private laboratory-record derivative) adds the laboratory-record DNA extract flag."""
import argparse
from pathlib import Path

import pandas as pd

from common import (read_tsv, write_part, write_tsv, parse_specimen, profile_to_specimen, COMP_ORDER,
                    COMP_FROM_SHEET)

SRC = ["evidence/release/sample_ledger.tsv",
       "metadata/cohorts/source/included_samples_1186.tsv",
       "metadata/cohorts/shotgun_cohort_accounting.tsv",
       "metadata/ph/ph_accepted_measurements.tsv",
       "metadata/samples/ph/versions/EQ-PH-SHARED-v1.0.1/trip4_specimen_reconciliation.tsv",
       "metadata/geochemistry/xrf_lab_table_trips1-4.tsv",
       "metadata/geochemistry/xrf_lab_table_filtered.tsv"]
ASSAYS = ["amplicon", "shotgun", "ph", "xrf_lab"]


def specimen_table(lab_derived: Path | None = None) -> pd.DataFrame:
    led = read_tsv(SRC[0], dtype=str).fillna("")
    led = led[(led.is_control == "False") & (led.campaign_role == "core_sites_1_60") & (led.compartment != "plant")]
    rows = []
    for r in led.itertuples():
        p = parse_specimen(r.sample_id)
        assert p is not None and p[1] <= 60, r.sample_id
        rows.append({"specimen_id": r.sample_id, "campaign": p[0], "site": p[1], "compartment": p[2],
                     "replicate": p[3], "extract_catalogue": r.dna_expected_by_generator == "True"})
    S = pd.DataFrame(rows).drop_duplicates("specimen_id").set_index("specimen_id")
    assert len(S) == 2232
    coh = read_tsv(SRC[1])
    amp = set(coh.library_id.map(profile_to_specimen))
    assert len(amp) == 1186
    S["amplicon"] = S.index.isin(amp)
    sg = read_tsv(SRC[2])
    S["shotgun"] = S.index.isin(set(sg["sample"]))
    ph = read_tsv(SRC[3], dtype=str)
    rec = read_tsv(SRC[4], dtype=str)
    ph_ids = set(ph[ph.trip != "4"].sample_id) | set(
        rec[rec.disposition == "ADMITTED_MEASUREMENT"].confirmed_sample_id)
    S["ph"] = S.index.isin(ph_ids)
    x = set(read_tsv(SRC[5]).SampleID) | set(read_tsv(SRC[6]).SampleID)
    S["xrf_lab"] = S.index.isin(x)
    S.attrs["unmatched"] = {"ph": sorted(ph_ids - set(S.index)), "xrf_lab": sorted(x - set(S.index)),
                            "amplicon": sorted(amp - set(S.index))}
    if lab_derived is not None and (lab_derived / "specimen_assay_outcomes.tsv").exists():
        o = pd.read_csv(lab_derived / "specimen_assay_outcomes.tsv", sep="\t", dtype=str).set_index("specimen_id")
        S["extract_lab_records"] = o.reindex(S.index).extract.fillna("").str.startswith("yes")
    return S


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab-derived", type=Path, default=None)
    a = ap.parse_args(argv)
    S = specimen_table(a.lab_derived)
    S["amplicon_and_shotgun"] = S.amplicon & S.shotgun
    S["amplicon_shotgun_ph"] = S.amplicon_and_shotgun & S.ph
    S["amplicon_shotgun_ph_xrf"] = S.amplicon_shotgun_ph & S.xrf_lab
    cols = ["extract_catalogue"] + (["extract_lab_records"] if "extract_lab_records" in S else []) + \
        ASSAYS + ["amplicon_and_shotgun", "amplicon_shotgun_ph", "amplicon_shotgun_ph_xrf"]
    out = []
    for (c, k), sub in list(S.groupby(["campaign", "compartment"])) + \
            [((c, "All"), sub) for c, sub in S.groupby("campaign")] + \
            [(("All", k), sub) for k, sub in S.groupby("compartment")] + [(("All", "All"), S)]:
        row = {"campaign": c, "compartment": k, "collected": len(sub)}
        row.update({col: int(sub[col].sum()) for col in cols})
        out.append(row)
    t = pd.DataFrame(out)
    t["_o"] = t.compartment.map({k: i for i, k in enumerate(COMP_ORDER + ["All"])})
    t["_c"] = t.campaign.map(lambda v: 9 if v == "All" else int(v))
    t = t.sort_values(["_c", "_o"]).drop(columns=["_o", "_c"])
    write_tsv(t, "assay_survival_by_campaign_compartment.tsv")
    # per-site matrix: count of replicates with each assay
    m = S.groupby(["site", "campaign", "compartment"])[ASSAYS].sum().reset_index()
    m["collected"] = S.groupby(["site", "campaign", "compartment"]).size().values
    write_tsv(m, "assay_completeness_site_campaign_compartment.tsv")
    S.reset_index().to_csv(Path(__file__).resolve().parent.parent / "results" / "assay_flags_per_specimen.tsv",
                           sep="\t", index=False)
    E = {"assay_survival_totals": t[(t.campaign == "All") & (t.compartment == "All")].iloc[0].to_dict(),
         "assay_survival_by_campaign": {str(r["campaign"]): r for r in t[t.compartment == "All"].to_dict("records")},
         "specimens_outside_primary_set": {k: len(v) for k, v in S.attrs["unmatched"].items()},
         "ph_trip4_rule": "Trip 4 pH from trip4_specimen_reconciliation.tsv (confirmed replicate 2, ADMITTED_MEASUREMENT)",
         "site_campaign_compartment_cells": len(m),
         "cells_with_all_four_assays": int(((m[ASSAYS] > 0).all(axis=1)).sum())}
    write_part("n06_assay_survival", E, SRC + (["<external:specimen_assay_outcomes.tsv>"] if "extract_lab_records" in S else []))


if __name__ == "__main__":
    main()
