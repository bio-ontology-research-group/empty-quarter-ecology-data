#!/usr/bin/env python3
"""Technical versus biological variation in the canonical 16S feature table, blank-derived
contaminant benchmark, and recount of the control and duplicate numbers.

Usage (from the repository root):
    python analysis/amplicon_technical_variation/scripts/technical_variation.py \
        --table /path/to/feature-table-trips1-5.tsv \
        --cache /path/to/work/cache \
        [--fasta /path/to/ASV_seqs-trips1-5.fasta] [--depth 10000] [--rarefactions 100] [--seed 20261202]

Inputs read from the repository: metadata/taxonomy/taxonomy-trips1-5.tsv,
evidence/batch-adjacency-20261004/batch_meta.tsv, evidence/control-audit/*,
metadata/controls/control_entity_registry.tsv.
Outputs: analysis/amplicon_technical_variation/results/*.tsv, technical_variation.json,
figures/technical_variation_genus_rarefied.{png,pdf}.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
REPO = common.REPO
METRICS = ["bc_asv", "jac_asv", "bc_genus", "jac_genus"]


# ----------------------------------------------------------------------------- helpers
def pair_metrics(X: sp.csr_matrix, I, J, relative: bool, chunk: int = 5000):
    """Bray-Curtis and Jaccard (presence) for row pairs (I[k], J[k]) of a CSR count matrix.

    relative=True: Bray-Curtis on relative abundance (rows scaled to sum 1).
    For rarefied rows (equal sums) both definitions coincide.
    """
    I = np.asarray(I)
    J = np.asarray(J)
    sums = np.asarray(X.sum(1)).ravel().astype(float)
    nnz = np.diff(X.indptr)
    P = (X > 0).astype(np.float32).tocsr()
    if relative:
        Xr = sp.diags(1.0 / np.where(sums > 0, sums, 1)) @ X.astype(float)
        Xr = Xr.tocsr()
    bc = np.empty(len(I))
    jac = np.empty(len(I))
    for s in range(0, len(I), chunk):
        i, j = I[s:s + chunk], J[s:s + chunk]
        if relative:
            mn = np.asarray(Xr[i].minimum(Xr[j]).sum(1)).ravel()
            bc[s:s + chunk] = 1.0 - mn
        else:
            mn = np.asarray(X[i].minimum(X[j]).sum(1)).ravel()
            bc[s:s + chunk] = 1.0 - 2.0 * mn / (sums[i] + sums[j])
        inter = np.asarray(P[i].multiply(P[j]).sum(1)).ravel()
        union = nnz[i] + nnz[j] - inter
        jac[s:s + chunk] = 1.0 - inter / np.where(union > 0, union, 1)
    return bc, jac


def shared_share(X: sp.csr_matrix, I, J):
    """Mean over both directions of the share of a profile's reads in taxa detected in the other."""
    I, J = np.asarray(I), np.asarray(J)
    sums = np.asarray(X.sum(1)).ravel().astype(float)
    P = (X > 0).astype(np.float32).tocsr()
    a = np.asarray(X[I].multiply(P[J]).sum(1)).ravel() / sums[I]
    b = np.asarray(X[J].multiply(P[I]).sum(1)).ravel() / sums[J]
    return (a + b) / 2.0


def rarefy(X: sp.csr_matrix, depth: int, rng: np.random.Generator) -> sp.csr_matrix:
    """Subsample each row to `depth` reads without replacement."""
    indptr = [0]
    indices, data = [], []
    for r in range(X.shape[0]):
        lo, hi = X.indptr[r], X.indptr[r + 1]
        idx, cnt = X.indices[lo:hi], X.data[lo:hi].astype(np.int64)
        tot = int(cnt.sum())
        draw = rng.choice(tot, size=depth, replace=False)
        which = np.searchsorted(np.cumsum(cnt), draw, side="right")
        bc = np.bincount(which, minlength=len(idx))
        keep = bc > 0
        indices.append(idx[keep])
        data.append(bc[keep])
        indptr.append(indptr[-1] + int(keep.sum()))
    return sp.csr_matrix((np.concatenate(data), np.concatenate(indices), np.array(indptr)), shape=X.shape)


def shannon_richness(X: sp.csr_matrix):
    rich = np.diff(X.indptr).astype(float)
    sh = np.zeros(X.shape[0])
    for r in range(X.shape[0]):
        d = X.data[X.indptr[r]:X.indptr[r + 1]].astype(float)
        p = d / d.sum()
        sh[r] = -(p * np.log(p)).sum()
    return rich, sh


def wmedian(x, w):
    x, w = np.asarray(x, float), np.asarray(w, float)
    m = w > 0
    x, w = x[m], w[m]
    if len(x) == 0:
        return np.nan
    o = np.argsort(x)
    x, w = x[o], w[o]
    c = np.cumsum(w)
    half = c[-1] / 2.0
    k = np.searchsorted(c, half)
    if np.isclose(c[k], half) and k + 1 < len(x):
        return (x[k] + x[k + 1]) / 2.0
    return x[k]


