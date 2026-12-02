"""Shared matplotlib style for the descriptor figures (17 cm width, vector PDF + 300 dpi PNG)."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from common import FIGURES  # noqa: E402

CM = 1 / 2.54
WIDTH = 17 * CM
# categorical slots (validated reference palette, light mode; first three pass all-pairs CVD checks)
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
GUNC_COLOURS = {"pass": BLUE, "flagged": ORANGE, "unscored": AQUA}
INK, INK2, GRID = "#191919", "#666666", "#d9d9d9"

plt.rcParams.update({
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 7, "font.family": "DejaVu Sans", "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "text.color": INK, "axes.spines.top": False,
    "axes.spines.right": False, "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "pdf.fonttype": 42, "svg.fonttype": "none", "legend.frameon": False,
})


def save(fig, stem: str):
    FIGURES.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGURES / f"{stem}.pdf", bbox_inches="tight", metadata={"CreationDate": None})
    fig.savefig(FIGURES / f"{stem}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def panel_label(ax, letter, x=-0.12, y=1.02):
    ax.text(x, y, letter, transform=ax.transAxes, fontsize=9, fontweight="bold", va="bottom", ha="left")
