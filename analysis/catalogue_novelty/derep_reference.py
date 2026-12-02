#!/usr/bin/env python3
"""Greedy 95% ANI dereplication for the Part 2 read-recruitment references.

Usage: derep_reference.py TRIANGLE_EDGES GENOME_LIST SIZES_TSV OUT_REPS [--min-af 30]
  TRIANGLE_EDGES  skani triangle -E output (Ref_file Query_file ANI Align_fraction_ref Align_fraction_query ...)
  GENOME_LIST     the genome files that went into skani triangle (one per line)
  SIZES_TSV       genome file <TAB> assembly length (bp); larger genomes are taken as representatives first
  OUT_REPS        representative genome files, one per line
Two genomes are joined when ANI >= 95 and the aligned fraction of the shorter genome (max of the two skani AFs) >= min-af.
Greedy: genomes in decreasing length; a genome becomes a representative unless it is joined to an earlier representative.
"""
import argparse
import collections
import gzip

ap = argparse.ArgumentParser()
ap.add_argument("edges"); ap.add_argument("genomes"); ap.add_argument("sizes"); ap.add_argument("out")
ap.add_argument("--min-af", type=float, default=30)
a = ap.parse_args()
genomes = [l.strip() for l in open(a.genomes) if l.strip()]
size = {}
for l in open(a.sizes):
    f, n = l.rstrip("\n").split("\t")
    size[f] = int(n)
nb = collections.defaultdict(set)
op = gzip.open if a.edges.endswith(".gz") else open
with op(a.edges, "rt") as fh:
    head = fh.readline().rstrip("\n").split("\t")
    i = {k: head.index(k) for k in ("Ref_file", "Query_file", "ANI", "Align_fraction_ref", "Align_fraction_query")}
    for l in fh:
        x = l.rstrip("\n").split("\t")
        if float(x[i["ANI"]]) >= 95 and max(float(x[i["Align_fraction_ref"]]), float(x[i["Align_fraction_query"]])) >= a.min_af:
            nb[x[i["Ref_file"]]].add(x[i["Query_file"]]); nb[x[i["Query_file"]]].add(x[i["Ref_file"]])
reps, covered = [], set()
for g in sorted(genomes, key=lambda g: (-size.get(g, 0), g)):
    if g in covered:
        continue
    reps.append(g)
    covered.add(g)
    covered |= nb[g]
open(a.out, "w").write("\n".join(reps) + "\n")
print(len(genomes), "genomes ->", len(reps), "representatives")
