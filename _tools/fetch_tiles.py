"""Download AWS Terrain Tiles (terrarium) for a bounding box.

Usage: python -I fetch_tiles.py <out_dir> [z lat_min lat_max lon_min lon_max]
Defaults cover Corsica at z10.
"""
import math
import sys
import urllib.request
from pathlib import Path

URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def tile_xy(lat, lon, z):
    n = 2 ** z
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def main(out_dir, z=10, lat_min=41.33, lat_max=43.03, lon_min=8.53, lon_max=9.57):
    out_dir = Path(out_dir)
    z = int(z)
    lat_min, lat_max, lon_min, lon_max = map(float, (lat_min, lat_max, lon_min, lon_max))
    out_dir.mkdir(parents=True, exist_ok=True)
    x0, y0 = tile_xy(lat_max, lon_min, z)
    x1, y1 = tile_xy(lat_min, lon_max, z)
    xs = range(int(x0), int(x1) + 1)
    ys = range(int(y0), int(y1) + 1)
    print(f"z{z} x {xs.start}-{xs.stop - 1}  y {ys.start}-{ys.stop - 1}")
    for x in xs:
        for y in ys:
            dest = out_dir / f"{z}_{x}_{y}.png"
            if dest.exists():
                continue
            urllib.request.urlretrieve(URL.format(z=z, x=x, y=y), dest)
            print("got", dest.name)


if __name__ == "__main__":
    main(*sys.argv[1:])
