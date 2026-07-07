# Automated Site Monitoring — one polygon in, one bulletin out

![Sample bulletin](outputs/lujan_parcel/PREVIEW.png)

Most site-condition reporting is still done by hand: download imagery, mask
clouds, compute indices, make maps, write the summary, lay out the PDF.
This repository automates the entire chain. **One command, any site on
Earth, ~6 minutes:**

```bash
python3 src/run_site_report.py --aoi examples/your_site.geojson --label "Your site"
```

What comes out: a one-page PDF bulletin (true-colour snapshot, NDVI,
interannual NDVI anomaly, ESA WorldCover composition, plain-language
summary) plus a machine-readable `stats.json` — ready to schedule monthly
with `cron`.

## Portability, demonstrated

The pipeline derives everything from the input polygon at runtime — UTM
zone, Sentinel-2 tile, ESA WorldCover tile. Same command, three continents:

| Site | UTM (auto) | Runtime | Bulletin |
|---|---|---|---|
| Luján, Argentina | EPSG:32721 | 6.1 min | [PDF](outputs/lujan_parcel/) |
| Young, NSW, Australia | EPSG:32755 | 5.0 min | [PDF](outputs/nsw_farm/) |
| Story County, Iowa, USA | EPSG:32615 | 5.2 min | [PDF](outputs/iowa_field/) |

No accounts, no API keys, no bulk downloads: Sentinel-2 L2A is streamed
directly from AWS via windowed COG reads (Earth Search STAC).

## How it works

1. **Site setup** — AOI polygon → UTM zone, processing grid, data tiles.
2. **Composites** — median, SCL cloud-masked: current window (default 90
   days) + the same window one year earlier as reference.
3. **Products** — NDVI, interannual NDVI anomaly (current − reference),
   land-cover composition (ESA WorldCover 2021), per-stage timing.
4. **Narrative** — deterministic rule-based summary. Optional `--llm` flag
   polishes the wording with Claude *if* the user has set their own
   `ANTHROPIC_API_KEY` environment variable (read from the environment
   only; never stored or logged; falls back to the template).
5. **Bulletin** — single-page A4 PDF + PNG preview, assembled with
   matplotlib. Total runtime is printed on the bulletin itself.

## Method notes & limits
- NDVI anomaly compares the same calendar window across years, which
  controls for seasonality but not for weather timing within the window;
  interpretation thresholds (±0.08) are heuristic and documented in
  `src/narrative.py`.
- Land-cover composition is a 2021 static layer (ESA WorldCover) — it
  contextualises the site, it is not change detection.
- AOIs are processed on the dominant Sentinel-2 tile; parcel-scale sites
  (up to a few thousand ha) are the design target.
- In an operational engagement this runs on a schedule (cron/CI), archives
  every bulletin, and can alert on anomaly thresholds.

## Stack
Python · rasterio · pystac-client · shapely · matplotlib · Sentinel-2 L2A
(ESA/Copernicus) · ESA WorldCover 2021

## Related projects
[Land cover baseline & change monitoring](https://github.com/anibalnbruno/landcover-carbon-monitoring) ·
[Algal bloom monitoring](https://github.com/anibalnbruno/algal-bloom-monitoring)

---
**Anibal Nicolas Bruno** — Environmental Information Science · GIS & Remote
Sensing · [Upwork](https://www.upwork.com/freelancers/~01b27a4a72f03ee63f)
