"""Item 1: genome quality subsets of the 5,438 representatives by GUNC status and thresholds."""
from common import read_tsv, write_part, write_tsv, median_iqr
import pandas as pd

SRC = ["metadata/metagenome/canonical/refined_representatives.tsv",
       "metadata/metagenome/canonical/genome_quality_flags.tsv",
       "metadata/metagenome/canonical/gunc_progenomes3.tsv",
       "metadata/cohorts/mimag_quality_boundary.tsv"]


def load():
    r = read_tsv(SRC[0])
    f = read_tsv(SRC[1])
    g = read_tsv(SRC[2])
    m = read_tsv(SRC[3])
    d = r.merge(f, on="mag", validate="1:1").merge(
        m[["mag", "mimag_strict_tier", "completeness", "contamination"]], on="mag", validate="1:1")
    gs = g.set_index("genome").gunc_status
    assert (d.mag.map(gs) == d.gunc_status).all(), "flag table and GUNC table disagree"
    assert (d.Completeness == d.completeness).all() and (d.Contamination == d.contamination).all()
    return d, g


def main():
    d, g = load()
    E = {}
    E["gunc_all_bins"] = {"bins": len(g), **g.gunc_status.value_counts().to_dict()}
    E["gunc_representatives"] = {"representatives": len(d), **d.gunc_status.value_counts().to_dict()}
    preds = {
        "completeness_gt90": d.Completeness > 90,
        "completeness_ge90": d.Completeness >= 90,
    }
    for k, sel in preds.items():
        E[f"reps_{k}"] = {"n": int(sel.sum()), **d[sel].gunc_status.value_counts().to_dict(),
                          "predicate": k.replace("completeness_", "Completeness ").replace("gt", "> ").replace("ge", ">= ")}
    combos = {
        "pass_compl_ge90_contam_lt5": (d.Completeness >= 90) & (d.Contamination < 5),
        "pass_compl_gt90_contam_lt5": (d.Completeness > 90) & (d.Contamination < 5),
        "pass_compl_ge90_contam_le5": (d.Completeness >= 90) & (d.Contamination <= 5),
        "pass_compl_gt90_contam_le5": (d.Completeness > 90) & (d.Contamination <= 5),
    }
    ok = d.gunc_status == "pass"
    notlab = d.probable_laboratory_contaminant == 0
    for k, sel in combos.items():
        E[k] = {"pass": int((sel & ok).sum()), "pass_excluding_lab_contaminant": int((sel & ok & notlab).sum()),
                "all_gunc_statuses": int(sel.sum()), **{f"status_{s}": int((sel & (d.gunc_status == s)).sum())
                                                        for s in ["pass", "flagged", "unscored"]}}
    E["probable_laboratory_contaminant"] = d.loc[d.probable_laboratory_contaminant == 1,
                                                 ["mag", "Completeness", "Contamination", "gunc_status"]].to_dict("records")
    ct = pd.crosstab(d.mimag_strict_tier, d.gunc_status)
    E["mimag_strict_tier_by_gunc"] = {t: ct.loc[t].to_dict() for t in ct.index}
    E["mimag_strict_tier_counts"] = d.mimag_strict_tier.value_counts().to_dict()
    # medians by GUNC status
    rows = []
    for status, sub in [("all", d)] + [(s, d[d.gunc_status == s]) for s in ["pass", "flagged", "unscored"]]:
        row = {"gunc_status": status, "n": len(sub)}
        for col, lab, scale in [("Completeness", "completeness_pct", 1), ("Contamination", "contamination_pct", 1),
                                ("Total_Contigs", "contigs", 1), ("Genome_Size", "genome_size_mb", 1e-6)]:
            s = median_iqr(sub[col] * scale)
            row[f"{lab}_median"] = s["median"]; row[f"{lab}_q1"] = s["q1"]; row[f"{lab}_q3"] = s["q3"]
        rows.append(row)
    med = pd.DataFrame(rows)
    write_tsv(med.round(3), "genome_quality_medians_by_gunc.tsv")
    E["medians_by_gunc_status"] = {r["gunc_status"]: {k: v for k, v in r.items() if k != "gunc_status"} for r in rows}
    E["predicate_note"] = ("Completeness and contamination are CheckM2 values of refined_representatives.tsv "
                           "(identical in mimag_quality_boundary.tsv and the legacy analytical table). "
                           "'more than 90%' and 'at least 90%' differ by 2 genomes (both GUNC pass).")
    write_part("n01_genome_quality", E, SRC)


if __name__ == "__main__":
    main()
