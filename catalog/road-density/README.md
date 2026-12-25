# GRIP4 road density grids

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/road-density/collection.json) · [Source repository](https://github.com/portolan-mirrors/grip4) · [Report a problem](https://github.com/portolan-mirrors/grip4/issues) · [Hosting repository](https://source.coop/portolan-mirrors/grip4)

Global road density grids that PBL derived from the GRIP4 roads: metres of road per square kilometre of land in each 5 arc-minute cell (about 8 km), for all roads and for each of the five road types, plus the land area grid they are computed against. One COG per grid, with an overview in the publisher's density classes. Read the [agent guide](AGENTS.md) before you sum cells.

## What the data describes

"Since the vector dataset is quite large, we also provide derived global road density rasters, to enable easier usage of the GRIP data" ([GLOBIO download page](https://www.globio.info/download-grip-dataset)). The grids are "global raster datasets of road density at a 5 arcminutes resolution (~8x8km)". The read-me in each zip gives the unit as "meters per km2 per cell" and the spatial reference as "WGS84, lat lon, degrees". Cells with no land are nodata (-9999); land cells with no road are 0.

## Uses and limits of use

- Mapping and modelling road pressure at a global scale, without reading the road vectors: the publisher made the grids "to enable easier usage of the GRIP data" (GLOBIO download page).
- Not for local analysis: a cell is about 8 km wide.
- The density is per km² of land in the cell, so coastal cells with little land can show very high values; multiply by the `land-area` grid to get metres of road per cell.

## Items

| Grid | Item | Upstream file | Type | Maximum | 98th percentile |
|---|---|---|---|---|---|
| [Total road density, all types combined](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/road-density/total/total.json) | `total` | `grip4_total_dens_m_km2.asc` | int32 | 330,306 | 1,131 |
| [Type 1 road density (highways)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/road-density/tp1/tp1.json) | `tp1` | `grip4_tp1_dens_m_km2.asc` | int32 | 42,789 | 112 |
| [Type 2 road density (primary roads)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/road-density/tp2/tp2.json) | `tp2` | `grip4_tp2_dens_m_km2.asc` | int32 | 93,321 | 213 |
| [Type 3 road density (secondary roads)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/road-density/tp3/tp3.json) | `tp3` | `grip4_tp3_dens_m_km2.asc` | int32 | 58,497 | 317 |
| [Type 4 road density (tertiary roads)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/road-density/tp4/tp4.json) | `tp4` | `grip4_tp4_dens_m_km2.asc` | int32 | 93,671 | 493 |
| [Type 5 road density (local roads)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/road-density/tp5/tp5.json) | `tp5` | `grip4_tp5_dens_m_km2.asc` | int32 | 228,589 | 341 |
| [Land area per 5 arc-minute cell](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/road-density/land-area/land-area.json) | `land-area` | `grip4_area_land_km2.asc` | float32 | 86 | 85 |

The density grids are integers in m/km² and the land area grid is float32 in km². Statistics are in each item's `bands`.

## Quick start

Road length in one cell near Nairobi, from the COGs, with rasterio:

```python
import rasterio
base = "https://data.source.coop/portolan-mirrors/grip4/road-density"
lon, lat = 36.82, -1.29
with rasterio.open(f"{base}/total/total.tif") as d, rasterio.open(f"{base}/land-area/land-area.tif") as a:
    density = next(d.sample([(lon, lat)]))[0]   # m of road per km2 of land
    land = next(a.sample([(lon, lat)]))[0]      # km2 of land in the cell
print(density, land, density * land / 1000, "km of road")
```

More recipes are in [AGENTS.md](AGENTS.md).

## Overviews and styles

Each density grid has an RGBA overview, `overview-<item>.tif`, in the publisher's five classes (from `GRIP4_density_m_km2.lyr` in each zip). The colours are this mirror's. Zero and nodata are transparent. Each item also carries a `renders` entry that the data browser can apply to the data COG.

| Class | Colour |
|---|---|
| above 0 to 10 m/km² | `#fff3b0` |
| 10 to 100 m/km² | `#fdbf5f` |
| 100 to 250 m/km² | `#f4733a` |
| 250 to 1,000 m/km² | `#c62a2f` |
| over 1,000 m/km² | `#5c0a2e` |

| Style | Id |
|---|---|
| Total road density, all types combined (default) | `total` |
| Type 1 road density (highways) | `tp1` |
| Type 2 road density (primary roads) | `tp2` |
| Type 3 road density (secondary roads) | `tp3` |
| Type 4 road density (tertiary roads) | `tp4` |
| Type 5 road density (local roads) | `tp5` |

## License and citation

The publisher states: "GRIP4 is provided under a Creative Commons License (CC-0) and is free to use." (GLOBIO download page). The grids are computed from all GRIP4 roads, including the roads from OpenStreetMap; attribute OpenStreetMap contributors as the `attribution` in [collection.json](collection.json) does. Cite: Meijer, J.R., Huijbregts, M.A.J., Schotten, C.G.J. and Schipper, A.M. (2018): Global patterns of current and future road infrastructure. Environmental Research Letters, 13-064006.

## Provenance

tools/fetch.py downloads the six `GRIP4_density_<grid>.zip` files of Zenodo record 6420961 (or the same files from the PBL data portal), each checked against the md5 Zenodo lists. tools/build_data.py checks that every grid is 4320 x 2160 cells of 5 arc-minutes from -180, 90, that the land area grid is the same in every zip, and that the total grid equals the sum of the five type grids within 5 m/km² in every cell; it writes each grid as a COG (rasterio, DEFLATE, 512 px tiles, average overviews, band statistics) without changing a value, and an RGBA overview in the publisher's density classes (from `GRIP4_density_m_km2.lyr`: 0 - 10, 10 - 100, 100 - 250, 250 - 1,000, > 1000 m/km²; colours chosen by this mirror).
