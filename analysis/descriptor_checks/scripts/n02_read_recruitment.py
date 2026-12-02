"""Item 2: read recruitment by cohort, campaign and compartment; agreement of the two genome-abundance
products (Technical Validation, 'Agreement of the two genome-abundance products').

Local inputs: shotgun_mapping_qc_source.tsv (relative-abundance product, CoverM 0.7.0 mapped %),
evidence/round5-20261124/per_library_recruitment.tsv and per_library_genome_agreement.tsv (per-library
values computed on Shaheen from the bulk Bowtie2 logs and CoverM tables). Optional: the relative-abundance
matrix (--rel-abund-matrix) for the share of abundance by GUNC status."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from common import (read_tsv, write_part, write_tsv, median_iqr, load_relabund, COMP_FROM_SHEET, rel)

SRC = ["metadata/cohorts/source/shotgun_mapping_qc_source.tsv",
       "metadata/cohorts/shotgun_cohort_accounting.tsv",
       "evidence/round5-20261124/per_library_recruitment.tsv",
       "evidence/round5-20261124/per_library_genome_agreement.tsv",
       "metadata/metagenome/canonical/genome_quality_flags.tsv"]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rel-abund-matrix", type=Path, default=None)
    ap.add_argument("--mag-index", type=Path, default=None)
    a = ap.parse_args(argv)

    q = read_tsv(SRC[0])
    c = read_tsv(SRC[1])
    pr = read_tsv(SRC[2])
    ga = read_tsv(SRC[3])
    d = c.merge(q[["sample_id", "mapped_percent"]], left_on="sample", right_on="sample_id", how="left",
                validate="1:1").merge(pr[["sample", "bowtie2_overall_pct", "refined_recruit_pct", "capped",
                                          "cm070_minus_bowtie2", "mapped_percent"]].rename(
        columns={"mapped_percent": "mapped_percent_pr"}), on="sample", how="left", validate="1:1")
    assert len(d) == 551 and d.mapped_percent.notna().all()
    assert np.allclose(d.mapped_percent, d.mapped_percent_pr)
    d["compartment"] = d.compartment_canonical.map(COMP_FROM_SHEET)
    E = {}
    cohorts = {"all_551": d.index == d.index, "nonzero_550": d.in_550_nonzero_mapped == 1,
               "core_546": d.in_546_core_transect == 1, "read_depth_545": d.in_545_read_depth_model == 1,
               "amplicon_matched_442": d.in_442_amplicon_matched == 1}
    for k, sel in cohorts.items():
        E[f"recruitment_{k}"] = {
            "relative_abundance_product_mapped_pct": median_iqr(d.loc[sel, "mapped_percent"]),
            "bowtie2_overall_alignment_pct": median_iqr(d.loc[sel, "bowtie2_overall_pct"]),
            "bowtie2_reads_ge95id_pct": median_iqr(d.loc[sel, "refined_recruit_pct"]),
        }
    core = d[d.in_546_core_transect == 1]
    rows = []
    for by in ["trip", "compartment", ["trip", "compartment"]]:
        for key, sub in core.groupby(by):
            key = key if isinstance(key, tuple) else (key,)
            lab = dict(zip(by if isinstance(by, list) else [by], key))
            for prod, col in [("relative_abundance", "mapped_percent"), ("bowtie2_overall", "bowtie2_overall_pct"),
                              ("bowtie2_ge95id", "refined_recruit_pct")]:
                s = median_iqr(sub[col])
                rows.append({"campaign": lab.get("trip", "all"), "compartment": lab.get("compartment", "all"),
                             "product": prod, "n": s["n"], "median_pct": s["median"], "q1": s["q1"], "q3": s["q3"]})
    t = pd.DataFrame(rows)
    write_tsv(t.round(2), "read_recruitment_core546_by_campaign_compartment.tsv")
    E["recruitment_core546_by_campaign"] = {
        str(r.campaign): {"n": r.n, "median_pct": r.median_pct, "q1": r.q1, "q3": r.q3}
        for r in t[(t["compartment"] == "all") & (t["product"] == "relative_abundance")].itertuples()}
    E["recruitment_core546_by_compartment"] = {
        r.compartment: {"n": r.n, "median_pct": r.median_pct, "q1": r.q1, "q3": r.q3}
        for r in t[(t.campaign == "all") & (t["product"] == "relative_abundance")].itertuples()}

    # agreement section, on the same 551 libraries
    diff = d.mapped_percent - d.bowtie2_overall_pct
    E["product_difference_551"] = {
        "relabund_minus_bowtie2_pp": median_iqr(diff), "relabund_higher_in": int((diff > 0).sum()),
        "libraries": int(diff.notna().sum()),
        "spearman_relabund_vs_bowtie2": float(spearmanr(d.mapped_percent, d.bowtie2_overall_pct).statistic),
        "relabund_minus_bowtie2ge95_pp_median": float((d.mapped_percent - d.refined_recruit_pct).median()),
        "capped_200M_pairs": int(d.capped.astype(str).eq("True").sum()),
    }
    for plat, sub in d.groupby("sequencer_platforms"):
        E["product_difference_551"][f"platform::{plat}"] = {
            "n": len(sub), "diff_median_pp": float((sub.mapped_percent - sub.bowtie2_overall_pct).median())}
    ga = ga.merge(c[["sample", "in_550_nonzero_mapped"]], on="sample")
    E["genome_agreement_550"] = {
        "libraries": len(ga),
        "same_top_genome": int(ga.same_top_genome.astype(str).eq("True").sum()),
        "detected_relabund_median": float(ga.detected_cm070.median()),
        "detected_bowtie2_cf10_median": float(ga.detected_refined_cf10.median()),
        "pearson_log_abundance_both_median": float(ga.pearson_log_both.median()),
        "spearman_union_median": float(ga.spearman_union.median()),
        "bray_curtis_mapped_median": float(ga.bray_curtis_mapped_fraction.median()),
        "detection_jaccard_median": float(ga.detection_jaccard.median()),
    }
    E["not_rederivable_locally"] = [
        "Per-library Bowtie2 alignment rates, the >=95% identity read counts, the per-genome CoverM 0.6.1 "
        "coverage (detected genomes at >=10% covered fraction, log-abundance correlation, Bray-Curtis, top genome) "
        "come from the bulk Bowtie2 logs and EQ-COVERM-REFINED-v1.0.0 tables (refined_coverm_profiles.tar.gz, "
        "not in the repository); this script recounts the medians from the released per-library tables "
        "of evidence/round5-20261124/ but cannot recompute the per-library values themselves."]

    sources = list(SRC)
    R = load_relabund(a.rel_abund_matrix, a.mag_index)
    if R is not None:
        f = read_tsv(SRC[4]).set_index("mag").gunc_status
        status = np.array([f[m] for m in R["cols"]])
        M = R["M"]
        tot = np.asarray(M.sum(1)).ravel()
        idx = [R["rows"].index(s) for s in core["sample"]]
        share = {}
        for s in ["pass", "flagged", "unscored"]:
            part = np.asarray(M[:, status == s].sum(1)).ravel()
            v = part[idx] / tot[idx]
            share[s] = median_iqr(100 * v)
        E["abundance_share_by_gunc_core546_pct_of_mapped"] = share
        E["relabund_matrix"] = {"path": R["matrix_path"], "sha256": R["matrix_sha256"],
                                "mag_index_sha256": R["mag_index_sha256"]}
        sources.append("metadata/cohorts/cohort_product_manifest.json")
    else:
        E["abundance_share_by_gunc_core546_pct_of_mapped"] = "skipped: relative-abundance matrix not given"
    write_part("n02_read_recruitment", E, sources)
    d[["sample", "trip", "site", "compartment", "in_546_core_transect", "sequencer_platforms", "mapped_percent",
       "bowtie2_overall_pct", "refined_recruit_pct"]].to_csv(
        Path(__file__).resolve().parent.parent / "results" / "read_recruitment_per_library.tsv", sep="\t", index=False)


if __name__ == "__main__":
    main()
