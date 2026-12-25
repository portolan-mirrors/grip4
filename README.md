# GRIP4, the Global Roads Inventory Project: Portolan mirror

A [Portolan](https://www.portolan-sdi.org/) catalog of [GRIP4](https://www.globio.info/download-grip-dataset), the global roads dataset of PBL Netherlands Environmental Assessment Agency (GLOBIO; Meijer et al. 2018). The publisher harmonised nearly 60 road datasets, OpenStreetMap the largest, into one network with five road types. It ships the roads as zipped file geodatabases and the road density grids as ASCII grids. This mirror holds the roads as Hilbert-sorted GeoParquet, one file per GRIP download region, with PMTiles, styles and a stac-geoparquet item index. It holds the density grids as COGs with overviews.

- Catalog: <https://data.source.coop/portolan-mirrors/grip4/catalog.json>
- Hosting page: <https://source.coop/portolan-mirrors/grip4>
- Data browser: <https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/catalog.json>
- Request: [portolan-data#48](https://github.com/portolan-sdi/portolan-data/issues/48)
- Contact: nissim@radiant.earth

| Collection | What it holds | Source |
|---|---|---|
| `roads` | one row per road feature, seven region items | `GRIP4_Region<n>_vector_fgdb.zip` on [Zenodo record 6420961](https://zenodo.org/records/6420961) |
| `road-density` | total and per-type road density (m/km²) and land area, 5 arc-minutes | `GRIP4_density_<grid>.zip` on the same record |

## Quick start

Road length by type in Africa, with DuckDB:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT GP_RTP, road_type, count(*) AS roads, round(sum(length_m) / 1000) AS km
FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/africa/africa.parquet')
GROUP BY ALL
ORDER BY GP_RTP;
```

More recipes are in the agent guides: [catalog](catalog/AGENTS.md), [roads](catalog/roads/AGENTS.md), [road density](catalog/road-density/AGENTS.md).

## Licence and citation

The publisher states, on the [GLOBIO download page](https://www.globio.info/download-grip-dataset) and in the Zenodo record description: "GRIP4 is provided under a Creative Commons License (CC-0) and is free to use." The Zenodo record's licence field says CC BY 4.0. GRIP4 also includes roads from OpenStreetMap (`GP_RSI` = 54), which are © OpenStreetMap contributors under the [ODbL](https://opendatacommons.org/licenses/odbl/1-0/). This mirror records the roads as `other` with links to CC0 1.0 and the ODbL 1.0, and `CC0-1.0` on the density grids. Every collection credits OpenStreetMap contributors in `attribution`.

Cite: Meijer, J.R., Huijbregts, M.A.J., Schotten, C.G.J. and Schipper, A.M. (2018): Global patterns of current and future road infrastructure. Environmental Research Letters, 13-064006.

The code in this repository is under the license in [LICENSE](LICENSE).

## How this mirror stays current

GRIP4 was published in 2018 and has not changed since. A new GRIP release would most likely appear as a new version of the same Zenodo concept record. The [Sync workflow](.github/workflows/sync.yml) runs every Tuesday with no person or agent involved:

1. **Probe.** `tools/sync.py` makes one request to Zenodo's API for the newest version of concept record 6420960. It compares the record id and the md5 of each file this mirror reads with [`tools/upstream.json`](tools/upstream.json). When nothing moved, the run stops and uploads nothing. It also stops when the record's licence field or its CC-0 statement changes.
2. **Rebuild.** When a file changed, the job downloads the files serially with backoff and checks their md5. It rebuilds what changed: only the rasters when only density grids moved, otherwise everything. The guards check region membership, ids, geometry types, code-list values, row counts and grid shapes, and that the total grid is the sum of the five type grids (within 5 m/km² per cell). After the guards come the PMTiles, the thumbnails, the metadata and the item indexes. A guard failure stops the run and opens an issue.
3. **Publish.** The job uploads the data, then the metadata, with the portolan-mirrors org OIDC role (no stored secrets). A separate job commits the new metadata and state to `main`.

A manual run takes `force` and `dry_run`. The [Docs check](.github/workflows/docs-check.yml) runs each Wednesday. It runs every documented query and claim check against the bucket, runs rashid on the published catalog, and compares the bucket with `main`. It opens an issue when any of them fails.

## Working on it

See [AGENTS.md](AGENTS.md) for the generators, the rebuild commands and the publish path, and [docs/conformance.md](docs/conformance.md) for the validator gate.
