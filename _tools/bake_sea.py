"""Bake the sea floor and neighbouring coastlines around Corsica.

Usage: python -I _tools/bake_sea.py <tiles8_dir> <out_dir> [<preview_dir>]

Output data/sea.js -> window.CD_SEA = {
  scale, off:[dx,dy],        # z10-crop coords = z8 px * scale + off (same space as contours/points)
  levels:[0, -100, -200 ...],# 0 = coastline of land other than Corsica
  lines:[[level_index, x0,y0, x1,y1, ...], ...]   # in z8 px
}
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from skimage import measure

sys.path.insert(0, str(Path(__file__).parent))
from bake import LAT_MAX, LAT_MIN, LON_MAX, LON_MIN, tile_xy  # noqa: E402

Z = 8
SEA_LEVELS = [0, -100] + list(range(-200, -2401, -200)) + list(range(-2500, -3601, -100))


def mosaic(tiles_dir: Path):
    tiles = {}
    for f in tiles_dir.glob(f"{Z}_*.png"):
        _, x, y = map(int, re.match(r"(\d+)_(\d+)_(\d+)\.png", f.name).groups())
        tiles[(x, y)] = f
    xs = sorted({k[0] for k in tiles})
    ys = sorted({k[1] for k in tiles})
    grid = np.zeros((len(ys) * 256, len(xs) * 256), dtype=np.float32)
    for (x, y), f in tiles.items():
        rgb = np.asarray(Image.open(f).convert("RGB"), dtype=np.float32)
        grid[(y - ys[0]) * 256:(y - ys[0] + 1) * 256, (x - xs[0]) * 256:(x - xs[0] + 1) * 256] = (
            rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768)
    return grid, xs[0] * 256, ys[0] * 256  # grid + its top-left in global z8 px


def main(tiles_dir, out_dir, preview_dir=None):
    elev, gx, gy = mosaic(Path(tiles_dir))
    h, w = elev.shape

    # Corsica's own land is drawn in detail elsewhere: mask it out here.
    cx0, cy0 = tile_xy(LAT_MAX, LON_MIN, Z)
    cx1, cy1 = tile_xy(LAT_MIN, LON_MAX, Z)
    c0, c1 = int(cx0 * 256 - gx) - 2, int(cx1 * 256 - gx) + 2
    r0, r1 = int(cy0 * 256 - gy) - 2, int(cy1 * 256 - gy) + 2
    corsica = np.zeros_like(elev, bool)
    corsica[r0:r1, c0:c1] = True
    land = elev > 0
    corsica &= land

    sea = np.minimum(elev, 0)
    sea[corsica] = -1
    sea = ndimage.gaussian_filter(sea, 1.4)

    coast = np.where(land & ~corsica, 1.0, -1.0)
    coast = ndimage.gaussian_filter(coast, 0.8)

    lines, npts = [], 0
    for li, lvl in enumerate(SEA_LEVELS):
        field, level = (coast, 0.0) if lvl == 0 else (sea, lvl)
        for c in measure.find_contours(field, level):
            c = measure.approximate_polygon(c, tolerance=0.7)
            if len(c) < 3:
                continue
            if np.sum(np.hypot(*np.diff(c, axis=0).T)) < 10:
                continue
            flat = [li]
            for r, col in c:
                flat += [round(float(col)), round(float(r))]
            lines.append(flat)
            npts += len(c)

    # z10-crop coords = (global z8 px) * 4 - origin10
    ox10, oy10 = tile_xy(LAT_MAX, LON_MIN, 10)
    origin10 = (int(ox10 * 256), int(oy10 * 256))
    scale = 2 ** (10 - Z)
    off = [gx * scale - origin10[0], gy * scale - origin10[1]]
    data = {"scale": scale, "off": off, "levels": SEA_LEVELS, "lines": lines}
    print(f"sea grid {w}x{h}, depth min {elev.min():.0f} m; {len(lines)} lines, {npts} pts")

    out = Path(out_dir)
    (out / "sea.js").write_text("window.CD_SEA=" + json.dumps(data, separators=(",", ":")) + ";\n")
    print("sea.js", (out / "sea.js").stat().st_size // 1024, "KB")

    if preview_dir:
        img = Image.new("RGB", (w, h), (238, 233, 222))
        d = ImageDraw.Draw(img)
        for ln in lines:
            xy = ln[1:]
            col = (40, 40, 40) if ln[0] == 0 else (90, 120, 160)
            d.line(list(zip(xy[0::2], xy[1::2])), fill=col, width=1)
        d.rectangle([c0, r0, c1, r1], outline=(200, 80, 60))
        img.save(Path(preview_dir) / "sea.png")


if __name__ == "__main__":
    main(*sys.argv[1:])
