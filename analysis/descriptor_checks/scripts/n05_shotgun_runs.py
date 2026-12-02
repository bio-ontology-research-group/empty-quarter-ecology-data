"""Item 5: shotgun runs by campaign x flow cell x library kit x instrument; visits and groups of the
546 core libraries; compartments."""
import pandas as pd

from common import read_tsv, write_part, write_tsv, COMP_FROM_SHEET

SRC = ["evidence/mag-catalogue-20261024/source/ena_deposit/wgs_runs.tsv",
       "metadata/cohorts/shotgun_cohort_accounting.tsv",
       "metadata/metagenome/canonical/library_metadata.tsv"]


def main():
    w = read_tsv(SRC[0])
    c = read_tsv(SRC[1])
    lm = read_tsv(SRC[2])
    w["kit"] = w.library_kit.str.split(" ").str[0]
    w["campaign"] = w.trip.str.replace("trip", "").astype(int)
    tab = w.groupby(["campaign", "flowcell", "instrument_model", "kit"]).agg(
        runs=("sample_id", "size"), libraries=("sample_id", "nunique")).reset_index()
    write_tsv(tab, "shotgun_runs_by_campaign_flowcell_kit.tsv")
    E = {}
    E["runs"] = {"runs": len(w), "libraries": w.sample_id.nunique(),
                 "libraries_with_two_runs": int((w.sample_id.value_counts() > 1).sum()),
                 "by_instrument": w.instrument_model.value_counts().to_dict(),
                 "by_kit": w.kit.value_counts().to_dict(),
                 "runs_by_flowcell": w.flowcell.value_counts().to_dict(),
                 "libraries_by_flowcell": w.groupby("flowcell").sample_id.nunique().to_dict(),
                 "campaigns_by_flowcell": w.groupby("flowcell").campaign.apply(lambda s: sorted(set(s))).to_dict(),
                 "nebnext_campaigns": sorted(set(w[w.kit == "NEBNext"].campaign)),
                 "nebnext_by_campaign": w[w.kit == "NEBNext"].campaign.value_counts().to_dict(),
                 "libraries_by_campaign": w.groupby("campaign").sample_id.nunique().to_dict()}
    E["libraries_on_both_instruments"] = sorted(
        w.groupby("sample_id").instrument_model.nunique().loc[lambda s: s > 1].index)
    assert set(w.sample_id) == set(c["sample"]) == set(lm["sample"])
    core = c[c.in_546_core_transect == 1]
    E["core_546"] = {
        "libraries": len(core), "sites": core.site.nunique(),
        "site_campaign_visits": len(core.drop_duplicates(["site", "trip"])),
        "site_campaign_compartment_groups": len(core.drop_duplicates(["site", "trip", "compartment_canonical"])),
        "compartments": core.compartment_canonical.map(COMP_FROM_SHEET).value_counts().to_dict(),
        "libraries_per_group": core.groupby(["site", "trip", "compartment_canonical"]).size().value_counts().to_dict()}
    E["all_551"] = {"libraries": len(c), "compartments": c.compartment_canonical.map(COMP_FROM_SHEET).value_counts().to_dict(),
                    "site_campaign_visits": len(c.drop_duplicates(["site", "trip"])),
                    "site_codes": c.site.nunique(),
                    "by_campaign": c.trip.value_counts().sort_index().to_dict()}
    prim = c[c.site <= 60]
    E["primary_site_547"] = {"libraries": len(prim),
                             "compartments": prim.compartment_canonical.map(COMP_FROM_SHEET).value_counts().to_dict()}
    write_part("n05_shotgun_runs", E, SRC)


if __name__ == "__main__":
    main()
