#!/usr/bin/env python3
"""Write genome -> subcollection for the desert genome set gathered for the proteome companion.

Usage: build_desert_sources.py LEUNG_TSV TENGGER_TSV NEGEV_TSV SPIRE_META_TSV OUT_TSV
  LEUNG_TSV      NCBI assemblies of BioProject PRJNA832417 (with header; column accession)
  TENGGER_TSV    NCBI assemblies of PRJEB60065 (no header; first column accession)
  NEGEV_TSV      NCBI assemblies of PRJEB36534 (no header; first column accession)
  SPIRE_META_TSV SPIRE genome metadata (header; columns genome, set, study)
Genome identifiers are the FASTA stems of the packed set (GCA_/GCF_ accession, spire_mag_<n>).
"""
import csv
import sys

leung, tengger, negev, spire, out = sys.argv[1:6]
rows = []
for r in csv.DictReader(open(leung), delimiter="\t"):
    rows.append((r["accession"], "leung_survey", "PRJNA832417", "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/download"))
for f, sub, bp in ((tengger, "tengger", "PRJEB60065"), (negev, "negev_crust", "PRJEB36534")):
    for line in open(f):
        acc = line.split("\t")[0].strip()
        if acc:
            rows.append((acc, sub, bp, "https://api.ncbi.nlm.nih.gov/datasets/v2/genome/download"))
for r in csv.DictReader(open(spire), delimiter="\t"):
    gid = r["genome"].replace("spire__", "", 1)  # FASTA stem in the packed set: spire_mag_<n>
    rows.append((gid, r["set"], r["study"], "https://spire.embl.de/download_file/" + gid))
seen = set()
with open(out, "w") as fo:
    fo.write("genome\tsubcollection\tstudy\tsource_url\n")
    for r in rows:
        if r[0] in seen:
            continue
        seen.add(r[0])
        fo.write("\t".join(r) + "\n")
print(len(seen), "genomes")
