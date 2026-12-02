"""Figure 1: assay completeness per site, campaign and compartment (replicates with each assay, 0-3).
Input: results/assay_completeness_site_campaign_compartment.tsv (written by n06_assay_survival.py)."""
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap, BoundaryNorm

from common import RESULTS, COMP_ORDER
from figstyle import plt, save, WIDTH, CM, INK2, panel_label

ASSAYS = [("amplicon", "16S amplicon profile"), ("shotgun", "Shotgun library"),
          ("ph", "Accepted pH"), ("xrf_lab", "Laboratory XRF")]
# sequential single hue (blue ramp), light to dark for 0..3 replicates
SEQ = ["#eef4fc", "#a9cbf3", "#4f96e8", "#1857a3"]


def main():
    m = pd.read_csv(RESULTS / "assay_completeness_site_campaign_compartment.tsv", sep="\t")
    rows = [(c, k) for c in range(1, 6) for k in COMP_ORDER]
    sites = np.arange(1, 61)
    cmap = ListedColormap(SEQ)
    cmap.set_bad("white")
    norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], cmap.N)
    fig, axes = plt.subplots(4, 1, figsize=(WIDTH, 19 * CM), sharex=True)
    for ax, (assay, title), letter in zip(axes, ASSAYS, "abcd"):
        A = np.full((len(rows), len(sites)), np.nan)
        for r in m.itertuples():
            A[rows.index((r.campaign, r.compartment)), r.site - 1] = getattr(r, assay)
        im = ax.imshow(np.ma.masked_invalid(A), aspect="auto", cmap=cmap, norm=norm, interpolation="none",
                       extent=(0.5, 60.5, len(rows) - 0.5, -0.5))
        # hatch cells not collected (Trip 2 sites 9-60)
        miss = np.isnan(A)
        for i, j in zip(*np.nonzero(miss)):
            ax.add_patch(plt.Rectangle((j + 0.5, i - 0.5), 1, 1, fill=False, hatch="////", lw=0,
                                       edgecolor="#bbbbbb"))
        for b in range(3, len(rows), 3):
            ax.axhline(b - 0.5, color="white", lw=1.6)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([{"Surface": "Surf.", "Subsurface": "Subsurf.", "Root-adjacent": "Root-adj."}[k]
                            for c, k in rows], fontsize=5.5)
        for c in range(5):
            ax.text(-0.075, 1 - (3 * c + 1.5) / len(rows), f"Trip {c + 1}", transform=ax.transAxes,
                    ha="right", va="center", fontsize=6.5, color=INK2)
        ax.tick_params(axis="y", length=0)
        ax.set_title(title, loc="left", fontsize=8, pad=2)
        for s in ax.spines.values():
            s.set_visible(False)
        panel_label(ax, letter, x=-0.15, y=1.0)
    axes[-1].set_xticks([1, 10, 20, 30, 40, 50, 60])
    axes[-1].set_xlabel("Primary site (1-60, along the transect)")
    cax = fig.add_axes([0.62, 0.022, 0.2, 0.01])
    cb = fig.colorbar(im, cax=cax, orientation="horizontal", ticks=[0, 1, 2, 3])
    cb.set_label("Replicates with the assay (of 3)", fontsize=6.5)
    cb.outline.set_visible(False)
    fig.text(0.16, 0.022, "Hatched: not sampled (Trip 2 visited sites 1-8)", fontsize=6.5, color=INK2)
    fig.subplots_adjust(left=0.16, right=0.99, top=0.97, bottom=0.095, hspace=0.25)
    save(fig, "F1_assay_completeness")


if __name__ == "__main__":
    main()
