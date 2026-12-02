#!/usr/bin/env python3
"""Write external_collections.tsv: one row per external genome collection with source, URL, retrieval date,
number of genome files used, archive files and their checksums.

Usage: build_collections_table.py WORK DESERT_SOURCES_TSV DESERT_ARCHIVE_SHA256_FILE OUT_TSV
  WORK  scratch folder of the run (reads WORK/ext/download_log.tsv and WORK/lists/<collection>.txt)
"""
import collections
import csv
import os
import sys

work, desert_src, desert_sha_file, out = sys.argv[1:5]

META = {
    "leung_survey": ("Global desert soil survey, Leung et al. 2025 (bioRxiv 10.1101/2025.11.29.691269)", "NCBI BioProject PRJNA832417"),
    "tengger": ("Tengger Desert MAGs", "ENA/NCBI BioProject PRJEB60065"),
    "negev_crust": ("Negev biological soil crust MAGs", "ENA/NCBI BioProject PRJEB36534"),
    "spire_hot_desert_soil": ("SPIRE v1, hot-desert soil samples", "https://spire.embl.de"),
    "spire_cold_soil_polar": ("SPIRE v1, cold and polar soil samples", "https://spire.embl.de"),
    "spire_other_soil": ("SPIRE v1, other soil samples", "https://spire.embl.de"),
    "qaidam": ("Qaidam Basin desert, Liu et al. 2025 Sci Data 10.1038/s41597-025-06085-3", "Zenodo 10.5281/zenodo.15743210"),
    "li2026": ("Deserts of Northwest China, Li et al. 2026 Sci Data 10.1038/s41597-026-08631-z", "NCBI BioProject PRJNA1532915"),
    "smag": ("SMAG soil catalogue, Ma et al. 2023 Nat Commun 10.1038/s41467-023-43000-z (all 40,039 MAGs; the 21,077 species-level set is not public)", "Zenodo 10.5281/zenodo.8223844"),
    "mfd": ("Microflora Danica medium-quality MAGs (Sereika et al.)", "Zenodo 10.5281/zenodo.15524854"),
}

sub = {r["genome"]: r["subcollection"] for r in csv.DictReader(open(desert_src), delimiter="\t")}


def stem(p):
    b = os.path.basename(p)
    for e in (".gz", ".fa", ".fna", ".fasta"):
        b = b[: -len(e)] if b.endswith(e) else b
    return b


counts = collections.Counter()
dup_named = collections.Counter()  # archive members whose name carries a copy suffix such as "bin.10 (2022:5:31 ...).fa"
lists = os.path.join(work, "lists")
for f in sorted(os.listdir(lists)):
    if not f.endswith(".txt") or f == "ours.txt":
        continue
    c = f[:-4]
    for l in open(os.path.join(lists, f)):
        l = l.strip()
        if not l:
            continue
        if c == "desert":
            s = stem(l)
            counts[sub.get(s, sub.get(s.replace("GCF_", "GCA_"), "desert_unassigned"))] += 1
        else:
            counts[c] += 1
            if " (" in os.path.basename(l):
                dup_named[c] += 1

dl = collections.defaultdict(list)
logf = os.path.join(work, "ext", "download_log.tsv")
if os.path.exists(logf):
    for l in open(logf):
        x = l.rstrip("\n").split("\t")
        if len(x) >= 6:
            dl[x[0]].append(x)
desert_sha = open(desert_sha_file).read().split()[0]

with open(out, "w") as fo:
    fo.write("collection\tdescription\tsource\tdownload_url\tretrieved\tgenome_files_used\tarchive_files\tarchive_bytes\tarchive_checksums\tnote\n")
    for c in META:
        desc, src = META[c]
        if c in dl:
            rows = dl[c]
            urls = sorted(set(r[2] for r in rows))
            url = urls[0] if len(urls) == 1 else (urls[0].rsplit("/files/", 1)[0] + "/files/<part>/content"
                                                   if "/files/" in urls[0] else urls[0])
            date = max(r[5] for r in rows)
            nfiles, nbytes = len(rows), sum(int(r[3]) for r in rows)
            md5 = "md5 of each part in download_log.tsv" if len(rows) > 1 else "md5:" + rows[0][4]
            note = ""
        elif c.startswith(("leung", "tengger", "negev", "spire")):
            url = "NCBI Datasets genome download API / https://spire.embl.de/download_file/<id>"
            date = "2026-11-22"
            nfiles, nbytes, md5 = 1, "", "sha256:" + desert_sha
            note = "retrieved for the proteome companion; packed archive desert-microtrait-20261122.tar.gz (inputs/fastas)"
        else:
            url, date, nfiles, nbytes, md5, note = "", "", 0, "", "", "not retrieved"
        if dup_named.get(c):
            note = (note + "; " if note else "") + "%d files are second copies with a date suffix in the name" % dup_named[c]
        if counts.get(c, 0) == 0 and not note:
            note = "download incomplete or not unpacked"
        fo.write("\t".join(str(x) for x in (c, desc, src, url, date, counts.get(c, 0), nfiles, nbytes, md5, note)) + "\n")
    fo.write("gtdb_r232\tGTDB release 232 species representatives\tGTDB-Tk v2.7.2 classification of the catalogue\t\t\t\t\t\t\tno new comparison; species-level assignment taken from refined_representatives.tsv\n")
print(open(out).read())
