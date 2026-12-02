#!/usr/bin/env python3
"""Summarise skani comparisons of the 5,438 catalogue representatives against external genome collections.

Inputs (all paths are arguments):
  --skani-dir   folder with <collection>.tsv.gz from skani_dist.sbatch (queries = catalogue genomes)
  --lists-dir   folder with <collection>.txt genome lists from prepare_genomes.sbatch (to count collection sizes)
  --desert-sources  TSV genome_file_stem -> subcollection for the packed desert set (build_desert_sources.py)
  --canonical   metadata/metagenome/canonical of the package (refined_representatives.tsv, genome_quality_flags.tsv)
  --coverm      refined_coverm_profiles.tar.gz (per-library CoverM tables) for detection counts
  --out         output folder

A catalogue genome has a counterpart in a collection when some genome of that collection has ANI >= 95% and an
aligned fraction >= AF of the shorter genome. skani reports the aligned fraction of each genome; the fraction of the
shorter genome is the larger of the two (same aligned bases, smaller denominator), so max(AF_query, AF_ref) is used.
AF thresholds 10% (the dRep setting of the catalogue), 30% (main) and 50% are reported, plus the stricter variant
that requires >= 30% of the catalogue genome itself to align.
"""
import argparse
import gzip
import io
import json
import os
import tarfile

import pandas as pd

AFS = [10, 30, 50]
MAIN_AF = 30
# display names and grouping of collections
COLL_LABEL = {
    "leung_survey": "Global desert survey (Leung et al.)",
    "tengger": "Tengger Desert (PRJEB60065)",
    "negev_crust": "Negev biocrust (PRJEB36534)",
    "spire_hot_desert_soil": "SPIRE hot-desert soil",
    "spire_cold_soil_polar": "SPIRE cold and polar soil",
    "spire_other_soil": "SPIRE other soil",
    "qaidam": "Qaidam Basin (Liu et al. 2025)",
    "li2026": "NW China deserts (Li et al. 2026)",
    "smag": "SMAG soil catalogue (Ma et al. 2023)",
    "mfd": "Microflora Danica",
}


def stem(path):
    b = os.path.basename(path)
    for ext in (".gz", ".fa", ".fna", ".fasta"):
        if b.endswith(ext):
            b = b[: -len(ext)]
    for ext in (".fa", ".fna", ".fasta"):
        if b.endswith(ext):
            b = b[: -len(ext)]
    return b


def ref_subcollection(coll, ref_file, desert_map):
    if coll != "desert":
        return coll
    s = stem(ref_file)
    if s in desert_map:
        return desert_map[s]
    # NCBI GCF/GCA twins share the number
    alt = s.replace("GCF_", "GCA_") if s.startswith("GCF_") else s.replace("GCA_", "GCF_")
    return desert_map.get(alt, "desert_unassigned")


def ncbi_stem(path):
    """li2026 FASTAs are ncbi_dataset/data/<accession>/<accession>_<asm>_genomic.fna: use the accession."""
    parts = path.split("/")
    if "ncbi_dataset" in parts:
        return parts[parts.index("data") + 1]
    return stem(path)


def load_hits(skani_dir, desert_map):
    frames = []
    for f in sorted(os.listdir(skani_dir)):
        if not f.endswith(".tsv.gz"):
            continue
        coll = f[: -len(".tsv.gz")]
        d = pd.read_csv(os.path.join(skani_dir, f), sep="\t")
        d = d.rename(columns={"Ref_file": "ref_file", "Query_file": "query_file", "ANI": "ani",
                              "Align_fraction_ref": "af_ref", "Align_fraction_query": "af_query"})
        d["mag"] = d["query_file"].map(stem)
        d["collection"] = [ref_subcollection(coll, r, desert_map) for r in d["ref_file"]]
        d["ref_genome"] = d["ref_file"].map(ncbi_stem)
        d["af_shorter"] = d[["af_ref", "af_query"]].max(axis=1)
        frames.append(d[["mag", "collection", "ref_genome", "ani", "af_query", "af_ref", "af_shorter"]])
    return pd.concat(frames, ignore_index=True)


