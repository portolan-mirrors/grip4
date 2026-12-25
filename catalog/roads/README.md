# GRIP4 roads

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/roads/collection.json) · [Source repository](https://github.com/portolan-mirrors/grip4) · [Report a problem](https://github.com/portolan-mirrors/grip4/issues) · [Hosting repository](https://source.coop/portolan-mirrors/grip4)

The road network of GRIP4, the [Global Roads Inventory Project](https://www.globio.info/download-grip-dataset) of PBL Netherlands Environmental Assessment Agency: road centrelines from nearly 60 government, research, UN and volunteered datasets (OpenStreetMap the largest), harmonised to five road types with surface, seasonal access, country and source attributes. One GeoParquet per GRIP download region, with map tiles of all regions. Part of the data is from OpenStreetMap under the ODbL: read the licence notes in the [agent guide](AGENTS.md) before you redistribute it.

## What the data describes

The publisher describes GRIP as follows: "The Global Roads Inventory Project (GRIP) dataset was developed to provide a more recent and consistent global roads dataset for use in global environmental and biodiversity assessment models like GLOBIO." It "is mainly aimed at providing a roads dataset that is easily usable for scientific global environmental and biodiversity modelling projects", and "The UNSDI-Transportation datamodel was applied for harmonization of the individual source datasets" ([GLOBIO download page](https://www.globio.info/download-grip-dataset)). The paper says that "In the Global Roads Inventory Project we gathered, harmonized and integrated nearly 60 geospatial datasets on road infrastructure into a global roads dataset" ([Zenodo record](https://zenodo.org/records/6420961)).

This mirror holds GRIP4, version `Version 4 - 2018` on Zenodo ([DOI 10.5281/zenodo.6420961](https://doi.org/10.5281/zenodo.6420961)), one row per road feature of the regional file geodatabases. The row count is `table:row_count` in [collection.json](collection.json), and the length of every row is `length_m`; both come from the data and are regenerated at every sync.

## Uses and limits of use

- Global environmental and biodiversity modelling, the publisher's stated aim: GRIP "is mainly aimed at providing a roads dataset that is easily usable for scientific global environmental and biodiversity modelling projects" (GLOBIO download page).
- Not for routing: "The dataset is not suitable for navigation." (GLOBIO download page).
- Repeated geometries: 273,170 rows (1.06 %, 308,100 km) are extra copies of a geometry that another row already has, most of them in `north-america` (187,795) and `middle-east-central-asia` (58,852); 14,005 geometries are in two region files. Summed lengths count them more than once; the [agent guide](../AGENTS.md) shows how to deduplicate. The build counts them at every sync.
- The sources describe different years (`GP_RSY`) and have different detail, so road density differences between countries partly reflect the sources.

## Licence and OpenStreetMap

The publisher states: "GRIP4 is provided under a Creative Commons License (CC-0) and is free to use." ([GLOBIO download page](https://www.globio.info/download-grip-dataset); the Zenodo record description says the same, while the record's licence field reads CC BY 4.0). The publisher also says that "GRIP4 is based on many different sources (including OpenStreetMap) and to the best of our ability we have verified their public availability". OpenStreetMap data is © OpenStreetMap contributors and is available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/) ([copyright page](https://www.openstreetmap.org/copyright)). The roads with `GP_RSI` = 54 come from OpenStreetMap; the [agent guide](AGENTS.md) has the query for their share. This mirror therefore records the licence as `other`, with a `license` link to each of CC0 1.0 and the ODbL 1.0: treat the OpenStreetMap-derived roads as ODbL (attribute OpenStreetMap contributors, and share a derived database under the ODbL), and the rest under the publisher's CC0 statement. This is not legal advice.

## Partitions

One item per GRIP download region, the regional files the publisher ships. Each item's `data` asset is that region's GeoParquet; [items.parquet](https://data.source.coop/portolan-mirrors/grip4/roads/items.parquet) indexes them all.

| Region | Name | Item | Rows | Size |
|---|---|---|---|---|
| 1 | [North America](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/roads/north-america/north-america.json) | `north-america` | 5,360,526 | 662 MB |
| 2 | [Central and South America](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/roads/central-south-america/central-south-america.json) | `central-south-america` | 3,083,547 | 461 MB |
| 3 | [Africa](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/roads/africa/africa.json) | `africa` | 1,532,578 | 227 MB |
| 4 | [Europe](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/roads/europe/europe.json) | `europe` | 8,786,966 | 1,306 MB |
| 5 | [Middle East and Central Asia](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/roads/middle-east-central-asia/middle-east-central-asia.json) | `middle-east-central-asia` | 1,354,055 | 132 MB |
| 6 | [South and East Asia](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/roads/south-east-asia/south-east-asia.json) | `south-east-asia` | 5,244,510 | 673 MB |
| 7 | [Oceania](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/grip4/roads/oceania/oceania.json) | `oceania` | 396,271 | 57 MB |

## Quick start

Road length by type in Africa, in kilometres, with DuckDB:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT GP_RTP, road_type, count(*) AS roads, round(sum(length_m) / 1000) AS km
FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/africa/africa.parquet')
GROUP BY ALL
ORDER BY GP_RTP;
```

Recipes for one country, every region at once, a bounding box and the OpenStreetMap share are in [AGENTS.md](AGENTS.md).

## Columns

The upstream columns keep the publisher's names (`GP_*`, from the UNSDI-T attributes); the descriptions come from the publisher's [code list](https://zenodo.org/api/records/6420961/files/GRIP4_AttributeDescription.xlsx/content). The label columns are added by this mirror.

| Column | Type | Description |
|---|---|---|
| `OBJECTID` | int64 | Feature id from the regional file geodatabase. Unique within a region file only: every region numbers its rows from 1. |
| `GP_RTP` | int32 | RoadType (UNSDI-T FCLASS): 1 highways, 2 primary, 3 secondary, 4 tertiary, 5 local roads; decoded in `road_type`; the codes are listed in the collection README. |
| `GP_REX` | int32 | RoadExistence (UNSDI-T OpStatus): 1 open, 2 restricted, 3 closed, 4 under construction/repair, 0 unspecified; decoded in `road_existence`; the codes are listed in the collection README. |
| `GP_RAV` | int32 | RoadAvailability (UNSDI-T IsSeasonal): 1 yes (seasonal access), 2 no (all year access), 0 unspecified; decoded in `road_availability`; the codes are listed in the collection README. |
| `GP_RRG` | int32 | RoadRegion: one of the publisher's 25 analysis regions (24 occur); decoded in `road_region`; the codes are listed in the collection README. |
| `GP_RCY` | int32 | RoadCountry (UNSDI-T Adm0_code): the ISO 3166-1 numeric country code, named in the country sheet of the publisher's code list (the `code-list` asset); 891 and null also occur and are not in it; decoded in `country`. |
| `GP_RSE` | int32 | RoadSurface (UNSDI-T SrfTpe): 1 paved, 2 gravel, 3 dirt/sand, 4 steel, 5 wood, 6 grass, 0 unspecified; -999, 254 and null also occur and are not in the code list; decoded in `road_surface`; the codes are listed in the collection README. |
| `GP_RSI` | int32 | RoadSourceId: the source dataset of the road, one of the 53 sources in the publisher's code list (54 = OpenStreetMap); 8 and null also occur and are not in it; decoded in `source_name`; the codes are listed in the collection README. |
| `GP_RSY` | int32 | RoadYear: the year the source dataset describes (YYYY); 0 unspecified. |
| `gp_gripreg` | int16 | The GRIP download region (1 to 7) the road belongs to; equals the item's `grip:region`. |
| `Shape_Length` | float64 | Length from the file geodatabase, in degrees of the WGS 84 coordinates, not metres; use `length_m`. |
| `length_m` | float64 | Added by this mirror: geodesic length on the WGS 84 ellipsoid, in metres (DuckDB ST_Length_Spheroid of the geometry). |
| `road_type` | string | Added by this mirror: the code list description of `GP_RTP`. |
| `road_existence` | string | Added by this mirror: the code list description of `GP_REX`. |
| `road_availability` | string | Added by this mirror: the code list description of `GP_RAV`. |
| `road_region` | string | Added by this mirror: the code list name of `GP_RRG`. |
| `road_surface` | string | Added by this mirror: the code list description of `GP_RSE`; null for values the code list does not have (-999, 254, null). |
| `country` | string | Added by this mirror: the country name the code list gives for `GP_RCY`; null for codes it does not list. |
| `source_name` | string | Added by this mirror: the source name the code list gives for `GP_RSI` (`OpenStreetmap (OSM)` for 54); null for codes it does not list (8, null). |
| `source_category` | string | Added by this mirror: the code list category of the source: GOV, Research, NGO, UN, VMAP or VGI (OpenStreetMap); null where `source_name` is. |
| `geometry` | binary | Road centreline, MULTILINESTRING in WGS 84 longitude/latitude (OGC:CRS84). |
| `bbox` | struct | Added by this mirror: the feature's bounding box, the GeoParquet 1.1 covering column. |

### Road type (GP_RTP)

| Code | Description | Rows |
|---|---|---|
| 0 | Unspecified | 0 |
| 1 | Highways | 573,396 |
| 2 | Primary roads | 788,727 |
| 3 | Secondary roads | 1,386,948 |
| 4 | Tertiary roads | 3,460,269 |
| 5 | Local roads | 19,549,113 |

### Road surface (GP_RSE)

| Code | Description | Rows |
|---|---|---|
| 0 | Unspecified | 12,742,517 |
| 1 | Paved | 9,334,872 |
| 2 | Gravel | 1,458,674 |
| 3 | Dirt/Sand | 2,215,702 |
| 4 | Steel | 1 |
| 5 | Wood | 9 |
| 6 | Grass | 50 |
| -999 | not in the code list | 12 |
| 254 | not in the code list | 1,549 |
| null | not in the code list | 5,067 |

### Road existence (GP_REX)

| Code | Description | Rows |
|---|---|---|
| 0 | Unspecified | 989,748 |
| 1 | Open | 24,754,312 |
| 2 | Restricted | 14,381 |
| 3 | Closed | 12 |
| 4 | Under Construction/Repair | 0 |

### Seasonal access (GP_RAV)

| Code | Description | Rows |
|---|---|---|
| 0 | Unspecified | 7,381,621 |
| 1 | Yes ( = seasonal access) | 2,947,757 |
| 2 | No ( = all year access) | 15,429,075 |

### Analysis region (GP_RRG)

| Code | Description | Rows |
|---|---|---|
| 1 | Canada | 136,556 |
| 2 | USA | 5,223,970 |
| 3 | Mexico | 1,137,754 |
| 4 | Central America & Caribbean | 414,908 |
| 5 | Brazil | 549,643 |
| 6 | Rest of South America | 981,242 |
| 7 | North Africa | 320,268 |
| 8 | West Africa | 501,830 |
| 9 | East Africa | 429,211 |
| 10 | Southern Africa | 281,269 |
| 11 | Western Europe | 6,924,363 |
| 12 | Central Europe | 1,038,589 |
| 13 | Turkey | 824,014 |
| 14 | Ukraine Region | 158,386 |
| 15 | STANs | 224,177 |
| 16 | Russia & Caucasus | 159,748 |
| 17 | Middle East | 811,744 |
| 18 | South Asia | 962,833 |
| 19 | Korea Region | 281,472 |
| 20 | China Region | 1,340,100 |
| 21 | South East Asia | 624,452 |
| 22 | Indonesia | 589,935 |
| 23 | Japan | 1,445,718 |
| 24 | Oceania | 396,271 |
| 25 | Greenland | 0 |

### Sources (GP_RSI)

The code list also gives the URL of each source.

| GP_RSI | Source | Category | Rows |
|---|---|---|---|
| 54 | OpenStreetmap (OSM) | VGI | 16,549,876 |
| 66 | US Census Bureau | GOV | 4,900,931 |
| 52 | Instituto Nacional de Estadística Geografía e Informática (INEGI) | GOV | 1,137,754 |
| 40 | World Resources Institute Global Forest Watch (WRI-GFW) | Research | 249,916 |
| 39 | UN World Food Programme Vulnerability Analysis and Mapping (WFP-VAM) | UN | 201,575 |
| 33 | UN Joint Logistics Center field data (UNJLC) | UN | 200,153 |
| 29 | SINICA Academy | Research | 198,337 |
| 5 | CGIAR International Center for Tropical Agriculture (CIAT) | Research | 178,740 |
| 20 | Instituto Geográfico Agustin Codazzi (IGAC) | GOV | 177,237 |
| 22 | National Informatics Center | GOV | 167,124 |
| 60 | United Nations Environment Programme (UNEP) | UN | 126,466 |
| 38 | Vector Map of the World level 1 (VMAP1) | VMAP | 109,034 |
| 42 | Land Information New Zealand (LINZ) | GOV | 105,731 |
| 10 | Geographic Information Support Team portal (GIST) | Research | 97,382 |
| 51 | Local Government Engineering Department Bangladesh (LGED) | GOV | 95,435 |
| 1 | AIT Geoinformatics Center | Research | 93,557 |
| 21 | CGIAR International Rice Research Institute (IRRI) | Research | 59,540 |
| 11 | UN Economic and Social Commission for Asia and the Pacific (ESCAP) | UN | 59,440 |
| 2 | Comisión Centroamericana de Ambiente y Desarrollo (CCAD) | Research | 51,636 |
| 9 | Eurogeographics | GOV | 41,504 |
| 59 | Le Comité National de Télédétection et d'Informations Géographiques (CNTIG) | GOV | 39,871 |
| 37 | Vector Map of the World level 0 (VMAP0) | VMAP | 38,740 |
| 30 | The Nature Conservancy (TNC) | NGO | 34,502 |
| 16 | International Steering Committee for Global Mapping | NGO | 34,215 |
| 44 | Instituto Geográfico Nacional Peru (IGN) | GOV | 34,045 |
| 48 | Israel Ministry of the Environment (SVIVA) | GOV | 32,798 |
| 28 | Qatar Center for GIS | GOV | 31,819 |
| 7 | Department of Water Affairs and Forestry (DWAF) | GOV | 31,774 |
| 32 | UN Development Programme (UNDP) | UN | 31,569 |
| 35 | Clearinghouse National de Datos Geograficos | GOV | 29,691 |
| 49 | South-Eastern Europe Mine Action Coordination Council (ITF) | NGO | 27,496 |
| 27 | Office Of Spatial Data Management (OSDM) | GOV | 27,338 |
| 18 | Instituto Brasileiro de Geografia e Estatística (IBGE) | GOV | 27,280 |
| 4 | Geographic Information Systems and Remote Sensing Regional Outreach Center (CGISNUR) | NGO | 22,944 |
| 34 | University of Papua New Guinea (UPNG) | Research | 22,723 |
| 57 | Google Foundation mapmaker export | NGO | 21,705 |
| 63 | Pacific Data Center (PDC) | NGO | 21,498 |
| 55 | Intergovernmental Authority on Development (IGAD) | Research | 21,488 |
| 64 | United Nations Stabilization Mission in Haiti (MINUSTAH) | UN | 13,974 |
| 17 | Humanitarian Information Center - Afghanistan Information Management Service (HIC-AIMS) | UN | 13,902 |
| 26 | Natural Resources Canada Government | GOV | 10,986 |
| 65 | La Secretaría del Ambiente (SEAM) | GOV | 10,117 |
| 24 | Public Works Department Malaysia (PWDM) | GOV | 10,014 |
| 45 | Institut Geographique du Burundi (IGEBU) | GOV | 8,955 |
| 41 | Yemen Ministry of Public Health and Population (MPH) | GOV | 8,165 |
| 31 | UMD Fire Information for Resource Management System (FIRMS) | Research | 7,252 |
| 61 | Department Surveyor General (DSG) | GOV | 5,920 |
| 19 | International Centre for Integrated Mountain Development (ICIMOD) | Research | 4,484 |
| 62 | Myanmar Information Management Unit (MIMU) | UN | 4,439 |
| 58 | Centre Nationale de Teledetection et de Surveillance du Couvert Forestier (CENATEL) | GOV | 3,502 |
| 46 | PBL Netherlands Environmental Assessment Agency | Research | 316 |
| 50 | National Bureau of Statistics Bhutan | GOV | 286 |
| 43 | GISSAT Suriname | Research | 171 |
| 8 | not in the code list | | 323,039 |
| null | no source recorded | | 67 |

## Map styles

Every style reads [roads.pmtiles](https://data.source.coop/portolan-mirrors/grip4/roads/roads.pmtiles). The data browser draws no legend for line layers; the classes are listed here.

| Style | Id | What it shows |
|---|---|---|
| Road type (default) | `road-type` | Roads coloured and widened by `GP_RTP`: highways red, primary orange, secondary green, tertiary blue, local grey. Highways show from zoom 0, primary roads from zoom 3, secondary from 5, tertiary from 7 and local roads from 9. |
| Road surface | `surface` | Roads by `road_surface`: paved blue, gravel orange, dirt/sand brown; unspecified and the rare steel, wood, grass and undocumented codes light grey. |
| OpenStreetMap or another source | `source` | Roads taken from OpenStreetMap (`GP_RSI` 54, ODbL) in purple; roads from the other 52 sources in green. |

## License and citation

The licence is described above. Cite the paper, as the publisher asks: Meijer, J.R., Huijbregts, M.A.J., Schotten, C.G.J. and Schipper, A.M. (2018): Global patterns of current and future road infrastructure. Environmental Research Letters, 13-064006. The filled-in credit is `attribution` in [collection.json](collection.json).

## Provenance

tools/fetch.py downloads the seven `GRIP4_Region<n>_vector_fgdb.zip` files of Zenodo record 6420961 (or the same files from the PBL data portal), serially, each checked against the md5 Zenodo lists. tools/build_data.py reads each regional file geodatabase with DuckDB spatial, checks that OBJECTID is unique, that every row's gp_gripreg is the region of its file (so no row is in two files, although a few geometries are), that every geometry is a non-empty MULTILINESTRING and every GP_RTP value is in the code list, keeps every upstream column and value, adds `length_m` (ST_Length_Spheroid), label columns decoded with the publisher's code list (GRIP4_AttributeDescription.xlsx, read by tools/codes.py) and a bbox covering column, and writes each region as GeoParquet 1.1 (zstd) sorted on a Hilbert curve; `gpio check all` must pass. tippecanoe writes the PMTiles (zoom 0 to 12, arguments -Z0 -z12 --simplification=4 -j {"*": ["any", ["all", [">=", "$zoom", 0], ["==", "GP_RTP", 1]], ["all", [">=", "$zoom", 3], ["==", "GP_RTP", 2]], ["all", [">=", "$zoom", 5], ["==", "GP_RTP", 3]], ["all", [">=", "$zoom", 7], ["==", "GP_RTP", 4]], ["all", [">=", "$zoom", 9], ["==", "GP_RTP", 5]], [">=", "$zoom", 9]]} --drop-smallest-as-needed --maximum-tile-bytes=1500000). A weekly sync asks Zenodo for the newest version of concept record 6420960 and rebuilds only when a file's md5 moves.
