"""Bake Corsica elevation tiles into compact JSON for the site.

Usage: python -I _tools/bake.py <tiles_dir> <out_dir> [<preview_dir>]

Outputs (as window.CD_CONTOURS / window.CD_POINTS globals):
  contours.js  {w, h, levels:[m...], lines:[[level_index, x0,y0,x1,y1,...], ...]}
  points.js      {w, h, p:[x,y,e, x,y,e, ...]}   e = elevation 0..255 (scaled to max)
"""
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from skimage import measure

LAT_MIN, LAT_MAX = 41.33, 43.03
LON_MIN, LON_MAX = 8.53, 9.57
LEVELS = [1] + list(range(100, 2701, 100))
SEED = 7


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def mosaic(tiles_dir: Path):
    tiles = {}
    for f in tiles_dir.glob("*.png"):
        z, x, y = map(int, re.match(r"(\d+)_(\d+)_(\d+)\.png", f.name).groups())
        tiles[(x, y)] = f
    xs = sorted({k[0] for k in tiles})
    ys = sorted({k[1] for k in tiles})
    grid = np.zeros((len(ys) * 256, len(xs) * 256), dtype=np.float32)
    for (x, y), f in tiles.items():
        rgb = np.asarray(Image.open(f).convert("RGB"), dtype=np.float32)
        elev = rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768
        r, c = (y - ys[0]) * 256, (x - xs[0]) * 256
        grid[r:r + 256, c:c + 256] = elev
    # crop to bbox in global pixel coords
    gx0, gy0 = tile_xy(LAT_MAX, LON_MIN, z)
    gx1, gy1 = tile_xy(LAT_MIN, LON_MAX, z)
    c0 = int(gx0 * 256 - xs[0] * 256)
    c1 = int(gx1 * 256 - xs[0] * 256)
    r0 = int(gy0 * 256 - ys[0] * 256)
    r1 = int(gy1 * 256 - ys[0] * 256)
    return grid[r0:r1, c0:c1]


def keep_main_island(elev):
    """Zero out land not connected to Corsica (or its big neighbours) to drop stray specks."""
    land = elev > 0
    lab, n = ndimage.label(land)
    sizes = ndimage.sum(land, lab, range(1, n + 1))
    keep = np.zeros(n + 1, bool)
    for i, s in enumerate(sizes, start=1):
        if s >= 40:  # keep islets larger than ~0.5 km²
            keep[i] = True
    out = elev.copy()
    out[land & ~keep[lab]] = -5
    return out


def main(tiles_dir, out_dir, preview_dir=None):
    elev = mosaic(Path(tiles_dir))
    elev = keep_main_island(elev)
    h, w = elev.shape
    gx0, gy0 = tile_xy(LAT_MAX, LON_MIN, 10)
    origin = [int(gx0 * 256), int(gy0 * 256)]  # crop top-left in global z10 pixels
    print(f"grid {w}x{h}, max elev {elev.max():.0f} m, origin {origin}")

    smooth = ndimage.gaussian_filter(elev, 2.4)

    # contours
    lines = []
    npts = 0
    for li, lvl in enumerate(LEVELS):
        for c in measure.find_contours(smooth, lvl):
            c = measure.approximate_polygon(c, tolerance=1.0)
            if len(c) < 4:
                continue
            length = np.sum(np.hypot(*np.diff(c, axis=0).T))
            if length < 18:
                continue
            flat = [li]
            for r, col in c:
                flat += [round(float(col)), round(float(r))]
            lines.append(flat)
            npts += len(c)
    contours = {"w": w, "h": h, "origin": origin, "zmax": float(round(elev.max())), "levels": LEVELS, "lines": lines}
    print(f"contours: {len(lines)} lines, {npts} pts")

    # points: jittered grid over land
    rng = np.random.default_rng(SEED)
    step = 8.5
    emax = float(elev.max())
    pts = []
    for gy in np.arange(step / 2, h, step):
        for gx in np.arange(step / 2, w, step):
            x = gx + rng.uniform(-step / 2.2, step / 2.2)
            y = gy + rng.uniform(-step / 2.2, step / 2.2)
            xi, yi = int(x), int(y)
            if not (0 <= xi < w and 0 <= yi < h):
                continue
            e = smooth[yi, xi]
            if e <= 3:
                continue
            pts += [round(x, 1), round(y, 1), int(min(255, max(0, e / emax * 255)))]
    points = {"w": w, "h": h, "origin": origin, "zmax": float(round(elev.max())), "p": pts}
    print(f"points: {len(pts) // 3}")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    # Written as JS globals so the pages also work when opened from file://
    (out / "contours.js").write_text("window.CD_CONTOURS=" + json.dumps(contours, separators=(",", ":")) + ";\n")
    (out / "points.js").write_text("window.CD_POINTS=" + json.dumps(points, separators=(",", ":")) + ";\n")
    for f in ("contours.js", "points.js"):
        print(f, (out / f).stat().st_size // 1024, "KB")

    if preview_dir:
        pv = Path(preview_dir)
        pv.mkdir(parents=True, exist_ok=True)
        img = Image.new("RGB", (w, h), (238, 233, 222))
        d = ImageDraw.Draw(img)
        for ln in lines:
            xy = ln[1:]
            col = (30, 30, 28) if ln[0] % 5 == 0 else (120, 118, 110)
            d.line(list(zip(xy[0::2], xy[1::2])), fill=col, width=1)
        img.save(pv / "contours.png")
        img = Image.new("RGB", (w, h), (14, 22, 38))
        d = ImageDraw.Draw(img)
        for i in range(0, len(pts), 3):
            x, y, e = pts[i:i + 3]
            r = 0.6 + e / 255 * 1.8
            v = int(120 + e / 255 * 135)
            d.ellipse([x - r, y - r, x + r, y + r], fill=(v, v, v - 10))
        img.save(pv / "points.png")


if __name__ == "__main__":
    main(*sys.argv[1:])
