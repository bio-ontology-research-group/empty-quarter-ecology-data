"""Figure 3: share of reads assigned to the catalogue per library (546 core libraries) by campaign and
compartment, relative-abundance product (CoverM 0.7.0) and Bowtie2 alignment rate.
Input: results/read_recruitment_per_library.tsv (written by n02_read_recruitment.py)."""
import numpy as np
import pandas as pd

from common import RESULTS, COMP_ORDER
from figstyle import plt, save, WIDTH, CM, BLUE, ORANGE, INK2, GRID, panel_label

PRODUCTS = [("mapped_percent", "Relative-abundance product (CoverM 0.7.0)", BLUE),
            ("bowtie2_overall_pct", "Bowtie2 alignment rate", ORANGE)]


def main():
    d = pd.read_csv(RESULTS / "read_recruitment_per_library.tsv", sep="\t")
    d = d[d.in_546_core_transect == 1]
    rng = np.random.default_rng(1)
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH, 6.5 * CM), sharey=True)
    for ax, comp, letter in zip(axes, COMP_ORDER, "abc"):
        sub = d[d.compartment == comp]
        for k, (col, lab, colr) in enumerate(PRODUCTS):
            off = -0.18 if k == 0 else 0.18
            for t in range(1, 6):
                v = sub.loc[sub.trip == t, col].dropna().values
                x = t + off + rng.uniform(-0.09, 0.09, len(v))
                ax.scatter(x, v, s=4, lw=0, color=colr, alpha=0.55, label=lab if t == 1 else None, rasterized=True)
                if len(v):
                    ax.hlines(np.median(v), t + off - 0.15, t + off + 0.15, color="#191919", lw=1.2)
        ax.set_xticks(range(1, 6))
        ax.set_xticklabels([f"Trip {t}\n(n={int((sub.trip == t).sum())})" for t in range(1, 6)], fontsize=6)
        ax.set_title(r"$\bf{" + letter + "}$   " + f"{comp} ({len(sub)} libraries)", loc="left", fontsize=8, pad=3)
        ax.yaxis.grid(True, color=GRID, lw=0.4); ax.set_axisbelow(True)
        ax.set_ylim(0, 100)
    axes[0].set_ylabel("Reads assigned to the catalogue (%)")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.04), markerscale=3)
    fig.subplots_adjust(left=0.08, right=0.99, top=0.9, bottom=0.25, wspace=0.12)
    save(fig, "F3_read_recruitment")


if __name__ == "__main__":
    main()
