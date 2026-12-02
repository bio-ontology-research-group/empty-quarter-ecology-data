"""Figure 2: completeness against contamination of the 5,438 representatives by GUNC chimerism status,
MIMAG completeness/contamination boundaries marked, with contig count and genome size by status."""
import numpy as np

from n01_genome_quality import load
from figstyle import plt, save, WIDTH, CM, GUNC_COLOURS, INK2, GRID, panel_label

ORDER = ["pass", "flagged", "unscored"]


def main():
    d, _ = load()
    fig = plt.figure(figsize=(WIDTH, 9 * CM))
    gs = fig.add_gridspec(
        left=0.08, right=0.99, top=0.88, bottom=0.12,
        nrows=2, ncols=3, width_ratios=[2.3, 1, 1], height_ratios=[1, 1], wspace=0.55, hspace=0.55)
    ax = fig.add_subplot(gs[:, 0])
    # draw pass first, rarer classes on top
    for s in ORDER:
        sub = d[d.gunc_status == s]
        ax.scatter(sub.Completeness, sub.Contamination, s=3, lw=0, alpha=0.55 if s == "pass" else 0.8,
                   color=GUNC_COLOURS[s], label=f"{s} {len(sub):,}", rasterized=True)
    for x in (50, 90):
        ax.axvline(x, color=INK2, lw=0.6, ls="--")
    for y in (5, 10):
        ax.axhline(y, color=INK2, lw=0.6, ls="--")
    ax.text(90.5, 10.25, "high quality", fontsize=5.5, color=INK2, va="bottom")
    ax.text(50.5, 10.25, "medium quality (MIMAG)", fontsize=5.5, color=INK2, va="bottom")
    ax.set_xlim(48, 101)
    ax.set_ylim(-0.2, 10.9)
    ax.set_xlabel("CheckM2 completeness (%)")
    ax.set_ylabel("CheckM2 contamination (%)")
    leg = ax.legend(title="GUNC", alignment="left", loc="lower left", bbox_to_anchor=(0.0, 1.0), markerscale=3, ncol=3,
                    handletextpad=0.1, columnspacing=0.6, fontsize=6.5, title_fontsize=7, borderaxespad=0.1)
    for h in leg.legend_handles:
        h.set_alpha(1)
    panel_label(ax, "a", x=-0.16, y=1.04)
    panels = [("Total_Contigs", "Contigs", True), ("Genome_Size", "Genome size (Mb)", False),
              ("Completeness", "Completeness (%)", False), ("Contamination", "Contamination (%)", False)]
    for k, (col, lab, logy) in enumerate(panels):
        a = fig.add_subplot(gs[k // 2, 1 + k % 2])
        data = [d.loc[d.gunc_status == s, col] / (1e6 if col == "Genome_Size" else 1) for s in ORDER]
        bp = a.boxplot(data, widths=0.6, patch_artist=True, showfliers=False, medianprops={"color": "white", "lw": 1.2},
                       whiskerprops={"color": INK2, "lw": 0.6}, capprops={"color": INK2, "lw": 0.6})
        for patch, s in zip(bp["boxes"], ORDER):
            patch.set_facecolor(GUNC_COLOURS[s]); patch.set_edgecolor("none")
        if logy:
            a.set_yscale("log")
        a.set_xticks([1, 2, 3]); a.set_xticklabels(ORDER, fontsize=6.5, rotation=30, ha="right", rotation_mode="anchor")
        a.set_ylabel(lab)
        a.yaxis.grid(True, color=GRID, lw=0.4); a.set_axisbelow(True)
        panel_label(a, "bcde"[k], x=-0.45)
    save(fig, "F2_genome_quality")


if __name__ == "__main__":
    main()
