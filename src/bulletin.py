"""One-page PDF bulletin: header, three map panels, composition bar,
narrative, footer. Pure matplotlib -> PDF + PNG preview."""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8.5,
                     "savefig.facecolor": "white"})
CREDIT = ("Data: Sentinel-2 L2A (ESA/Copernicus via Earth Search, AWS) · "
          "ESA WorldCover 2021 · Automated pipeline by A. N. Bruno")


def rgb_stretch(comp):
    rgb = np.stack([comp[0], comp[1], comp[2]])  # red, green, blue
    out = np.zeros_like(rgb)
    for i in range(3):
        a, b = np.nanpercentile(rgb[i], [2, 98])
        out[i] = np.clip((rgb[i] - a) / (b - a + 1e-6), 0, 1)
    return np.moveaxis(out, 0, -1)


def build(path_pdf, site, stats, comp_cur, ndvi_cur, anom, mask, narrative,
          narrative_mode, runtime_s):
    fig = plt.figure(figsize=(8.27, 11.69))  # A4
    gs = fig.add_gridspec(4, 3, height_ratios=[0.9, 3.2, 1.6, 2.0],
                          hspace=0.42, wspace=0.12,
                          left=0.06, right=0.94, top=0.965, bottom=0.045)

    # header
    axh = fig.add_subplot(gs[0, :]); axh.axis("off")
    axh.text(0, 0.78, "SITE MONITORING BULLETIN", fontsize=16,
             fontweight="bold", color="#1b5e20")
    axh.text(0, 0.40, site, fontsize=11.5)
    axh.text(0, 0.08, f"Current window: {stats['cur_window']}   ·   "
             f"Reference: {stats['prev_window']}   ·   "
             f"Generated automatically in {runtime_s/60:.1f} min",
             fontsize=8.5, color="0.35")

    # map panels
    masked = lambda a: np.where(mask, a, np.nan)
    p1 = fig.add_subplot(gs[1, 0])
    p1.imshow(rgb_stretch(comp_cur)); p1.set_title("True colour (current)")
    p2 = fig.add_subplot(gs[1, 1])
    im2 = p2.imshow(masked(ndvi_cur), cmap="YlGn", vmin=0, vmax=0.9)
    p2.set_title(f"NDVI (mean {stats['ndvi_mean']:.2f})")
    p3 = fig.add_subplot(gs[1, 2])
    im3 = p3.imshow(masked(anom), cmap="RdBu", norm=TwoSlopeNorm(0, -0.4, 0.4))
    p3.set_title(f"NDVI anomaly vs last year ({stats['anom_mean']:+.2f})")
    for p in (p1, p2, p3):
        p.set_xticks([]); p.set_yticks([])
    fig.colorbar(im2, ax=p2, fraction=0.04, pad=0.02)
    fig.colorbar(im3, ax=p3, fraction=0.04, pad=0.02)

    # composition
    axc = fig.add_subplot(gs[2, :])
    comp = stats["composition"]; names = list(comp)[:6]
    vals = [comp[n] for n in names]
    colors = {"Trees": "#1b6b34", "Grassland": "#a8d26d", "Cropland": "#e0c368",
              "Built-up": "#c2453b", "Water": "#3a7bd5"}
    axc.barh(names[::-1], vals[::-1],
             color=[colors.get(n, "#b9a08c") for n in names[::-1]])
    axc.set_title("Land cover composition (ESA WorldCover 2021, ha)",
                  loc="left", fontsize=9, fontweight="bold")
    axc.grid(axis="x", alpha=0.25)
    for sp in ("top", "right"): axc.spines[sp].set_visible(False)
    pos = axc.get_position()
    axc.set_position([0.17, pos.y0, pos.x1 - 0.17, pos.height])

    # narrative
    axn = fig.add_subplot(gs[3, :]); axn.axis("off")
    axn.text(0, 0.95, "Summary", fontsize=10, fontweight="bold",
             color="#1b5e20", va="top")
    import textwrap
    axn.text(0, 0.80, "\n".join(textwrap.wrap(narrative, 108)), fontsize=8.8,
             va="top", linespacing=1.45)
    axn.text(0, 0.02, f"Narrative: {narrative_mode} · {CREDIT}",
             fontsize=6.3, color="0.45", va="bottom")

    fig.savefig(path_pdf)
    fig.savefig(str(path_pdf).replace(".pdf", ".png"), dpi=150)
    plt.close(fig)