def collection_sizes(lists_dir, desert_map):
    sizes = {}
    for f in sorted(os.listdir(lists_dir)):
        if not f.endswith(".txt") or f == "ours.txt":
            continue
        coll = f[:-4]
        for line in open(os.path.join(lists_dir, f)):
            line = line.strip()
            if line:
                c = ref_subcollection(coll, line, desert_map)
                sizes[c] = sizes.get(c, 0) + 1
    return sizes


def detection_counts(coverm_tar, min_cov_frac=0.10):
    counts = {}
    with tarfile.open(coverm_tar) as t:
        for m in t:
            if not (m.isfile() and m.name.startswith("coverage/") and m.name.endswith(".tsv")):
                continue
            d = pd.read_csv(io.TextIOWrapper(t.extractfile(m)), sep="\t")
            cf = [c for c in d.columns if c.endswith("Covered Fraction")][0]
            for g in d.loc[d[cf] >= min_cov_frac, "Genome"]:
                counts[g] = counts.get(g, 0) + 1
    return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skani-dir", required=True)
    ap.add_argument("--lists-dir", required=True)
    ap.add_argument("--desert-sources", required=True)
    ap.add_argument("--canonical", required=True)
    ap.add_argument("--coverm", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    ds = pd.read_csv(a.desert_sources, sep="\t")
    desert_map = dict(zip(ds["genome"], ds["subcollection"]))
    reps = pd.read_csv(os.path.join(a.canonical, "refined_representatives.tsv"), sep="\t")
    flags = pd.read_csv(os.path.join(a.canonical, "genome_quality_flags.tsv"), sep="\t")
    g = reps[["mag", "Completeness", "Contamination", "Genome_Size", "gtdb_r232_classification"]].merge(
        flags[["mag", "gunc_status"]], on="mag", how="left")
    lin = g["gtdb_r232_classification"].fillna("")
    rank = lambda p: lin.str.extract(r"%s__([^;]*)" % p)[0].fillna("")  # noqa: E731
    g["domain"], g["phylum"], g["gtdb_species"] = rank("d"), rank("p"), rank("s")
    g["gtdb_species_named"] = g["gtdb_species"] != ""
    g["hq"] = (g["Completeness"] >= 90) & (g["Contamination"] < 5)
    det = detection_counts(a.coverm)
    g["n_libraries_detected"] = g["mag"].map(det).fillna(0).astype(int)
    g["detection_bin"] = pd.cut(g["n_libraries_detected"], [-1, 1, 5, 20, 10 ** 6],
                                labels=["0-1", "2-5", "6-20", ">20"]).astype(str)

    hits = load_hits(a.skani_dir, desert_map)
    unknown = set(hits["mag"]) - set(g["mag"])
    assert not unknown, "query genomes not in catalogue: %s" % sorted(unknown)[:5]
    sizes = collection_sizes(a.lists_dir, desert_map)
    colls = [c for c in COLL_LABEL if c in sizes] + sorted(c for c in sizes if c not in COLL_LABEL)

    # per genome: matched flags per collection and threshold, best hit overall
    s95 = hits[hits["ani"] >= 95]
    for af in AFS:
        m = s95[s95["af_shorter"] >= af]
        for c in colls:
            g["match_af%d_%s" % (af, c)] = g["mag"].isin(m.loc[m["collection"] == c, "mag"])
        g["match_af%d_any" % af] = g["mag"].isin(m["mag"])
    mq = s95[s95["af_query"] >= MAIN_AF]
    g["match_afquery%d_any" % MAIN_AF] = g["mag"].isin(mq["mag"])
    # best hit: among pairs with af_shorter >= 10, highest ANI (ties: larger af_shorter); else best ANI overall
    h = hits.copy()
    h["eligible"] = h["af_shorter"] >= 10
    h = h.sort_values(["mag", "eligible", "ani", "af_shorter"], ascending=[True, False, False, False])
    best = h.drop_duplicates("mag")[["mag", "collection", "ref_genome", "ani", "af_query", "af_ref"]]
    best.columns = ["mag", "best_collection", "best_genome", "best_ani", "best_af_query", "best_af_ref"]
    g = g.merge(best, on="mag", how="left")
    g["novel_af%d_and_no_gtdb_species" % MAIN_AF] = ~g["match_af%d_any" % MAIN_AF] & ~g["gtdb_species_named"]

    cols = ["mag", "domain", "phylum", "gtdb_species", "Completeness", "Contamination", "gunc_status", "hq",
            "n_libraries_detected", "best_collection", "best_genome", "best_ani", "best_af_query", "best_af_ref"] + \
           ["match_af%d_any" % af for af in AFS] + ["match_afquery%d_any" % MAIN_AF] + \
           ["match_af%d_%s" % (MAIN_AF, c) for c in colls]
    g[cols].to_csv(os.path.join(a.out, "per_genome_best_hits.tsv"), sep="\t", index=False, float_format="%.4g")

    # per collection
    rows = []
    for c in colls:
        r = {"collection": c, "label": COLL_LABEL.get(c, c), "genomes_in_collection": sizes[c]}
        for af in AFS:
            n = int(g["match_af%d_%s" % (af, c)].sum())
            r["matched_af%d" % af] = n
            r["share_matched_af%d" % af] = round(n / len(g), 4)
        rows.append(r)
    r = {"collection": "any", "label": "Any collection", "genomes_in_collection": sum(sizes.values())}
    for af in AFS:
        n = int(g["match_af%d_any" % af].sum())
        r["matched_af%d" % af], r["share_matched_af%d" % af] = n, round(n / len(g), 4)
    rows.append(r)
    pd.DataFrame(rows).to_csv(os.path.join(a.out, "summary_by_collection.tsv"), sep="\t", index=False)

    # overall and by subsets
    subsets = {"all": g, "gunc_pass": g[g["gunc_status"] == "pass"], "hq_c90_x5": g[g["hq"]]}
    rows = []
    for name, d in subsets.items():
        r = {"subset": name, "genomes": len(d)}
        for af in AFS:
            n = int((~d["match_af%d_any" % af]).sum())
            r["unmatched_af%d" % af], r["share_unmatched_af%d" % af] = n, round(n / len(d), 4)
        n = int((~d["match_afquery%d_any" % MAIN_AF]).sum())
        r["unmatched_afquery%d" % MAIN_AF], r["share_unmatched_afquery%d" % MAIN_AF] = n, round(n / len(d), 4)
        r["no_gtdb_species"] = int((~d["gtdb_species_named"]).sum())
        n = int(d["novel_af%d_and_no_gtdb_species" % MAIN_AF].sum())
        r["unmatched_af%d_and_no_gtdb_species" % MAIN_AF] = n
        r["share_unmatched_af%d_and_no_gtdb_species" % MAIN_AF] = round(n / len(d), 4)
        rows.append(r)
    overall = pd.DataFrame(rows)
    overall.to_csv(os.path.join(a.out, "summary_overall.tsv"), sep="\t", index=False)

    def grouped(key, fname, min_n=1):
        rows = []
        for k, d in g.groupby(key):
            if len(d) < min_n:
                continue
            r = {key: k, "genomes": len(d)}
            for af in AFS:
                n = int((~d["match_af%d_any" % af]).sum())
                r["unmatched_af%d" % af], r["share_unmatched_af%d" % af] = n, round(n / len(d), 4)
            r["no_gtdb_species"] = int((~d["gtdb_species_named"]).sum())
            rows.append(r)
        out = pd.DataFrame(rows).sort_values("genomes", ascending=False)
        out.to_csv(os.path.join(a.out, fname), sep="\t", index=False)
        return out

    grouped("domain", "summary_by_domain.tsv")
    grouped("phylum", "summary_by_phylum.tsv")
    grouped("detection_bin", "summary_by_detection.tsv")

    res = {
        "n_catalogue": len(g),
        "match_rule": "ANI >= 95 and aligned fraction of the shorter genome (max of skani AF_query, AF_ref) >= AF",
        "main_af": MAIN_AF,
        "collections": {c: sizes[c] for c in colls},
        "overall": overall.to_dict(orient="records"),
        "by_collection": rows and pd.read_csv(os.path.join(a.out, "summary_by_collection.tsv"), sep="\t").to_dict(
            orient="records"),
        "detection_rule": "covered fraction >= 0.10 in a library (CoverM, EQ-COVERM-REFINED-v1.0.0)",
    }
    json.dump(res, open(os.path.join(a.out, "summary.json"), "w"), indent=1, default=int)
    print(overall.to_string(index=False))


if __name__ == "__main__":
    main()
