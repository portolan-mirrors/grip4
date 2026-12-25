# Agent guide: GRIP4 road density grids

Read the [catalog guide](../AGENTS.md) first. Every claim here is quoted from the publisher or measured from the data.

## What an item is

One global grid of 4320 x 2160 cells, 5 arc-minutes (1/12 degree) each, from -180, 90, in WGS 84 (EPSG:4326), converted from the publisher's ASCII grid without changing a value:

| Item | Upstream file | Value |
|---|---|---|
| `total` | `grip4_total_dens_m_km2.asc` | metres of road per km² of land, all road types |
| `tp1` to `tp5` | `grip4_tp<n>_dens_m_km2.asc` | the same for road type 1 (highways) to 5 (local roads) |
| `land-area` | `grip4_area_land_km2.asc` | km² of land in the cell |

The read-me in each zip gives the unit as "meters per km2 per cell". The density grids are int32 with nodata -9999 where a cell has no land; land with no road is 0. `land-area` is float32 and 0 at sea. The build checks that `total` equals the sum of `tp1` to `tp5` in every cell, within 5 m/km² and stops otherwise.

## Recipes

Road length in a cell is density times land area. Total road length within a bounding box (Kenya's rough extent), with rasterio:

```python
import rasterio
from rasterio.windows import from_bounds

base = "https://data.source.coop/portolan-mirrors/grip4/road-density"
bounds = (33.9, -4.7, 41.9, 5.0)
with rasterio.open(f"{base}/total/total.tif") as d, rasterio.open(f"{base}/land-area/land-area.tif") as a:
    win = from_bounds(*bounds, transform=d.transform)
    dens = d.read(1, window=win, masked=True)
    land = a.read(1, window=win)
km = float((dens.filled(0) * land).sum() / 1000)
print(round(km), "km of road")
```

Do not sum or average density values directly: a cell's density is per km² of its land, so coastal cells with little land carry very high densities. The cells above 50,000 m/km² and their land area:

```python
import numpy as np
import rasterio

base = "https://data.source.coop/portolan-mirrors/grip4/road-density"
with rasterio.open(f"{base}/total/total.tif") as d, rasterio.open(f"{base}/land-area/land-area.tif") as a:
    dens, land = d.read(1), a.read(1)
high = dens > 50000
print(int(high.sum()), "cells; median land", float(np.median(land[high])), "km2;",
      "median land of all land cells", float(np.median(land[dens != -9999])), "km2")
```

Nodata in the density grids and zero in `land-area` mark the same cells: the build checks this for every grid (`mask_guard` in the build report) and stops otherwise.

## Overviews

`overview-<item>.tif` (collection assets) are 8-bit RGBA pictures in the publisher's five density classes (0 - 10, 10 - 100, 100 - 250, 250 - 1,000 and over 1,000 m/km², from `GRIP4_density_m_km2.lyr`). They are for maps only: read values from the data COGs.
