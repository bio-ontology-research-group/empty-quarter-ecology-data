#!/usr/bin/env python3
"""Effect of applying the Trips 1-4 filters to the Trip 5 part of the released 16S table on richness.
Stages for Trip 5 columns: released; organelles removed; + variants with <5 reads or in <2 Trip 5 profiles
removed; + the 351 candidate contaminants removed. Richness = Hurlbert expected variants at 25,000 reads."""
import argparse, json, sys
import numpy as np, pandas as pd
from scipy import sparse
from scipy.special import gammaln
from scipy.stats import spearmanr
ap = argparse.ArgumentParser()
ap.add_argument("--table"); ap.add_argument("--taxonomy"); ap.add_argument("--meta"); ap.add_argument("--contaminants"); ap.add_argument("--out")
a = ap.parse_args()
N_RARE = 25000
with open(a.table) as fh:
    fh.readline(); cols = fh.readline().rstrip("\n").split("\t")[1:]
ids, blocks = [], []
for ch in pd.read_csv(a.table, sep="\t", skiprows=2, header=None, chunksize=20000):
    ids.extend(ch.iloc[:, 0].tolist())
    blocks.append(sparse.csr_matrix(ch.iloc[:, 1:].to_numpy(dtype=np.float64)))
M = sparse.vstack(blocks).tocsc(); ids = np.array(ids); del blocks
print("table", M.shape, file=sys.stderr)
meta = pd.read_csv(a.meta, sep="\t").set_index("profile")
trip = np.array([int(meta.trip[c]) if c in meta.index else 0 for c in cols])
tax = pd.read_csv(a.taxonomy, sep="\t", usecols=[0, 1], index_col=0).iloc[:, 0].reindex(ids).fillna("")
organelle = tax.str.contains("mitochondria|chloroplast", case=False).to_numpy()
cont = np.isin(ids, pd.read_csv(a.contaminants, sep="\t").feature_id.to_numpy())
t5cols = np.where((trip == 5) | (trip == 0))[0]   # Trip 5 profiles and the columns without cohort record (controls, low-read)
t14cols = np.where((trip >= 1) & (trip <= 4))[0]
def stats_rows(cols_idx, keep):
    sub = M[:, cols_idx].tocsr()
    tot = np.asarray(sub.sum(1)).ravel(); prev = np.asarray((sub > 0).sum(1)).ravel()
    return tot, prev
tot5, prev5 = stats_rows(t5cols, None); tot14, prev14 = stats_rows(t14cols, None)
keep = {"released": np.ones(len(ids), bool)}
keep["organelles_removed"] = ~organelle
keep["plus_rare_filter"] = keep["organelles_removed"] & (tot5 >= 5) & (prev5 >= 2)
keep["plus_contaminants"] = keep["plus_rare_filter"] & ~cont
def hurlbert(counts, n=N_RARE):
    counts = counts[counts > 0]; N = counts.sum()
    if N < n: return np.nan
    lg = gammaln(N - counts + 1) + gammaln(N - n + 1) - gammaln(N - counts - n + 1) - gammaln(N + 1)
    lg = np.where(N - counts - n < 0, -np.inf, lg)
    return float(np.sum(1 - np.exp(lg)))
def shannon(counts):
    counts = counts[counts > 0]; p = counts / counts.sum(); return float(-(p * np.log(p)).sum())
rows = []
for j, c in enumerate(cols):
    if trip[j] == 0: continue
    col = np.asarray(M[:, j].todense()).ravel()
    r = {"profile": c, "trip": int(trip[j]), "site": meta.site[c], "compartment": meta.compartment[c], "lon": float(meta.lon[c]), "reads": float(col.sum())}
    stages = keep if trip[j] == 5 else {"released": keep["released"]}
    for s, k in stages.items():
        v = col[k] if s != "released" else col
        r["rich_" + s] = hurlbert(np.rint(v)); r["shannon_" + s] = shannon(v); r["reads_" + s] = float(v.sum()); r["observed_" + s] = int((v > 0).sum())
    rows.append(r)
D = pd.DataFrame(rows); D.to_csv(a.out + ".profiles.tsv", sep="\t", index=False)
final = "plus_contaminants"
D["rich_h"] = np.where(D.trip == 5, D["rich_" + final], D.rich_released)
res = {"n_variants": int(len(ids)), "organelle_variants": int(organelle.sum()),
       "variants_present_trip5_cols": {s: int(((tot5 > 0) & k).sum()) for s, k in keep.items()},
       "variants_present_trips1_4_cols": int((tot14 > 0).sum()),
       "trips1_4_variants_below_filter": int(((tot14 > 0) & ((tot14 < 5) | (prev14 < 2))).sum()),
       "trips1_4_organelle_variants_present": int(((tot14 > 0) & organelle).sum()),
       "n_trip5_cols": int(len(t5cols)), "n_trips1_4_cols": int(len(t14cols))}
res["median_rarefied_richness_by_trip_released"] = {int(t): float(g.rich_released.median()) for t, g in D.groupby("trip")}
res["n_profiles_by_trip_at_depth"] = {int(t): int(g.rich_released.notna().sum()) for t, g in D.groupby("trip")}
T5 = D[D.trip == 5]
res["trip5"] = {s: {"median_rarefied_richness": float(T5["rich_" + s].median()), "median_observed": float(T5["observed_" + s].median()),
                    "median_shannon": float(T5["shannon_" + s].median()), "median_read_share_kept": float((T5["reads_" + s] / T5.reads).median()),
                    "n_at_depth": int(T5["rich_" + s].notna().sum())} for s in keep}
ok = T5.rich_released.notna() & T5["rich_" + final].notna()
res["trip5_change"] = {"median_percent_change_rarefied_richness": float(((T5["rich_" + final] / T5.rich_released - 1) * 100)[ok].median()),
                       "iqr_percent_change": [float(x) for x in np.nanpercentile(((T5["rich_" + final] / T5.rich_released - 1) * 100)[ok], [25, 75])],
                       "spearman_released_vs_harmonised": float(spearmanr(T5.rich_released[ok], T5["rich_" + final][ok])[0]),
                       "median_change_shannon": float((T5["shannon_" + final] - T5.shannon_released).median())}
res["trip5_by_compartment"] = {k: {"released": float(g.rich_released.median()), "harmonised": float(g["rich_" + final].median())} for k, g in T5.groupby("compartment")}
# campaign contrast at the same site and compartment
g = D.assign(lr_rel=np.log(D.rich_released), lr_h=np.log(D.rich_h), is5=D.trip == 5).groupby(["site", "compartment", "is5"])[["lr_rel", "lr_h"]].mean().unstack("is5").dropna()
res["paired_site_compartment"] = {"n_pairs": int(len(g)),
    "trip5_over_trips1_4_ratio_released": float(np.exp((g[("lr_rel", True)] - g[("lr_rel", False)]).mean())),
    "trip5_over_trips1_4_ratio_harmonised": float(np.exp((g[("lr_h", True)] - g[("lr_h", False)]).mean()))}
for lab, col in [("released", "rich_released"), ("harmonised", "rich_h")]:
    m = D[col].notna(); res["spearman_richness_longitude_all_" + lab] = float(spearmanr(D.lon[m], D[col][m])[0])
    m5 = m & (D.trip == 5); res["spearman_richness_longitude_trip5_" + lab] = float(spearmanr(D.lon[m5], D[col][m5])[0])
json.dump(res, open(a.out + ".json", "w"), indent=1); print(json.dumps(res, indent=1))
