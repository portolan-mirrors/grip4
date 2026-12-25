# GRIP4: Global Roads Inventory Project

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/catalog.json) · [Source repository](https://github.com/portolan-mirrors/grip4) · [Report a problem](https://github.com/portolan-mirrors/grip4/issues) · [Hosting repository](https://source.coop/portolan-mirrors/grip4)

A Portolan mirror of GRIP4, the [Global Roads Inventory Project](https://www.globio.info/download-grip-dataset) of PBL Netherlands Environmental Assessment Agency (Meijer et al. 2018): a global road network harmonised from nearly 60 source datasets, and the road density grids derived from it. The publisher ships the roads as zipped file geodatabases and the grids as ASCII grids; this mirror holds them as GeoParquet partitioned by the publisher's seven download regions, with map tiles, and as COGs.

| Collection | Id | What a row or item is |
|---|---|---|
| [GRIP4 roads](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/roads/collection.json) ([README](roads/README.md)) | `roads` | one road feature; one item per download region |
| [GRIP4 road density grids](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/road-density/collection.json) ([README](road-density/README.md)) | `road-density` | one grid: total, the five road types, land area |

Row counts are `table:row_count` on the roads collection, regenerated at every sync. Start with the [agent guide](AGENTS.md).

## Licence

The publisher states: "GRIP4 is provided under a Creative Commons License (CC-0) and is free to use." GRIP4 also includes roads from OpenStreetMap, which are © OpenStreetMap contributors under the [ODbL](https://opendatacommons.org/licenses/odbl/1-0/). This mirror records both: `other` with links to CC0 1.0 and the ODbL on the roads, `CC0-1.0` on the grids, and the OpenStreetMap credit in every `attribution`. See the [roads README](roads/README.md#licence-and-openstreetmap).

## Citation

Meijer, J.R., Huijbregts, M.A.J., Schotten, C.G.J. and Schipper, A.M. (2018): Global patterns of current and future road infrastructure. Environmental Research Letters, 13-064006. Data: [Zenodo, DOI 10.5281/zenodo.6420961](https://doi.org/10.5281/zenodo.6420961).

## How this mirror stays current

GRIP4 was published in 2018. A [scheduled workflow](https://github.com/portolan-mirrors/grip4/blob/main/.github/workflows/sync.yml) asks Zenodo once a week for the newest version of the GRIP concept record and compares the md5 of every file this mirror reads. When one moves, it rebuilds the affected data and republishes; otherwise it does nothing. See the [repository README](https://github.com/portolan-mirrors/grip4#how-this-mirror-stays-current).