def cluster_boot_median(values, units_a, units_b, rng, n_boot):
    """Median with a cluster bootstrap 95% interval.

    Units (sites or specimens) are resampled with replacement; a pair whose two units are
    u and v gets weight count(u)*count(v) (u==v: count(u)).
    """
    values = np.asarray(values, float)
    ua = np.asarray(units_a)
    ub = np.asarray(units_b)
    units = np.unique(np.concatenate([ua, ub]))
    pos = {u: k for k, u in enumerate(units)}
    ia = np.array([pos[u] for u in ua])
    ib = np.array([pos[u] for u in ub])
    same = ia == ib
    meds = np.empty(n_boot)
    for b in range(n_boot):
        cnt = np.bincount(rng.integers(0, len(units), len(units)), minlength=len(units)).astype(float)
        w = np.where(same, cnt[ia], cnt[ia] * cnt[ib])
        meds[b] = wmedian(values, w)
    return {
        "median": float(np.median(values)) if len(values) else None,
        "ci95": [float(np.nanpercentile(meds, 2.5)), float(np.nanpercentile(meds, 97.5))] if len(values) else None,
        "n_pairs": int(len(values)),
        "n_units": int(len(units)),
    }


def r(x, k=4):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), k)


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", required=True, type=Path)
    ap.add_argument("--cache", required=True, type=Path)
    ap.add_argument("--taxonomy", type=Path, default=REPO / "metadata/taxonomy/taxonomy-trips1-5.tsv")
    ap.add_argument("--fasta", type=Path, default=None, help="ASV_seqs-trips1-5.fasta, to check that identifiers are MD5 of sequence")
    ap.add_argument("--depth", type=int, default=10000)
    ap.add_argument("--rarefactions", type=int, default=100)
    ap.add_argument("--bootstrap", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261202)
    ap.add_argument("--outdir", type=Path, default=HERE / "results")
    ap.add_argument("--figdir", type=Path, default=HERE / "figures")
    ap.add_argument("--figure-only", action="store_true", help="redraw the figure from results/technical_pairs.tsv and reference_pairs.tsv")
    a = ap.parse_args()
    if a.figure_only:
        make_figure(pd.read_csv(a.outdir / "technical_pairs.tsv", sep="\t"), pd.read_csv(a.outdir / "reference_pairs.tsv", sep="\t"), a.figdir)
        return
    a.outdir.mkdir(parents=True, exist_ok=True)
    a.figdir.mkdir(parents=True, exist_ok=True)
    rng_boot = np.random.default_rng(a.seed + 1)

    M, features, profiles, digest = common.load_feature_table(a.table, a.cache)
    X = M.T.tocsr()  # profiles x features
    reads = np.asarray(X.sum(1)).ravel().astype(np.int64)
    nvar = np.diff(X.indptr)
    md = common.build_profile_metadata(profiles, reads)
    md["variants"] = nvar
    md.index = range(len(md))
    pid = {p: k for k, p in enumerate(profiles)}
    out = {
        "inputs": {
            "feature_table_sha256": digest,
            "taxonomy": str(a.taxonomy.relative_to(REPO)) if a.taxonomy.is_relative_to(REPO) else str(a.taxonomy.name),
            "taxonomy_sha256": common.sha256_file(a.taxonomy),
            "rarefaction_depth_reads": a.depth,
            "rarefactions": a.rarefactions,
            "bootstrap_replicates": a.bootstrap,
            "seed": a.seed,
        }
    }

    # ------------------------------------------------------------------ C. recount
    bio = md.role == "biological"
    eb = md.role == "extraction_blank"
    ntc = md.role == "no_template_control"
    top_share = np.array([X.data[X.indptr[k]:X.indptr[k + 1]].max() / reads[k] if reads[k] else np.nan for k in range(len(md))])
    md["top_variant_share"] = top_share
    spec_preps = md[bio].groupby("specimen")["preparation"].agg(lambda s: sorted(set(s)))
    dup = [s for s, v in spec_preps.items() if "prep_2023_2024" in v and "prep_2025_july" in v]
    low = md[bio & (md.reads < 1000)]
    C = {
        "variants": {"value": int(X.shape[1]), "definition": "rows of the canonical feature table"},
        "profiles": {"value": int(X.shape[0]), "definition": "columns of the canonical feature table"},
        "controls": {"value": int((eb | ntc).sum()), "definition": "columns named EB* (extraction blanks) or Negative* (registered as pcr_blank, i.e. no-template controls)",
                     "extraction_blanks": int(eb.sum()), "no_template_controls": int(ntc.sum())},
        "biological_profiles": {"value": int(bio.sum()), "definition": "columns whose name parses as site/compartment/tube"},
        "biological_profiles_zero_reads": int((bio & (md.reads == 0)).sum()),
        "biological_profiles_under_1000_reads": {"value": int(len(low)), "definition": "biological profiles with column sum < 1,000 reads",
                                                 "profiles": {p: int(x) for p, x in zip(low.profile_id, low.reads)}},
        "doubly_prepared_specimens": {"value": len(dup), "definition": "specimens with one profile from the 2023-2024 preparation (library series M-23, or Trip 2 e6xx/e7xx libraries) and one from the July 2025 preparation (M-25)",
                                      "by_campaign": md[bio & md.specimen.isin(dup)].drop_duplicates("specimen").campaign.value_counts().sort_index().to_dict(),
                                      "specimens": sorted(dup)},
        "extraction_blanks_reads": {"median": float(np.median(md.reads[eb])), "min": int(md.reads[eb].min()), "max": int(md.reads[eb].max()), "n": int(eb.sum()),
                                    "definition": "column sums of EB1-EB18"},
        "extraction_blanks_variants": {"median": float(np.median(md.variants[eb])), "min": int(md.variants[eb].min()), "max": int(md.variants[eb].max()),
                                       "definition": "non-zero variants per blank, EB1-EB18"},
        "extraction_blanks_EB1_EB17_reads_median": float(np.median(md.reads[eb & (md.profile_id != "EB18")])),
        "extraction_blanks_EB1_EB17_variants_median": float(np.median(md.variants[eb & (md.profile_id != "EB18")])),
        "extraction_blanks_max_top_variant_share": {"value": float(np.max(top_share[eb])), "blank": md.profile_id[eb].iloc[int(np.argmax(top_share[eb]))],
                                                    "definition": "largest share of a blank's reads held by its most abundant variant, over EB1-EB18"},
        "no_template_controls_reads": {"median": float(np.median(md.reads[ntc])), "min": int(md.reads[ntc].min()), "max": int(md.reads[ntc].max()), "n": int(ntc.sum())},
        "no_template_controls_variants": {"median": float(np.median(md.variants[ntc])), "min": int(md.variants[ntc].min()), "max": int(md.variants[ntc].max())},
        "no_template_controls_max_top_variant_share": float(np.max(top_share[ntc])),
    }
    # Variant identifiers are MD5 digests of the sequence -> one namespace across all runs.
    if a.fasta is not None:
        n = ok = 0
        with open(a.fasta) as fh:
            hdr = None
            for line in fh:
                line = line.strip()
                if line.startswith(">"):
                    hdr = line[1:]
                elif hdr:
                    n += 1
                    ok += hashlib.md5(line.encode()).hexdigest() == hdr
                    hdr = None
        C["variant_identifier_is_md5_of_sequence"] = {"checked": n, "matching": ok,
                                                      "definition": "FASTA records whose header equals MD5(sequence)"}
    out["C_recount"] = C
    md.to_csv(a.outdir / "profile_metadata.tsv", sep="\t", index=False)

    # ------------------------------------------------------------------ A. technical vs biological
    genus_key = common.load_taxonomy_genus(a.taxonomy, features)
    gcodes, ginv = np.unique(genus_key, return_inverse=True)
    G = sp.csr_matrix((np.ones(len(features), np.int8), (np.arange(len(features)), ginv)), shape=(len(features), len(gcodes)))
    Xg = (X @ G).tocsr()
    out["A_inputs"] = {"genus_keys": int(len(gcodes)),
                       "variants_without_genus": int(sum(k.endswith("|unassigned_genus") or k == "unassigned" for k in genus_key)),
                       "genus_definition": "SILVA 138.2 lineage to genus; variants without a genus pooled per deepest named rank"}

    mb = md[bio].copy()
    # one reference profile per specimen
    def primary(df):
        if df.campaign.iloc[0] == 3 or df.campaign.iloc[0] == 2:
            old = df[df.preparation == "prep_2023_2024"]
            if len(old):
                return old.profile_id.iloc[0]
        if df.campaign.iloc[0] == 5:
            base = df[df.aliquot_suffix.fillna("") == ""]
            if len(base):
                return base.profile_id.iloc[0]
            for s in ("O", "T", "R", "RE"):
                x = df[df.aliquot_suffix == s]
                if len(x):
                    return x.profile_id.iloc[0]
        return df.profile_id.iloc[0]
    prim = mb.groupby("specimen").apply(primary, include_groups=False)
    mb["is_primary"] = mb.profile_id.isin(set(prim.values))
    ok_depth = set(mb.profile_id[mb.reads >= a.depth])
    meta = mb.set_index("profile_id")

    # technical pairs
    tech = []
    for s in dup:
        g = mb[mb.specimen == s]
        o = g[g.preparation == "prep_2023_2024"].profile_id.iloc[0]
        n_ = g[g.preparation == "prep_2025_july"].profile_id.iloc[0]
        tech.append(("prep_run", s, o, n_))
    t5 = mb[(mb.campaign == 5)]
    for s, g in t5.groupby("specimen"):
        if (g.aliquot_suffix.fillna("") != "").any() and len(g) >= 2:
            ps = list(g.sort_values("aliquot_suffix", na_position="first").profile_id)
            for x, y in itertools.combinations(ps, 2):
                tech.append(("trip5_aliquot", s, x, y))
    tech = pd.DataFrame(tech, columns=["kind", "specimen", "profile_a", "profile_b"])
    tech["reads_a"] = tech.profile_a.map(meta.reads)
    tech["reads_b"] = tech.profile_b.map(meta.reads)
    tech["both_at_depth"] = tech.profile_a.isin(ok_depth) & tech.profile_b.isin(ok_depth)

    # reference pairs among primary profiles at depth
    ref = mb[mb.is_primary & mb.profile_id.isin(ok_depth)]
    refpairs = []
    for camp in (3, 5):
        rc = ref[ref.campaign == camp]
        recs = rc[["profile_id", "site", "compartment", "tube"]].to_records(index=False)
        for x, y in itertools.combinations(recs, 2):
            if x.site == y.site and x.compartment == y.compartment:
                cls = "i_field_replicate"
            elif x.site == y.site:
                cls = "ii_same_site_other_compartment"
            elif x.compartment == y.compartment:
                cls = "iv_other_site_same_compartment"
            else:
                continue
            refpairs.append((camp, cls, x.profile_id, y.profile_id, int(x.site), int(y.site)))
        other = ref[ref.campaign != camp]
        for x in recs:
            o = other[(other.site == x.site) & (other.compartment == x.compartment)]
            for y in o.profile_id:
                refpairs.append((camp, "iii_same_site_compartment_other_campaign", x.profile_id, y, int(x.site), int(x.site)))
    refpairs = pd.DataFrame(refpairs, columns=["campaign", "class", "profile_a", "profile_b", "site_a", "site_b"])

    # nearest-neighbour candidates
    nn_rows = []
    r3 = list(ref[ref.campaign == 3].profile_id)
    for _, t in tech[tech.kind == "prep_run"].iterrows():
        if t.both_at_depth:  # own duplicate must be a candidate
            for c in r3:
                nn_rows.append(("prep_run", t.specimen, t.profile_b, c))
    r5 = set(ref[ref.campaign == 5].profile_id)
    for s, g in t5.groupby("specimen"):
        al = g[g.aliquot_suffix.fillna("") != ""]
        for q in al.profile_id:
            # query and at least one other profile of its specimen at depth
            if q not in ok_depth or g.profile_id[g.profile_id.isin(ok_depth)].nunique() < 2:
                continue
            cands = (r5 | set(g.profile_id[g.profile_id.isin(ok_depth)])) - {q}
            for c in sorted(cands):
                nn_rows.append(("trip5_aliquot", s, q, c))
    nn = pd.DataFrame(nn_rows, columns=["kind", "specimen", "query", "candidate"])

    allpairs = pd.concat([
        tech[["profile_a", "profile_b"]],
        refpairs[["profile_a", "profile_b"]],
        nn.rename(columns={"query": "profile_a", "candidate": "profile_b"})[["profile_a", "profile_b"]],
    ]).drop_duplicates().reset_index(drop=True)
    print(f"technical pairs {len(tech)}, reference pairs {len(refpairs)}, distinct pairs {len(allpairs)}", flush=True)

    # unrarefied metrics (relative abundance) on all pairs
    I = allpairs.profile_a.map(pid).to_numpy()
    J = allpairs.profile_b.map(pid).to_numpy()
    unr = {}
    unr["bc_asv"], unr["jac_asv"] = pair_metrics(X, I, J, relative=True)
    unr["bc_genus"], unr["jac_genus"] = pair_metrics(Xg, I, J, relative=True)
    unr["genus_shared_read_share"] = shared_share(Xg, I, J)

    # rarefied metrics, averaged over rarefactions; only pairs with both profiles at depth
    atd = allpairs.profile_a.isin(ok_depth) & allpairs.profile_b.isin(ok_depth)
    need = sorted(set(allpairs.profile_a[atd]) | set(allpairs.profile_b[atd]))
    nidx = {p: k for k, p in enumerate(need)}
    Xn = X[[pid[p] for p in need]]
    Ir = allpairs.profile_a[atd].map(nidx).to_numpy()
    Jr = allpairs.profile_b[atd].map(nidx).to_numpy()
    acc = {k: np.zeros(atd.sum()) for k in METRICS + ["genus_shared_read_share"]}
    rich_acc = np.zeros(len(need))
    sh_acc = np.zeros(len(need))
    rng = np.random.default_rng(a.seed)
    for it in range(a.rarefactions):
        R = rarefy(Xn, a.depth, rng)
        Rg = (R @ G).tocsr()
        b1, j1 = pair_metrics(R, Ir, Jr, relative=False)
        b2, j2 = pair_metrics(Rg, Ir, Jr, relative=False)
        acc["bc_asv"] += b1
        acc["jac_asv"] += j1
        acc["bc_genus"] += b2
        acc["jac_genus"] += j2
        acc["genus_shared_read_share"] += shared_share(Rg, Ir, Jr)
        rr, ss = shannon_richness(R)
        rich_acc += rr
        sh_acc += ss
        if it % 10 == 0:
            print(f"rarefaction {it + 1}/{a.rarefactions}", flush=True)
    rar = {k: np.full(len(allpairs), np.nan) for k in acc}
    for k in acc:
        rar[k][atd.to_numpy()] = acc[k] / a.rarefactions
    alpha = pd.DataFrame({"profile_id": need, "richness_rarefied": rich_acc / a.rarefactions,
                          "shannon_rarefied": sh_acc / a.rarefactions}).set_index("profile_id")
    alpha.to_csv(a.outdir / "alpha_rarefied.tsv", sep="\t")

    keycols = ["profile_a", "profile_b"]
    pm = allpairs.copy()
    for k in METRICS + ["genus_shared_read_share"]:
        pm[f"{k}_unrarefied"] = unr[k] if k in unr else np.nan
        pm[f"{k}_rarefied"] = rar[k]
    def attach(df):
        return df.merge(pm, on=keycols, how="left")
    tech = attach(tech)
    refpairs = attach(refpairs)
    nn = attach(nn.rename(columns={"query": "profile_a", "candidate": "profile_b"}))
    tech.to_csv(a.outdir / "technical_pairs.tsv", sep="\t", index=False)
    refpairs.to_csv(a.outdir / "reference_pairs.tsv", sep="\t", index=False)

    A = {"definitions": {
        "prep_run": "29 specimens with one profile from the 2023-2024 preparation (HVJY5DRX3) and one from the July 2025 preparation (H2JLYDRX7): 28 of Trip 3 and T1Dr1 of Trip 2",
        "trip5_aliquot": "all pairs of profiles of one Trip 5 specimen where at least one profile is a reprocessed aliquot (suffix O original, T alternative method, R/RE re-extraction)",
        "reference_profiles": "one profile per specimen (Trip 3: the 2023-2024 preparation; Trip 5: the unsuffixed profile, else O, else T), only profiles with >= depth reads",
        "i_field_replicate": "different tubes of the same site, campaign and compartment, same preparation and run",
        "ii_same_site_other_compartment": "same site and campaign, different compartments",
        "iii_same_site_compartment_other_campaign": "same site number and compartment, other campaign (necessarily also another preparation and run)",
        "iv_other_site_same_compartment": "different sites, same campaign and compartment",
        "bc_*_unrarefied": "Bray-Curtis on relative abundance",
        "jac_*_unrarefied": "Jaccard distance on presence in the unrarefied profiles",
        "*_rarefied": "mean over rarefactions of the metric after subsampling both profiles to the rarefaction depth without replacement",
        "genus_shared_read_share": "share of a profile's reads in genera detected in the other profile, averaged over both directions",
        "ci95": "2.5 and 97.5 percentiles of the median over cluster-bootstrap replicates: technical pairs resample specimens, reference pairs resample sites",
    }}
    A["variant_level_comparability"] = (
        "All profiles of Trips 1-5 are in one nf-core/ampliseq 2.14.0 output (metadata/amplicon/README.md) and variant "
        "identifiers are MD5 digests of the exact sequence (C_recount.variant_identifier_is_md5_of_sequence), so the same "
        "sequence carries the same identifier in every campaign and run. Whether DADA2 learned error models per sequencing "
        "run is not recorded (the cluster samplesheet is not archived), so detection of rare variants can differ between "
        "runs; genus-level results are the primary comparison.")

    def summarise(df, units_a, units_b):
        res = {}
        for k in METRICS + ["genus_shared_read_share"]:
            for v in ("unrarefied", "rarefied"):
                col = f"{k}_{v}"
                d = df[col].notna()
                if d.sum() == 0:
                    continue
                res[col] = {kk: (vv if isinstance(vv, int) else r(vv) if not isinstance(vv, list) else [r(x) for x in vv]) for kk, vv in
                            cluster_boot_median(df.loc[d, col], units_a[d], units_b[d], rng_boot, a.bootstrap).items()}
        return res

    for kind, camp in (("prep_run", 3), ("trip5_aliquot", 5)):
        tk = tech[tech.kind == kind]
        tkd = tk[tk.both_at_depth]
        block = {"pairs": int(len(tk)), "specimens": int(tk.specimen.nunique()),
                 "pairs_both_at_depth": int(len(tkd)), "specimens_both_at_depth": int(tkd.specimen.nunique()),
                 "pairs_below_depth": tk[~tk.both_at_depth][["specimen", "profile_a", "reads_a", "profile_b", "reads_b"]].to_dict("records")}
        block["technical"] = summarise(tkd, tkd.specimen.to_numpy(), tkd.specimen.to_numpy())
        if kind == "prep_run":
            # T1Dr1 (Trip 2) is below depth; report its unrarefied values separately
            block["technical_unrarefied_all_pairs"] = summarise(tk, tk.specimen.to_numpy(), tk.specimen.to_numpy())
        rp = refpairs[refpairs.campaign == camp]
        block["reference"] = {}
        for cls, g in rp.groupby("class"):
            block["reference"][cls] = summarise(g, g.site_a.astype(str).to_numpy(), g.site_b.astype(str).to_numpy())

        # paired comparison: technical distance vs field-replicate distance of the same specimen
        fr = rp[rp["class"] == "i_field_replicate"]
        rows = []
        for s, g in tkd.groupby("specimen"):
            ra = meta.loc[g.profile_a.iloc[0]]
            refp = prim.get(s)
            sib = fr[(fr.profile_a == refp) | (fr.profile_b == refp)]
            if len(sib) == 0:
                continue
            row = {"specimen": s, "site": int(ra.site), "compartment": ra.compartment, "n_field_replicate_pairs": int(len(sib))}
            for k in ("bc_genus_rarefied", "bc_asv_rarefied", "jac_genus_rarefied", "bc_genus_unrarefied"):
                row[f"technical_{k}"] = float(g[k].mean())
                row[f"field_replicate_{k}"] = float(sib[k].mean())
            rows.append(row)
        paired = pd.DataFrame(rows)
        paired.to_csv(a.outdir / f"paired_technical_vs_field_replicate_{kind}.tsv", sep="\t", index=False)
        pc = {"specimens_with_field_replicates": int(len(paired)),
              "definition": "per specimen: technical distance (mean over its technical pairs) versus mean distance of the same specimen's reference profile to the other tubes of its site, campaign and compartment; Wilcoxon signed-rank (two-sided); effect size = matched-pairs rank-biserial correlation (positive = technical larger)"}
        for k in ("bc_genus_rarefied", "bc_asv_rarefied", "jac_genus_rarefied", "bc_genus_unrarefied"):
            if len(paired) < 2:
                break
            d = paired[f"technical_{k}"] - paired[f"field_replicate_{k}"]
            nz = d[d != 0]
            rk = stats.rankdata(np.abs(nz))
            wp, wm = rk[nz > 0].sum(), rk[nz < 0].sum()
            w = stats.wilcoxon(paired[f"technical_{k}"], paired[f"field_replicate_{k}"]) if len(nz) else None
            pc[k] = {"median_technical": r(paired[f"technical_{k}"].median()), "median_field_replicate": r(paired[f"field_replicate_{k}"].median()),
                     "median_difference": r(d.median()), "technical_below_field_replicate": int((d < 0).sum()),
                     "technical_above_field_replicate": int((d > 0).sum()),
                     "wilcoxon_statistic": r(w.statistic) if w else None, "wilcoxon_p": float(w.pvalue) if w else None,
                     "rank_biserial": r((wp - wm) / (wp + wm)) if (wp + wm) else None}
        block["paired_technical_vs_field_replicate"] = pc

        # alpha differences (rarefied)
        al = []
        for _, t in tkd.iterrows():
            al.append({"specimen": t.specimen, "d_richness": alpha.richness_rarefied[t.profile_b] - alpha.richness_rarefied[t.profile_a],
                       "d_shannon": alpha.shannon_rarefied[t.profile_b] - alpha.shannon_rarefied[t.profile_a]})
        al = pd.DataFrame(al)
        fra = []
        for _, t in fr.iterrows():
            fra.append({"d_richness": alpha.richness_rarefied[t.profile_b] - alpha.richness_rarefied[t.profile_a],
                        "d_shannon": alpha.shannon_rarefied[t.profile_b] - alpha.shannon_rarefied[t.profile_a]})
        fra = pd.DataFrame(fra)
        ad = {"definition": "variant richness and Shannon (natural log) at the rarefaction depth, mean over rarefactions; difference = profile_b - profile_a (prep_run: 2025 minus 2023-2024; trip5_aliquot: aliquot minus base in sort order)"}
        if len(al):
            for k in ("d_richness", "d_shannon"):
                w = stats.wilcoxon(al[k]) if len(al) > 1 else None
                ad[k] = {"median_signed": r(al[k].median()), "median_absolute": r(al[k].abs().median()),
                         "wilcoxon_p_signed": float(w.pvalue) if w else None,
                         "field_replicate_median_absolute": r(fra[k].abs().median()) if len(fra) else None}
            ad["median_richness_reference_profiles"] = r(alpha.richness_rarefied[[p for p in ref[ref.campaign == camp].profile_id]].median())
        block["alpha_differences"] = ad

        # nearest neighbour
        nk = nn[nn.kind == kind]
        nres = []
        for (s, q), g in nk.groupby(["specimen", "profile_a"]):
            best = g.loc[g.bc_genus_rarefied.idxmin()]
            c = meta.loc[best.profile_b]
            qm = meta.loc[q]
            if c.specimen == s:
                cls = "own_duplicate" if kind == "prep_run" else "own_specimen"
            elif c.site == qm.site:
                cls = "same_site_same_compartment" if c.compartment == qm.compartment else "same_site_other_compartment"
            else:
                cls = "other_site_same_compartment" if c.compartment == qm.compartment else "other_site_other_compartment"
            own = g[g.profile_b.map(meta.specimen) == s]
            rank = int((g.bc_genus_rarefied < own.bc_genus_rarefied.min()).sum() + 1) if len(own) else None
            nres.append({"specimen": s, "query": q, "nearest": best.profile_b, "bc_genus_rarefied": float(best.bc_genus_rarefied),
                         "class": cls, "rank_of_own_specimen": rank, "candidates": int(len(g))})
        nres = pd.DataFrame(nres)
        nres.to_csv(a.outdir / f"nearest_neighbour_{kind}.tsv", sep="\t", index=False)
        block["nearest_neighbour"] = {
            "definition": ("for each 2025-prepared profile, the nearest (genus-level rarefied Bray-Curtis) among all Trip 3 reference profiles of the 2023-2024 preparation"
                           if kind == "prep_run" else
                           "for each reprocessed-aliquot profile, the nearest among all Trip 5 reference profiles plus the other profiles of its own specimen"),
            "queries": int(len(nres)),
            "classes": nres["class"].value_counts().to_dict() if len(nres) else {},
            "median_rank_of_own_specimen": r(nres.rank_of_own_specimen.median()) if len(nres) else None,
        }
        A[kind] = block
    out["A_technical_variation"] = A

    # ------------------------------------------------------------------ B. blank-derived contaminant benchmark
    calls = pd.read_csv(REPO / "evidence/control-audit/trip5_primary_contaminant_calls.tsv", sep="\t", dtype=str)
    cont = calls[calls["call"] == "candidate_contaminant"].feature_id
    fidx = {f: k for k, f in enumerate(features)}
    missing = [f for f in cont if f not in fidx]
    cvec = np.zeros(len(features), bool)
    cvec[[fidx[f] for f in cont if f in fidx]] = True
    Xc = X[:, np.where(cvec)[0]]
    creads = np.asarray(Xc.sum(1)).ravel()
    cvars = np.diff(Xc.tocsr().indptr)
    md["contaminant_reads"] = creads
    md["contaminant_variants_detected"] = cvars
    md["contaminant_read_share"] = np.where(md.reads > 0, creads / np.maximum(md.reads, 1), np.nan)

    t5link = md.extraction_blank.fillna("") != ""
    def scope(rw):
        if rw.role != "biological":
            return "control"
        if rw.campaign == 5:
            return "trip5_linked_to_blank" if rw.extraction_blank else "trip5_not_linked"
        return "extrapolation_trip5_list_other_campaign"
    md["scope"] = md.apply(scope, axis=1)
    def batch(rw):
        if rw.role != "biological":
            return ""
        if rw.campaign == 5:
            return f"trip5_extraction_{rw.extraction_blank}" if rw.extraction_blank else "trip5_unlinked"
        return {"prep_2023_2024": "2023-2024 preparation (HVJY5DRX3)", "prep_2025_july": "July 2025 preparation (H2JLYDRX7)"}.get(rw.preparation, rw.preparation)
    md["batch"] = md.apply(batch, axis=1)
    benchmark = md[bio][["profile_id", "specimen", "campaign", "site", "compartment", "batch", "extraction_blank", "reads",
                         "contaminant_reads", "contaminant_variants_detected", "contaminant_read_share", "scope"]].copy()
    benchmark["campaign"] = "Trip" + benchmark.campaign.astype(int).astype(str)
    benchmark["site"] = benchmark.site.astype(int)
    benchmark.to_csv(a.outdir / "contaminant_read_share_by_profile.tsv", sep="\t", index=False, float_format="%.6g")

    # cross-check against the earlier control audit
    prev = pd.read_csv(REPO / "evidence/control-audit/trip5_removal_fraction_by_profile.tsv", sep="\t")
    chk = prev.merge(md[["profile_id", "contaminant_read_share"]], on="profile_id")
    xcheck = float(np.nanmax(np.abs(chk.candidate_contaminant_read_fraction - chk.contaminant_read_share)))

    # reproducibility of the contaminant share between the two profiles of one specimen
    share = md.set_index("profile_id").contaminant_read_share
    conc = {}
    for kind in ("prep_run", "trip5_aliquot"):
        tk = tech[tech.kind == kind]
        sa, sb = share[tk.profile_a].to_numpy(), share[tk.profile_b].to_numpy()
        ok = ~(np.isnan(sa) | np.isnan(sb))
        rho = stats.spearmanr(sa[ok], sb[ok])
        conc[kind] = {"pairs": int(ok.sum()), "spearman_rho": r(rho.statistic), "spearman_p": float(rho.pvalue),
                      "median_absolute_difference": r(np.median(np.abs(sa[ok] - sb[ok])), 5),
                      "pairs_both_above_5pct": int(((sa > .05) & (sb > .05))[ok].sum()),
                      "pairs_one_above_5pct": int(((sa > .05) ^ (sb > .05))[ok].sum())}

    def summ(g):
        x = g.contaminant_read_share.dropna()
        return pd.Series({"profiles": len(x), "median": x.median(), "q1": x.quantile(.25), "q3": x.quantile(.75), "max": x.max(),
                          "above_1pct": int((x > .01).sum()), "above_5pct": int((x > .05).sum()), "above_10pct": int((x > .10).sum())})
    b_rows = []
    sets = [("trip5_linked_to_blank", benchmark[benchmark.scope == "trip5_linked_to_blank"]),
            ("all_profiles_all_campaigns", benchmark)]
    for label, df in sets:
        for (cp, comp), g in df.groupby(["campaign", "compartment"]):
            b_rows.append({"set": label, "campaign": cp, "compartment": comp, **summ(g).to_dict()})
        for cp, g in df.groupby("campaign"):
            b_rows.append({"set": label, "campaign": cp, "compartment": "all", **summ(g).to_dict()})
        b_rows.append({"set": label, "campaign": "all", "compartment": "all", **summ(df).to_dict()})
    bsum = pd.DataFrame(b_rows)
    bsum.to_csv(a.outdir / "contaminant_read_share_summary.tsv", sep="\t", index=False, float_format="%.6g")

    # controls
    ctrl = md[eb | ntc]
    bioidx = np.where(bio)[0]
    crow = []
    for _, c in ctrl.iterrows():
        k = pid[c.profile_id]
        if c.profile_id in set(md.extraction_blank[t5link]):
            batch_prof = md.index[bio & (md.extraction_blank == c.profile_id)].to_numpy()
            bdef = f"biological profiles linked to {c.profile_id}"
        else:
            batch_prof = md.index[bio & (md.campaign == 5)].to_numpy()
            bdef = "all Trip 5 biological profiles (no extraction-day link; same Trip 5 run)"
        inb = np.asarray((X[batch_prof].sum(0) > 0)).ravel()
        row = X[k]
        shared_reads = row.multiply(inb).sum()
        bcs, _ = pair_metrics(X, np.full(len(bioidx), k), bioidx, relative=True)
        jb = int(np.argmin(bcs))
        inb_mask = np.isin(bioidx, batch_prof)
        jb2 = int(np.argmin(np.where(inb_mask, bcs, np.inf)))
        crow.append({"control_id": c.profile_id, "role": c.role, "reads": int(c.reads), "variants": int(c.variants),
                     "top_variant_share": float(c.top_variant_share),
                     "batch_definition": bdef, "batch_biological_profiles": int(len(batch_prof)),
                     "share_reads_in_variants_seen_in_batch_biological": float(shared_reads / c.reads),
                     "share_variants_seen_in_batch_biological": float(row.multiply(inb).count_nonzero() / c.variants),
                     "contaminant_read_share": float(c.contaminant_read_share),
                     "nearest_biological_profile": profiles[bioidx[jb]], "bray_curtis_nearest_biological": float(bcs[jb]),
                     "nearest_biological_in_batch": profiles[bioidx[jb2]], "bray_curtis_nearest_in_batch": float(bcs[jb2])})
    ctab = pd.DataFrame(crow)
    ctab.to_csv(a.outdir / "control_profiles.tsv", sep="\t", index=False, float_format="%.6g")

    def bpick(label, cp, comp):
        x = bsum[(bsum.set == label) & (bsum.campaign == cp) & (bsum.compartment == comp)]
        return {k: (r(v, 5) if isinstance(v, float) else int(v)) for k, v in x.drop(columns=["set", "campaign", "compartment"]).iloc[0].items()} if len(x) else None
    out["B_blank_benchmark"] = {
        "definitions": {
            "candidate_list": "351 variants called candidate_contaminant by the Trip 5 prevalence screen (evidence/control-audit/trip5_primary_contaminant_calls.tsv; 17 extraction blanks EB1-EB17 vs 217 linked biological profiles)",
            "contaminant_read_share": "reads of a profile in the 351 candidate variants / all reads of the profile (unfiltered canonical table)",
            "matching": "by variant identifier, which is the MD5 of the exact sequence in a table produced by one ampliseq run, so identifier match = sequence match",
            "extrapolation": "profiles outside Trip 5 were never compared with these blanks; their share measures only how much of their reads fall in variants that Trip 5 blanks carry",
        },
        "candidate_variants": int(len(cont)), "candidate_variants_missing_from_table": len(missing),
        "max_abs_difference_vs_control_audit_fraction": xcheck,
        "trip5_linked_profiles": int((benchmark.scope == "trip5_linked_to_blank").sum()),
        "share_concordance_between_technical_pairs": conc,
        "share_concordance_definition": "contaminant read share of the two profiles of one specimen (prep_run: 2023-2024 vs 2025 preparation; trip5_aliquot: reprocessed aliquots); a share that is reproduced across independent preparations points to specimen DNA rather than to reagent DNA of one batch",
        "top_profiles": benchmark.sort_values("contaminant_read_share", ascending=False).head(10)[["profile_id", "campaign", "compartment", "batch", "contaminant_read_share"]].assign(contaminant_read_share=lambda d: d.contaminant_read_share.round(4)).to_dict("records"),
        "summary_trip5_linked_all": bpick("trip5_linked_to_blank", "Trip5", "all"),
        "summary_all_campaigns": {cp: bpick("all_profiles_all_campaigns", cp, "all") for cp in sorted(benchmark.campaign.unique())},
        "controls": {
            "extraction_blanks_share_reads_in_batch_variants_median": r(ctab[ctab.role == "extraction_blank"].share_reads_in_variants_seen_in_batch_biological.median()),
            "extraction_blanks_share_reads_in_batch_variants_range": [r(ctab[ctab.role == "extraction_blank"].share_reads_in_variants_seen_in_batch_biological.min()),
                                                                      r(ctab[ctab.role == "extraction_blank"].share_reads_in_variants_seen_in_batch_biological.max())],
            "extraction_blanks_bc_nearest_biological_median": r(ctab[ctab.role == "extraction_blank"].bray_curtis_nearest_biological.median()),
            "extraction_blanks_bc_nearest_biological_range": [r(ctab[ctab.role == "extraction_blank"].bray_curtis_nearest_biological.min()),
                                                              r(ctab[ctab.role == "extraction_blank"].bray_curtis_nearest_biological.max())],
            "ntc_share_reads_in_batch_variants_median": r(ctab[ctab.role == "no_template_control"].share_reads_in_variants_seen_in_batch_biological.median()),
            "ntc_bc_nearest_biological_range": [r(ctab[ctab.role == "no_template_control"].bray_curtis_nearest_biological.min()),
                                                r(ctab[ctab.role == "no_template_control"].bray_curtis_nearest_biological.max())],
            "table": "results/control_profiles.tsv",
        },
    }

    # ------------------------------------------------------------------ figure
    make_figure(tech, refpairs, a.figdir)
    (a.outdir / "technical_variation.json").write_text(json.dumps(out, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")
    print("done", flush=True)


def make_figure(tech, refpairs, figdir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    col = "bc_genus_rarefied"
    classes = [("i_field_replicate", "Field\nreplicates"), ("ii_same_site_other_compartment", "Same site,\nother\ncompartment"),
               ("iii_same_site_compartment_other_campaign", "Same site,\nother\ncampaign"), ("iv_other_site_same_compartment", "Other site,\nsame\ncompartment")]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6), sharey=True)
    ink, muted, accent = "#1f2328", "#8c959f", "#c2410c"
    for ax, (kind, camp, title, tlabel) in zip(axes, (("prep_run", 3, "Trip 3: 2023-2024 vs 2025 preparation", "Same specimen,\ntwo preparations"),
                                                      ("trip5_aliquot", 5, "Trip 5: reprocessed aliquots", "Same specimen,\nreprocessed"))):
        data, labels = [], []
        t = tech[(tech.kind == kind)][col].dropna().to_numpy()
        data.append(t)
        labels.append(tlabel)
        for cls, lab in classes:
            data.append(refpairs[(refpairs.campaign == camp) & (refpairs["class"] == cls)][col].dropna().to_numpy())
            labels.append(lab)
        pos = np.arange(1, len(data) + 1)
        bp = ax.boxplot(data[1:], positions=pos[1:], widths=0.55, showfliers=False, patch_artist=True,
                        medianprops=dict(color=ink, lw=1.5), boxprops=dict(facecolor="#d0d7de", edgecolor=muted),
                        whiskerprops=dict(color=muted), capprops=dict(color=muted))
        rng = np.random.default_rng(0)
        ax.scatter(1 + rng.uniform(-0.15, 0.15, len(t)), t, s=18, color=accent, zorder=3, label="technical pair")
        if len(t):
            ax.hlines(np.median(t), 0.7, 1.3, color=ink, lw=1.5)
        ax.set_xticks(pos)
        ax.set_xticklabels([f"{lab}\n(n={len(d)})" for lab, d in zip(labels, data)], fontsize=8)
        ax.set_title(title, fontsize=10, loc="left")
        ax.set_ylim(0, 1)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Bray-Curtis dissimilarity\n(genus level, rarefied to 10,000 reads)")
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(figdir / f"technical_variation_genus_rarefied.{ext}", dpi=200)


if __name__ == "__main__":
    main()
