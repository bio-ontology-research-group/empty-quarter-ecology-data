"""Item 7: species accumulation over libraries from the per-library detection of the 5,438 representatives
(each representative is one 95% ANI species cluster) in the relative-abundance product
EQ-COVERM-REL-ABUND-v1.0.0 (detected = non-zero relative abundance, i.e. covered fraction >= 10% in
CoverM 0.7.0). The matrix is not in the repository: pass --rel-abund-matrix (and --mag-index if
mag_index.tsv is not next to it). Without it the script writes a 'skipped' entry.

Libraries: the 546 core-transect libraries (main) and all 551 study libraries (totals)."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from common import read_tsv, write_part, write_tsv, load_relabund

SRC = ["metadata/cohorts/shotgun_cohort_accounting.tsv",
       "metadata/metagenome/canonical/refined_representatives.tsv",
       "metadata/cohorts/source/shotgun_mapping_qc_source.tsv",
       "metadata/cohorts/cohort_product_manifest.json"]
N_PERM = 100
SEED = 20261202


def curve(D: np.ndarray, orders) -> np.ndarray:
    out = np.empty((len(orders), D.shape[0]), dtype=np.int32)
    for i, o in enumerate(orders):
        seen = np.logical_or.accumulate(D[o], axis=0)
        out[i] = seen.sum(1)
    return out


def summarise(C: np.ndarray, label: str) -> pd.DataFrame:
    return pd.DataFrame({"order": label, "libraries": np.arange(1, C.shape[1] + 1),
                         "mean": C.mean(0), "lo95": np.percentile(C, 2.5, axis=0),
                         "hi95": np.percentile(C, 97.5, axis=0)})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--rel-abund-matrix", type=Path, default=None)
    ap.add_argument("--mag-index", type=Path, default=None)
    a = ap.parse_args(argv)
    R = load_relabund(a.rel_abund_matrix, a.mag_index)
    if R is None:
        write_part("n07_accumulation", {"skipped": "relative-abundance matrix not given (--rel-abund-matrix); "
                                                   "the coverage tables of EQ-COVERM-REFINED are not in the repository either"}, SRC)
        return
    c = read_tsv(SRC[0])
    reps = read_tsv(SRC[1]).set_index("mag")
    rowpos = {s: i for i, s in enumerate(R["rows"])}
    E = {"relabund_matrix": {"path": R["matrix_path"], "sha256": R["matrix_sha256"]}}
    rng = np.random.default_rng(SEED)
    curves = []
    for lab, sub in [("core_546", c[c.in_546_core_transect == 1]), ("all_551", c)]:
        sub = sub.sort_values(["trip", "sample"]).reset_index(drop=True)
        D = (R["M"][[rowpos[s] for s in sub["sample"]]].toarray() > 0)
        det = D.sum(0)
        site_n = pd.DataFrame(D, index=sub.site).groupby(level=0).any().sum(0).values
        trip_det = pd.DataFrame(D, index=sub.trip).groupby(level=0).any()
        trip_n = trip_det.sum(0).values
        assembled = reps.loc[R["cols"], "trip"].values
        e = {"libraries": len(sub), "species_detected": int((det > 0).sum()),
             "never_detected": int((det == 0).sum()),
             "detected_in_exactly_one_library": int((det == 1).sum()),
             "detected_at_exactly_one_site": int((site_n == 1).sum()),
             "detected_in_exactly_one_campaign": int((trip_n == 1).sum()),
             "detected_in_every_campaign": int((trip_n == trip_det.shape[0]).sum()),
             "median_libraries_per_detected_species": float(np.median(det[det > 0])),
             "species_detected_by_campaign": {int(t): int(v) for t, v in trip_det.sum(1).items()},
             "libraries_by_campaign": sub.trip.value_counts().sort_index().to_dict()}
        tab = pd.crosstab(pd.Series(assembled, name="assembled_campaign"),
                          pd.Series(trip_n, name="campaigns_detected"))
        e["assembled_campaign_by_campaigns_detected"] = tab.to_dict(orient="index")
        e["representatives_assembled_by_campaign"] = pd.Series(assembled).value_counts().sort_index().to_dict()
        e["detected_in_every_campaign_by_assembled_campaign"] = pd.Series(
            assembled[trip_n == trip_det.shape[0]]).value_counts().sort_index().to_dict()
        # detected in own campaign of assembly
        own = np.array([trip_det.loc[t].values[j] if t in trip_det.index else False
                        for j, t in enumerate(assembled)])
        e["detected_in_campaign_of_assembly"] = int(own.sum())
        if lab == "core_546":
            orders = [rng.permutation(len(sub)) for _ in range(N_PERM)]
            C = curve(D, orders)
            curves.append(summarise(C, "random"))
            # campaign order 1..5, random within campaign
            idx = [np.flatnonzero(sub.trip.values == t) for t in sorted(sub.trip.unique())]
            orders2 = [np.concatenate([rng.permutation(i) for i in idx]) for _ in range(N_PERM)]
            C2 = curve(D, orders2)
            s2 = summarise(C2, "campaign_1_to_5")
            s2["campaign_boundary"] = np.isin(np.arange(1, len(sub) + 1), np.cumsum([len(i) for i in idx]))
            curves.append(s2)
            e["random_order_at_n"] = {int(n): float(C[:, n - 1].mean()) for n in [50, 100, 200, 300, 400, 500, len(sub)]}
            e["random_order_last_50_libraries_add_mean"] = float((C[:, -1] - C[:, -51]).mean())
            e["campaign_order_after_each_campaign_mean"] = {
                int(t): float(C2[:, k - 1].mean()) for t, k in zip(sorted(sub.trip.unique()), np.cumsum([len(i) for i in idx]))}
        E[f"accumulation_{lab}"] = e
    cv = pd.concat(curves)
    write_tsv(cv.round(2), "species_accumulation_core546.tsv")
    write_part("n07_accumulation", E, SRC)


if __name__ == "__main__":
    main()
