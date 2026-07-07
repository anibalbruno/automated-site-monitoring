"""ONE COMMAND: AOI polygon in -> monitoring bulletin (PDF) out.

    python3 src/run_site_report.py --aoi examples/site.geojson \
        --label "My site" [--end YYYY-MM-DD] [--window 90] [--llm]

Pipeline (all automatic, each stage timed):
  1. AOI -> UTM zone, Sentinel-2 tile, WorldCover tile (derived at runtime)
  2. Median SCL-masked composites: current window + same window last year
  3. NDVI + interannual anomaly + WorldCover composition
  4. Narrative (rule-based; optional LLM polish via ANTHROPIC_API_KEY)
  5. One-page PDF bulletin + PNG preview + machine-readable stats JSON
"""
import argparse
import json
import time
from datetime import date, timedelta
from pathlib import Path

import numpy as np

import geoutils as G
import narrative as N
import bulletin as B

ROOT = Path(__file__).resolve().parents[1]


def ndvi_of(comp):
    red, nir = comp[0], comp[3]
    return (nir - red) / (nir + red + 1e-6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aoi", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--end", default=str(date.today()))
    ap.add_argument("--window", type=int, default=90)
    ap.add_argument("--llm", action="store_true")
    a = ap.parse_args()

    t0 = time.time(); timing = {}
    slug = Path(a.aoi).stem
    out = ROOT / "outputs" / slug; out.mkdir(parents=True, exist_ok=True)

    # 1. site setup — everything derived from the polygon
    t = time.time()
    aoi = G.load_aoi(ROOT / a.aoi if not Path(a.aoi).is_absolute() else a.aoi)
    epsg = G.utm_epsg(aoi)
    bounds, shape10, transform = G.grid_for(aoi, epsg)
    end = date.fromisoformat(a.end)
    cur = (str(end - timedelta(days=a.window)), str(end))
    prev = (str(end - timedelta(days=a.window + 365)),
            str(end - timedelta(days=365)))
    timing["site_setup"] = time.time() - t
    print(f"[{slug}] EPSG:{epsg} grid {shape10} "
          f"WorldCover tile {G.worldcover_tile(aoi)}")

    # 2. composites
    t = time.time()
    it_cur = G.search_scenes(aoi, *cur)
    comp_cur, valid_cur, ids_cur = G.composite(it_cur, bounds, shape10)
    it_prev = G.search_scenes(aoi, *prev)
    comp_prev, valid_prev, ids_prev = G.composite(it_prev, bounds, shape10)
    timing["composites"] = time.time() - t
    print(f"[{slug}] scenes cur={len(ids_cur)} prev={len(ids_prev)} "
          f"valid={valid_cur:.0%}")

    # 3. products
    t = time.time()
    composition, mask = G.worldcover_composition(aoi, epsg, bounds, shape10,
                                                 transform)
    nd_cur, nd_prev = ndvi_of(comp_cur), ndvi_of(comp_prev)
    anom = nd_cur - nd_prev
    m = mask & ~np.isnan(nd_cur) & ~np.isnan(nd_prev)
    stats = {
        "site": a.label, "epsg": epsg,
        "cur_window": f"{cur[0]} → {cur[1]}",
        "prev_window": f"{prev[0]} → {prev[1]}",
        "ndvi_mean": float(np.nanmean(nd_cur[m])),
        "ndvi_prev_mean": float(np.nanmean(nd_prev[m])),
        "anom_mean": float(np.nanmean(anom[m])),
        "pct_stress": float(np.mean(anom[m] < N.STRESS) * 100),
        "pct_improve": float(np.mean(anom[m] > N.IMPROVE) * 100),
        "composition": composition,
        "n_scenes_cur": len(ids_cur), "n_scenes_prev": len(ids_prev),
        "valid_cur": valid_cur, "scenes": {"current": ids_cur,
                                           "reference": ids_prev},
    }
    timing["products"] = time.time() - t

    # 4. narrative
    t = time.time()
    draft = N.rule_based(a.label, stats)
    text, mode = (N.llm_polish(draft, a.label) if a.llm
                  else (draft, "rule-based template"))
    timing["narrative"] = time.time() - t

    # 5. bulletin
    t = time.time()
    runtime = time.time() - t0
    B.build(out / f"bulletin_{slug}_{a.end}.pdf", a.label, stats,
            comp_cur, nd_cur, anom, mask, text, mode, runtime)
    timing["bulletin"] = time.time() - t
    timing["TOTAL"] = time.time() - t0

    stats["timing_seconds"] = {k: round(v, 1) for k, v in timing.items()}
    stats["narrative"] = text
    (out / f"stats_{a.end}.json").write_text(json.dumps(stats, indent=1))
    print(f"[{slug}] DONE in {timing['TOTAL']/60:.1f} min -> {out}")


if __name__ == "__main__":
    main()
