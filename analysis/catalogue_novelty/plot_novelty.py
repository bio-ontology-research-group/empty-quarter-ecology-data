#!/usr/bin/env python3
"""One figure: for each external collection and for all collections together, how many of the 5,438 catalogue
representatives have a 95% ANI counterpart (bar: aligned fraction >= 30% of the shorter genome; line: range from
AF >= 50% to AF >= 10%), with the share that has no counterpart written beside each bar.
Usage: plot_novelty.py SUMMARY_BY_COLLECTION_TSV OUT_PREFIX   (writes OUT_PREFIX.pdf and .png)
"""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

N_CAT = 5438
d = pd.read_csv(sys.argv[1], sep="\t")
out = sys.argv[2]
d = d.iloc[::-1].reset_index(drop=True)  # "any" at the top
fig, ax = plt.subplots(figsize=(8.4, 0.38 * len(d) + 1.3))
y = list(range(len(d)))
colors = ["#1f4e79" if c == "any" else "#5b8fc9" for c in d["collection"]]
ax.barh(y, d["matched_af30"], color=colors, height=0.6)
ax.hlines(y, d["matched_af50"], d["matched_af10"], color="black", lw=1.2)
xmax = d["matched_af10"].max()
for i, r in d.iterrows():
    ax.text(r["matched_af10"] + xmax * 0.02, i,
            "%d matched; %.2f%% without counterpart" % (r["matched_af30"], 100 * (1 - r["matched_af30"] / N_CAT)),
            va="center", fontsize=7.5)
ax.set_yticks(y)
ax.set_yticklabels(["%s (%s genomes)" % (l, "{:,}".format(g)) for l, g in zip(d["label"], d["genomes_in_collection"])],
                   fontsize=8)
ax.set_xlim(0, xmax * 2.5)
ax.set_xlabel("Catalogue representatives (of 5,438) with a 95% ANI counterpart\n"
              "bar: aligned fraction of the shorter genome ≥ 30%; line: from ≥ 50% to ≥ 10%", fontsize=8)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(out + ".pdf")
fig.savefig(out + ".png", dpi=200)
