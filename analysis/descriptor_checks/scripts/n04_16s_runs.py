"""Item 4: 16S sequencing run by campaign, for the 1,186-specimen cohort and all 1,271 canonical profiles.

Package evidence for the run of each profile: the IBEX ampliseq sample sheets archived with the control
audit (evidence/controls/source_snapshots/): run group (A/B) and the raw-file name (core-lab submission
prefix M-23-/M-25-, index kit, lane). Optional --lab-derived DIR: a folder holding amplicon_fastq_headers.tsv
(first FASTQ header of each raw file on IBEX; private laboratory derivative, not in the repository), which
gives the instrument run and flow cell directly."""
import argparse
import re
from pathlib import Path

import pandas as pd

from common import read_tsv, write_part, write_tsv, rel

SRC = ["evidence/contaminant-screen/removal_fraction_by_sample.tsv",
       "metadata/cohorts/source/included_samples_1186.tsv",
       "evidence/controls/source_snapshots/ibex_20250714_16s_samplesheet.tsv",
       "evidence/controls/source_snapshots/ibex_trip5_16s_samplesheet.tsv"]


def file_class(path: str) -> dict:
    f = path.rsplit("/", 1)[-1]
    m = re.match(r"^M-(\d\d)-", f)
    lane = re.search(r"_L00(\d)_R1", f)
    return {"submission_prefix": f"M-{m.group(1)}" if m else "none",
            "index_kit": "xGen UDI" if "xGen" in f else ("UDP" if "UDP" in f else ("SU" if "_SU0" in f else "other")),
            "lane": f"L{lane.group(1)}" if lane else "?"}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--lab-derived", type=Path, default=None)
    a = ap.parse_args(argv)
    prof = read_tsv(SRC[0])
    coh = read_tsv(SRC[1])
    s14 = read_tsv(SRC[2])
    s5 = read_tsv(SRC[3])
    assert len(prof) == 1271
    sheet = pd.concat([s14.assign(sheet="ibex_20250714", run_group=s14["run"]),
                       s5.assign(sheet="ibex_trip5", run_group="T5")])[["sampleID", "forwardReads", "sheet", "run_group"]]
    sheet = sheet.drop_duplicates("sampleID")
    d = prof.merge(sheet, left_on="profile", right_on="sampleID", how="left")
    fc = d.forwardReads.fillna("").map(file_class).apply(pd.Series)
    d = pd.concat([d, fc], axis=1)
    d["package_run"] = "not in archived sample sheets"
    d.loc[d.run_group.eq("A") & d.submission_prefix.eq("M-25"), "package_run"] = "A: M-25 submission, lane 2"
    d.loc[d.run_group.eq("B") & d.submission_prefix.eq("M-23"), "package_run"] = "B: M-23 submission, lane 1"
    d.loc[d.run_group.eq("B") & d.submission_prefix.eq("none"), "package_run"] = "B: no submission prefix, xGen, lane 1"
    d.loc[d.run_group.eq("T5"), "package_run"] = "Trip 5 sheet: M-25 submission, lane 1"
    sources = list(SRC)
    if a.lab_derived is not None and (a.lab_derived / "amplicon_fastq_headers.tsv").exists():
        h = pd.read_csv(a.lab_derived / "amplicon_fastq_headers.tsv", sep="\t", header=None, names=["path", "header"])
        h["flowcell_run"] = h.header.str.extract(r"^@([^:]+:\d+:[^:]+):(\d)")[0]
        h["lane_hdr"] = h.header.str.extract(r"^@[^:]+:\d+:[^:]+:(\d)")[0]
        d = d.merge(h[["path", "flowcell_run", "lane_hdr"]], left_on="forwardReads", right_on="path", how="left")
        d["flowcell"] = d.flowcell_run.str.split(":").str[-1]
        sources.append("<external:amplicon_fastq_headers.tsv>")
    else:
        d["flowcell"] = "not available (no --lab-derived)"
    # cohort label
    coh["profile"] = coh.library_id
    d = d.merge(coh[["profile", "sequencing_run", "campaign"]].rename(columns={"campaign": "coh_campaign"}),
                on="profile", how="left")
    d["in_1186"] = d.sequencing_run.notna()
    write_tsv(d[["profile", "role", "campaign", "in_1186", "sequencing_run", "run_group", "submission_prefix",
                 "index_kit", "lane", "package_run", "flowcell"]], "amplicon_profile_runs.tsv")
    E = {}
    ct_all = pd.crosstab(d.campaign, d.package_run, margins=True)
    ct_coh = pd.crosstab(d[d.in_1186].campaign, d[d.in_1186].sequencing_run, margins=True)
    ct_coh2 = pd.crosstab(d[d.in_1186].sequencing_run, d[d.in_1186].package_run)
    E["runs_all_1271_by_campaign_package_evidence"] = ct_all.to_dict(orient="index")
    E["runs_1186_by_campaign_cohort_label"] = ct_coh.to_dict(orient="index")
    E["cohort_label_vs_package_run"] = ct_coh2.to_dict(orient="index")
    if "flowcell_run" in d:
        E["flowcell_all_1271_by_campaign"] = pd.crosstab(d.campaign, d.flowcell.fillna("no header"), margins=True).to_dict(orient="index")
        E["flowcell_1186_by_campaign"] = pd.crosstab(d[d.in_1186].campaign, d[d.in_1186].flowcell.fillna("no header"), margins=True).to_dict(orient="index")
        E["flowcell_by_cohort_label"] = pd.crosstab(d[d.in_1186].sequencing_run, d[d.in_1186].flowcell.fillna("no header")).to_dict(orient="index")
        E["flowcell_totals_1271"] = d.flowcell.fillna("no header").value_counts().to_dict()
    unk = d[d.sequencing_run.eq("unknown")]
    E["unknown_label_profiles"] = {
        "n": len(unk), "campaigns": unk.campaign.value_counts().to_dict(),
        "profiles": unk.profile.tolist(),
        "package_run": unk.package_run.value_counts().to_dict(),
        "flowcell": unk.flowcell.value_counts().to_dict(),
        "explanation": ("Profiles named eNNN_ (three digits, no core-lab submission prefix in the raw-file name), "
                        "so the cohort builder could not parse a run label. The archived IBEX sample sheet puts "
                        "them in run group B with the M-23 (2023-24 preparation) Trip 3 files, with the same "
                        "xGen UDI index kit and lane 1."),
    }
    for lab, sub in [("all_1271", d), ("cohort_1186", d[d.in_1186])]:
        E[f"trip3_largest_run_share_{lab}"] = sub[sub.campaign == "Trip3"].package_run.value_counts().to_dict()
    write_part("n04_16s_runs", E, sources)


if __name__ == "__main__":
    main()
