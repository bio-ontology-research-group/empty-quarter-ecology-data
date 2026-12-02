"""Item 3: field-versus-laboratory XRF rank agreement per analyte.

Reuses field_lab_agreement() of scripts/xrf/audit_xrf_provenance.py unchanged; only the input paths are
taken from the current repository layout (metadata/geochemistry/ instead of data/processed/geochemistry/).
Analytes reported: element analytes with positive values in both workflows at more than 10 paired sites."""
import importlib.util
import statistics

import pandas as pd

from common import ROOT, write_part, write_tsv

SRC = ["metadata/geochemistry/xrf_field_table.tsv", "metadata/geochemistry/xrf_lab_table_filtered.tsv",
       "scripts/xrf/audit_xrf_provenance.py"]
MIN_PAIRS = 10


def main():
    spec = importlib.util.spec_from_file_location("audit_xrf", ROOT / SRC[2])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    field = mod.read_tsv(ROOT / SRC[0])
    lab, _, _ = mod.load_numeric_table(ROOT / SRC[1])
    agreement, _, info = mod.field_lab_agreement(field, lab)
    a = pd.DataFrame(agreement)
    keep = a[a.both_reported_positive > MIN_PAIRS].copy()
    keep = keep.sort_values("spearman_both_positive")
    out = pd.DataFrame({
        "Analyte": keep.analyte,
        "Paired sites": keep.matched_sites,
        "Sites positive in both": keep.both_reported_positive,
        "Spearman rho": keep.spearman_both_positive.round(2),
        "Spearman rho (all paired sites, zeros kept)": keep.spearman_all_sites.round(2),
        "Median field/lab ratio": keep.median_field_lab_ratio.round(2),
    })
    write_tsv(out, "xrf_field_lab_agreement_latex.tsv")
    write_tsv(a, "xrf_field_lab_agreement_all_analytes.tsv")
    rho = keep.spearman_both_positive.tolist()
    E = {"xrf_field_lab": {
        "matched_sites": info["matched_sites"], "shared_element_analytes": info["shared_element_analytes"],
        "analytes_with_more_than_10_positive_pairs": len(keep),
        "median_spearman": statistics.median(rho), "min_spearman": min(rho), "max_spearman": max(rho),
        "per_analyte": {r.analyte: {"rho": r.spearman_both_positive, "n_pairs": int(r.both_reported_positive)}
                        for r in keep.itertuples()},
        "note": "rho is Spearman over sites where both the field-session median and the Trip 5 subsurface "
                "laboratory value are positive (the published statistic)."}}
    write_part("n03_xrf_agreement", E, SRC)


if __name__ == "__main__":
    main()
