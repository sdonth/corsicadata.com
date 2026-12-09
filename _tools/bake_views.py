"""Bake mountain-focused views from the Corsica elevation grid.

Usage:
  python -I _tools/bake_views.py <tiles_dir> <out_dir> [<preview_dir>]

The site ships data/panorama.js (Monte Incudine view). ridgelines.js and the other viewpoints
are only used by the archived prototypes in _prototypes/ (not deployed).

Outputs:
  data/ridgelines.js -> window.CD_RIDGES = {n, cols, zmax, rows:[[e0..e(cols-1)], ...]}
        N-S elevation profiles (island rotated: north on the left), one per longitude slice,
        listed west -> east. e = 0..255 (scaled to zmax), -1 = sea.
  data/panorama.js   -> window.CD_PANO = {key, name, az0, az1, cols, h0, layers:[{d, a:[deg*100...]}]}
        Ridge silhouettes seen from Monte Incudine, farthest layer first. Summit positions are
        computed only for the preview images.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))
from bake import LAT_MAX, LON_MIN, keep_main_island, mosaic, tile_xy  # noqa: E402

Z = 10
N = 256 * 2 ** Z

# Well-known summits (official heights); positions snap to the local DEM maximum.
PEAKS = [
    ("Monte Cinto", 2706, 42.380, 8.945),
    ("Paglia Orba", 2525, 42.344, 8.890),
    ("Monte Rotondo", 2622, 42.217, 9.051),
    ("Monte d'Oro", 2389, 42.135, 9.110),
    ("Monte Renoso", 2352, 42.065, 9.145),
    ("Monte Incudine", 2134, 41.853, 9.207),
]

VIEWS = {
    # name: (label, lat, lon, eye height above ground m, az0, az1)
    "incudine": ("From Monte Incudine, looking north", 41.853, 9.207, 2, -42, 14),
    "corte": ("From above Corte, looking west", 42.300, 9.170, 30, 230, 320),
    "calvi": ("From Calvi, looking south-east", 42.565, 8.760, 40, 115, 195),
    "porto": ("From the Gulf of Porto, looking east", 42.262, 8.640, 3, 35, 120),
}


def grid_xy(lat, lon, origin):
    x, y = tile_xy(lat, lon, Z)
    return x * 256 - origin[0], y * 256 - origin[1]


def m_per_px(lat):
    return 40075016.686 * math.cos(math.radians(lat)) / N


def bilinear(e, x, y):
    h, w = e.shape
    x = np.clip(x, 0, w - 1.001)
    y = np.clip(y, 0, h - 1.001)
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    return (e[y0, x0] * (1 - fx) * (1 - fy) + e[y0, x0 + 1] * fx * (1 - fy)
            + e[y0 + 1, x0] * (1 - fx) * fy + e[y0 + 1, x0 + 1] * fx * fy)


def ridgelines(elev, n=64, cols=240):
    """N-S profiles at n longitudes; island rotated so north is on the left."""
    h, w = elev.shape
    sm = ndimage.gaussian_filter(np.maximum(elev, 0), 1.5)
    zmax = float(sm.max())
    rows = []
    for k in range(n):
        x = (k + 0.5) / n * w
        ys = np.linspace(0, h - 1, cols)
        e = bilinear(sm, np.full(cols, x), ys)
        land = bilinear(elev, np.full(cols, x), ys) > 0
        rows.append([int(round(v / zmax * 255)) if l else -1 for v, l in zip(e, land)])
    return {"n": n, "cols": cols, "zmax": round(zmax), "rows": rows}


def panorama(elev, origin, key, cols=720):
    label, lat, lon, eye, az0, az1 = VIEWS[key]
    ground = np.maximum(elev, 0)
    vx, vy = grid_xy(lat, lon, origin)
    mpp = m_per_px(lat)
    h0 = float(bilinear(ground, np.array([vx]), np.array([vy]))[0]) + eye
    R = 6371000 / (1 - 0.13)  # refraction-adjusted earth radius
    # distance samples (m): fine nearby, coarser far away
    ds = np.concatenate([np.arange(200, 3000, 60), np.arange(3000, 20000, 120), np.arange(20000, 120000, 250)])
    azs = np.linspace(az0, az1, cols)
    ang = np.empty((cols, ds.size), np.float32)
    for i, az in enumerate(azs):
        a = math.radians(az)
        px = vx + np.sin(a) * ds / mpp
        py = vy - np.cos(a) * ds / mpp
        hz = bilinear(ground, px, py) - ds * ds / (2 * R)
        ang[i] = np.degrees(np.arctan2(hz - h0, ds))
    bands = [600, 1500, 3000, 5000, 8000, 12000, 18000, 26000, 36000, 50000, 70000, 120000]
    layers = []
    for d in bands:
        m = ds <= d
        prof = ang[:, m].max(axis=1)
        prof = np.maximum(prof, ang[:, -1].min() - 0.5)  # sea horizon floor
        layers.append({"d": d, "a": [int(round(v * 100)) for v in prof]})
    layers.reverse()  # farthest first
    full = ang.max(axis=1)
    peaks = []
    win = 14
    for name, metres, plat, plon in PEAKS:
        px, py = grid_xy(plat, plon, origin)
        x0, y0 = int(px) - win, int(py) - win
        sub = ground[max(0, y0):y0 + 2 * win, max(0, x0):x0 + 2 * win]
        if sub.size == 0:
            continue
        iy, ix = np.unravel_index(np.argmax(sub), sub.shape)
        px, py = max(0, x0) + ix, max(0, y0) + iy
        dx, dy = (px - vx) * mpp, (vy - py) * mpp
        dist = math.hypot(dx, dy)
        az = (math.degrees(math.atan2(dx, dy)) + 360) % 360
        if az0 < 0 and az > 180:
            az -= 360
        if not (az0 <= az <= az1) or dist < 1000:
            continue
        hz = float(ground[py, px]) - dist * dist / (2 * R)
        alt = math.degrees(math.atan2(hz - h0, dist))
        col = int(round((az - az0) / (az1 - az0) * (cols - 1)))
        if alt < full[col] - 0.08:  # hidden behind a nearer ridge
            continue
        peaks.append({"name": name, "m": metres, "az": round(az, 2), "alt": round(alt, 3), "km": round(dist / 1000)})
    return {"key": key, "name": label, "az0": az0, "az1": az1, "cols": cols, "h0": round(h0),
            "layers": layers, "peaks": peaks}


def preview_pano(p, path):
    W, H = 1440, 520
    img = Image.new("RGB", (W, H), (226, 232, 238))
    d = ImageDraw.Draw(img)
    lo = min(min(l["a"]) for l in p["layers"]) / 100
    hi = max(max(l["a"]) for l in p["layers"]) / 100
    n = len(p["layers"])
    for k, l in enumerate(p["layers"]):
        t = k / max(1, n - 1)
        col = tuple(int(c0 + (c1 - c0) * t) for c0, c1 in zip((190, 200, 214), (28, 36, 52)))
        pts = [(i / (p["cols"] - 1) * W, H - (v / 100 - lo) / (hi - lo + 1e-6) * (H * 0.9)) for i, v in enumerate(l["a"])]
        d.polygon(pts + [(W, H), (0, H)], fill=col)
    for pk in p["peaks"]:
        x = (pk["az"] - p["az0"]) / (p["az1"] - p["az0"]) * W
        y = H - (pk["alt"] - lo) / (hi - lo + 1e-6) * (H * 0.9)
        d.line([(x, y - 30), (x, y - 6)], fill=(180, 60, 40))
        d.text((x + 3, y - 40), f'{pk["name"]} {pk["m"]}', fill=(120, 40, 30))
    d.text((10, 10), p["name"], fill=(20, 20, 20))
    img.save(path)


def main(tiles_dir, out_dir, preview_dir=None):
    elev = keep_main_island(mosaic(Path(tiles_dir)))
    gx0, gy0 = tile_xy(LAT_MAX, LON_MIN, Z)
    origin = (int(gx0 * 256), int(gy0 * 256))
    out = Path(out_dir)

    r = ridgelines(elev)
    (out / "ridgelines.js").write_text("window.CD_RIDGES=" + json.dumps(r, separators=(",", ":")) + ";\n")
    print("ridgelines.js", (out / "ridgelines.js").stat().st_size // 1024, "KB")

    panos = {k: panorama(elev, origin, k) for k in VIEWS}
    for k, p in panos.items():
        print(k, "h0", p["h0"], "peaks:", [(pk["name"], pk["km"]) for pk in p["peaks"]])
        if preview_dir:
            preview_pano(p, Path(preview_dir) / f"pano_{k}.png")
    # The site uses the view from Monte Incudine, without summit labels.
    ship = {k: v for k, v in panos["incudine"].items() if k != "peaks"}
    (out / "panorama.js").write_text("window.CD_PANO=" + json.dumps(ship, separators=(",", ":")) + ";\n")
    print("panorama.js", (out / "panorama.js").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main(*sys.argv[1:])
