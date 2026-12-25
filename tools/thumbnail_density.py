"""Render catalog/road-density/thumbnail.png from the total density overview.

Adapted from portolan-mirrors/glw4 (tools/make_thumbnail.py). The frame is
1024 x 683 px (3:2) in Web Mercator over the Esri World Light Gray canvas,
coloured with the overview's RGBA pixels and nearest-neighbour resampling.
The render fails when less than a tenth of the frame is coloured, and the
previous thumbnail stays.

    python tools/thumbnail_density.py --data-dir ../grip4-work/publish

Run tools/make_catalog.py again afterwards so file:size and file:checksum
follow the new image.
"""
from __future__ import annotations

import math
import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

W, H = 1024, 683
R = 6378137.0
MAX_LAT = 85.0511
BASEMAP = """<GDAL_WMS><Service name="TMS"><ServerUrl>https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/${z}/${y}/${x}</ServerUrl></Service>
<DataWindow><UpperLeftX>-20037508.34</UpperLeftX><UpperLeftY>20037508.34</UpperLeftY><LowerRightX>20037508.34</LowerRightX><LowerRightY>-20037508.34</LowerRightY><TileLevel>15</TileLevel><TileCountX>1</TileCountX><TileCountY>1</TileCountY><YOrigin>top</YOrigin></DataWindow>
<Projection>EPSG:3857</Projection><BlockSizeX>256</BlockSizeX><BlockSizeY>256</BlockSizeY><BandsCount>3</BandsCount></GDAL_WMS>"""
MIN_COVER = 0.1


def merc(lon: float, lat: float) -> tuple[float, float]:
    lat = max(-MAX_LAT, min(MAX_LAT, lat))
    return R * math.radians(lon), R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def bounds(lon: float, lat: float, width: float) -> list[float]:
    """The frame in EPSG:3857, kept inside the Web Mercator square."""
    cx, cy = merc(lon, lat)
    half_w = R * math.radians(width) / 2
    half_h = half_w * H / W
    edge = R * math.pi
    if half_w > edge or half_h > edge:
        raise SystemExit(f"a {width} degree frame is wider than the Web Mercator world")
    cx = max(-edge + half_w, min(edge - half_w, cx))
    cy = max(-edge + half_h, min(edge - half_h, cy))
    return [cx - half_w, cy - half_h, cx + half_w, cy + half_h]


def warp(path: str, b: list[float], alg: str, tmp: Path) -> np.ndarray:
    """Warp ``path`` into the frame with the gdalwarp CLI: (bands, H, W) in EPSG:3857.

    gdalwarp reads the source overview level that fits the frame, which keeps
    the basemap read to a few tiles.
    """
    out = tmp / f"{Path(path).stem}-frame.tif"
    env = dict(os.environ, GDAL_DEFAULT_WMS_CACHE_PATH=str(tmp / "wmscache"))
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857",
                    "-te", *map(str, b), "-ts", str(W), str(H), "-r", alg,
                    path, str(out)], check=True, cwd=tmp, env=env)
    with rasterio.open(out) as ds:
        return ds.read()


def render(overview: Path, out: Path, lon: float, lat: float, width: float) -> float:
    b = bounds(lon, lat, width)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        wms = tmp / "basemap.xml"
        wms.write_text(BASEMAP)
        base = warp(str(wms), b, "bilinear", tmp).transpose(1, 2, 0).astype(np.float32)
        pic = warp(str(overview.resolve()), b, "near", tmp).transpose(1, 2, 0).astype(np.float32)
    alpha = pic[..., 3:4] / 255
    img = base * (1 - alpha) + pic[..., :3] * alpha
    cover = float((alpha[..., 0] > 0).mean())
    if cover < MIN_COVER:
        raise SystemExit(f"{overview}: only {cover:.0%} of the frame is coloured; "
                         "keeping the previous thumbnail")
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img.astype(np.uint8)).save(out, optimize=True)
    return cover


# Centre longitude, centre latitude and width in degrees: Europe, North Africa
# and the Middle East, where the density classes all show.
FRAME = (25.0, 38.0, 70.0)
ROOT = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, required=True)
    a = ap.parse_args()
    out = ROOT / "catalog" / "road-density" / "thumbnail.png"
    cover = render(a.data_dir / "road-density" / "overview-total.tif", out, *FRAME)
    print(f"{out}: {cover:.0%} coloured")
