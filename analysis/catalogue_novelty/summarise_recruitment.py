#!/usr/bin/env python3
"""Per-run read recruitment in arm A (external desert reference) and arm B (A + catalogue genomes without a 95%
counterpart in A), and the paired difference.
Usage: summarise_recruitment.py RECRUITMENT_COUNTS_TSV SELECTION_TSV OUT_TSV
Prints the median and range of the per-run gain and a sign count; writes one row per run.
"""
import csv
import statistics
import sys
from collections import defaultdict

counts, sel, out = sys.argv[1:4]
meta = {r["run_accession"]: r for r in csv.DictReader(open(sel), delimiter="\t")}
agg = defaultdict(lambda: defaultdict(int))
for r in csv.DictReader(open(counts), delimiter="\t"):
    a = agg[r["run"]]
    a["reads_" + r["arm"]] += int(r["reads"])
    a["rec_" + r["arm"]] += int(r["recruited"])
    a["cat_" + r["arm"]] += int(r["recruited_to_catalogue_genomes"])
rows = []
for run, a in sorted(agg.items()):
    n = a["reads_A"]
    assert n == a["reads_B"]
    sa, sb = a["rec_A"] / n, a["rec_B"] / n
    rows.append({"run": run, "study": meta[run]["study_accession"], "country": meta[run]["country"],
                 "reads": n, "recruited_A": a["rec_A"], "recruited_B": a["rec_B"],
                 "share_A_pct": round(100 * sa, 3), "share_B_pct": round(100 * sb, 3),
                 "gain_pct_points": round(100 * (sb - sa), 3),
                 "fold_B_over_A": round(sb / sa, 3) if sa else "",
                 "recruited_B_to_catalogue_genomes": a["cat_B"]})
with open(out, "w") as fo:
    w = csv.DictWriter(fo, fieldnames=list(rows[0]), delimiter="\t")
    w.writeheader()
    w.writerows(rows)
g = [r["gain_pct_points"] for r in rows]
print("runs", len(rows), "median share A %.2f%% B %.2f%%; gain median %.2f (range %.2f to %.2f) percentage points; "
      "B > A in %d of %d runs" % (statistics.median(r["share_A_pct"] for r in rows),
                                  statistics.median(r["share_B_pct"] for r in rows),
                                  statistics.median(g), min(g), max(g), sum(x > 0 for x in g), len(g)))
