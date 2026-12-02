"""Figure 4: (a, b) share of representatives with a Latin name, only a GTDB placeholder name, or no name at
each rank, for bacteria and archaea; (c) accumulation of detected species clusters over the 546 core
libraries. Inputs: results/taxonomic_novelty_by_rank.tsv (n08) and results/species_accumulation_core546.tsv
(n07; panel c is omitted if the relative-abundance matrix was not given)."""
import pandas as pd

from common import RESULTS
from figstyle import plt, save, WIDTH, CM, BLUE, ORANGE, INK2, GRID

RANKS = ["phylum", "class", "order", "family", "genus", "species"]
SEG = [("latin", "Latin name", "#1857a3"), ("placeholder", "GTDB placeholder name", "#7fb0ee"),
       ("unnamed", "No name at this rank", "#e3e3e3")]


def main():
    t = pd.read_csv(RESULTS / "taxonomic_novelty_by_rank.tsv", sep="\t")
    t["latin"] = t.representatives - t.without_latin_name
    t["placeholder"] = t.named_with_placeholder
    acc_path = RESULTS / "species_accumulation_core546.tsv"
    has_acc = acc_path.exists()
    fig = plt.figure(figsize=(WIDTH, 7.5 * CM))
    gs = fig.add_gridspec(1, 3 if has_acc else 2, width_ratios=[1, 1, 1.25][: 3 if has_acc else 2],
                          left=0.08, right=0.99, top=0.88, bottom=0.27, wspace=0.35)
    for i, dom in enumerate(["Bacteria", "Archaea"]):
        ax = fig.add_subplot(gs[0, i])
        sub = t[t.domain == dom].set_index("rank").loc[RANKS]
        n = int(sub.representatives.iloc[0])
        left = 0
        bottom = pd.Series(0.0, index=RANKS)
        for key, lab, col in SEG:
            v = 100 * sub[key] / n
            ax.bar(range(len(RANKS)), v, bottom=bottom, color=col, width=0.75, label=lab, edgecolor="white", lw=0.5)
            bottom += v
        for j, r in enumerate(RANKS):
            pct = 100 * sub.loc[r, "unnamed"] / n
            if pct >= 1:
                ax.text(j, 101, f"{int(sub.loc[r, 'unnamed']):,}", ha="center", va="bottom", fontsize=5.5, color=INK2)
        ax.set_xticks(range(len(RANKS)))
        ax.set_xticklabels(RANKS, rotation=40, ha="right", rotation_mode="anchor", fontsize=6.5)
        ax.set_ylim(0, 108)
        ax.set_title(r"$\bf{" + "ab"[i] + "}$   " + f"{dom} ({n:,})", loc="left", fontsize=8, pad=6)
        if i == 0:
            ax.set_ylabel("Representatives (%)")
    h, l = ax.get_legend_handles_labels()
    fig.legend(h, l, loc="lower left", ncol=3, bbox_to_anchor=(0.06, -0.01), fontsize=6.5, handlelength=1)
    if has_acc:
        a = pd.read_csv(acc_path, sep="\t")
        ax = fig.add_subplot(gs[0, 2])
        for order, lab, col in [("random", "Random library order", BLUE),
                                ("campaign_1_to_5", "Campaigns in order 1-5", ORANGE)]:
            s = a[a.order == order]
            ax.fill_between(s.libraries, s.lo95, s.hi95, color=col, alpha=0.25, lw=0)
            ax.plot(s.libraries, s["mean"], color=col, lw=1.2, label=lab)
            if order == "campaign_1_to_5":
                for k, r in enumerate(s[s.campaign_boundary.astype(bool)].itertuples()):
                    ax.plot(r.libraries, r.mean, "o", ms=3, color=col)
                    ax.annotate(f"T{k + 1}", (r.libraries, r.mean), xytext=(0, -9), textcoords="offset points",
                                fontsize=5.5, color=INK2, ha="center")
        ax.set_xlabel("Core libraries added")
        ax.set_ylabel("Species clusters detected")
        ax.set_ylim(top=5438 * 1.01)
        ax.axhline(5438, color=INK2, lw=0.6, ls="--")
        ax.text(10, 5438, "5,438 in catalogue", fontsize=5.5, color=INK2, va="bottom")
        ax.yaxis.grid(True, color=GRID, lw=0.4); ax.set_axisbelow(True)
        ax.legend(loc="lower right", fontsize=6)
        ax.set_title(r"$\bf{c}$", loc="left", fontsize=8, pad=6)
    save(fig, "F4_novelty_accumulation")


if __name__ == "__main__":
    main()
