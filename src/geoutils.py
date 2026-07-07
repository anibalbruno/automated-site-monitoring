"""Geo helpers: AOI loading, automatic UTM/WorldCover lookup, STAC, composites.

Site-agnostic by design: everything (UTM zone, Sentinel-2 tile, WorldCover
tile) is derived from the AOI polygon at runtime.
"""
import json
import math

import numpy as np
import rasterio
from pystac_client import Client
from rasterio.windows import from_bounds
from rasterio.warp import transform_bounds, transform_geom
from shapely.geometry import shape

STAC_URL = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"
WC_BASE = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/"
           "v200/2021/map/ESA_WorldCover_10m_2021_v200_{tile}_Map.tif")
SCL_KEEP = {4, 5, 6, 7}
BANDS = ["red", "green", "blue", "nir"]
RES = 10

WC_CLASSES = {10: "Trees", 20: "Shrubland", 30: "Grassland", 40: "Cropland",
              50: "Built-up", 60: "Bare / sparse", 70: "Snow/ice",
              80: "Water", 90: "Wetland", 95: "Mangroves", 100: "Moss/lichen"}


def load_aoi(path):
    gj = json.loads(open(path).read())
    feat = gj["features"][0] if gj.get("type") == "FeatureCollection" else gj
    geom = feat["geometry"] if "geometry" in feat else feat
    return shape(geom)  # assumed EPSG:4326


def utm_epsg(aoi):
    lon, lat = aoi.centroid.x, aoi.centroid.y
    zone = int((lon + 180) // 6) + 1
    return (32600 if lat >= 0 else 32700) + zone


def worldcover_tile(aoi):
    lon, lat = aoi.centroid.x, aoi.centroid.y
    tlat, tlon = int(math.floor(lat / 3) * 3), int(math.floor(lon / 3) * 3)
    ns = f"S{abs(tlat):02d}" if tlat < 0 else f"N{tlat:02d}"
    ew = f"W{abs(tlon):03d}" if tlon < 0 else f"E{tlon:03d}"
    return ns + ew


def search_scenes(aoi, start, end, max_cloud=40, max_scenes=6):
    """Lowest-cloud scenes from the tile with best AOI overlap."""
    cat = Client.open(STAC_URL)
    s = cat.search(collections=[COLLECTION], intersects=aoi.__geo_interface__,
                   datetime=f"{start}/{end}",
                   query={"eo:cloud_cover": {"lt": max_cloud}})
    items = list(s.items())
    if not items:
        raise RuntimeError(f"no scenes {start}..{end}")
    overlap = {}
    for it in items:
        t = it.id.split("_")[1]
        ov = shape(it.geometry).intersection(aoi).area
        overlap[t] = max(overlap.get(t, 0), ov)
    best = max(overlap, key=overlap.get)
    sel = sorted([it for it in items if it.id.split("_")[1] == best],
                 key=lambda it: it.properties["eo:cloud_cover"])[:max_scenes]
    return sel


def grid_for(aoi, epsg):
    w, s, e, n = transform_bounds("EPSG:4326", f"EPSG:{epsg}", *aoi.bounds)
    snap = lambda v, up: (math.ceil(v / RES) if up else math.floor(v / RES)) * RES
    w, s, e, n = snap(w, 0), snap(s, 0), snap(e, 1), snap(n, 1)
    shape10 = (int((n - s) / RES), int((e - w) / RES))
    transform = rasterio.transform.from_origin(w, n, RES, RES)
    return (w, s, e, n), shape10, transform


def read_window(href, bounds, out_shape, nearest=False):
    with rasterio.open(href) as src:
        win = from_bounds(*bounds, transform=src.transform)
        rs = rasterio.enums.Resampling.nearest if nearest else \
            rasterio.enums.Resampling.bilinear
        return src.read(1, window=win, out_shape=out_shape, boundless=True,
                        fill_value=0, resampling=rs)


def composite(items, bounds, shape10):
    """Median SCL-masked composite (bands, h, w) float32 with NaN."""
    stacks = []
    for it in items:
        scl = read_window(it.assets["scl"].href, bounds, shape10, nearest=True)
        valid = np.isin(scl, list(SCL_KEEP))
        layers = []
        for b in BANDS:
            arr = read_window(it.assets[b].href, bounds, shape10).astype("float32")
            arr[(arr == 0) | ~valid] = np.nan
            layers.append(arr)
        stacks.append(np.stack(layers))
    cube = np.stack(stacks)
    comp = np.nanmedian(cube, axis=0)
    valid_frac = float(np.mean(~np.isnan(comp[0])))
    return comp, valid_frac, [it.id for it in items]


def worldcover_composition(aoi, epsg, bounds, shape10, transform):
    from rasterio.vrt import WarpedVRT
    from rasterio.features import rasterize
    url = WC_BASE.format(tile=worldcover_tile(aoi))
    with rasterio.open(url) as src:
        with WarpedVRT(src, crs=f"EPSG:{epsg}", transform=transform,
                       width=shape10[1], height=shape10[0],
                       resampling=rasterio.enums.Resampling.nearest) as vrt:
            wc = vrt.read(1)
    geom_utm = transform_geom("EPSG:4326", f"EPSG:{epsg}",
                              aoi.__geo_interface__)
    mask = rasterize([(geom_utm, 1)], out_shape=shape10,
                     transform=transform).astype(bool)
    ha = RES * RES / 10_000
    comp = {}
    for code, name in WC_CLASSES.items():
        n = int(np.sum(wc[mask] == code))
        if n:
            comp[name] = round(n * ha, 1)
    return dict(sorted(comp.items(), key=lambda kv: -kv[1])), mask
