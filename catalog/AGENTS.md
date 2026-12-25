# Agent guide: GRIP4, the Global Roads Inventory Project

Every claim here is quoted from the publisher (the [GLOBIO download page](https://www.globio.info/download-grip-dataset), the [Zenodo record](https://zenodo.org/records/6420961), the ReadMe.txt in the density zips and the code list `GRIP4_AttributeDescription.xlsx`) or measured from the data, with the query beside it.

## What this catalog holds

The root is <https://data.source.coop/portolan-mirrors/grip4/catalog.json>. It holds GRIP4 in two collections:

| Collection | A row or item is | Format | Path |
|---|---|---|---|
| [`roads`](roads/AGENTS.md) | one road feature (MultiLineString) | GeoParquet, one file per GRIP download region | `roads/<region>/<region>.parquet` |
| [`road-density`](road-density/AGENTS.md) | one 4320 x 2160 grid at 5 arc-minutes | COG | `road-density/<grid>/<grid>.tif` |

`<region>` is one of `north-america`, `central-south-america`, `africa`, `europe`, `middle-east-central-asia`, `south-east-asia`, `oceania`: the publisher's seven download regions, `gp_gripreg` 1 to 7 in that order. `<grid>` is `total`, `tp1` to `tp5` (the five road types) or `land-area`. Each collection has an `items.parquet` index of its items, and `roads` has a PMTiles archive of all regions for maps.

## Reading every region

HTTPS has no directory listing. To read all seven regions at once, glob through the bucket's S3 endpoint, which allows anonymous listing:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT gp_gripreg, count(*) AS roads, round(sum(length_m) / 1000) AS km
FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet')
GROUP BY gp_gripreg
ORDER BY gp_gripreg;
```

One region over HTTPS: `https://data.source.coop/portolan-mirrors/grip4/roads/africa/africa.parquet`. Leave `geometry` out of the select list when you do not need it; DuckDB then skips the geometry bytes. Every file has a `bbox` struct column (GeoParquet 1.1 covering) for bounding-box filters.

## Join keys

- No column joins the two collections: the grids are computed from the roads but carry no road ids.
- `OBJECTID` is unique within a region file only; every region numbers its rows from 1. Use (`gp_gripreg`, `OBJECTID`) as the key across regions.
  <!-- claim check: SELECT gp_gripreg, OBJECTID FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet') GROUP BY ALL HAVING count(*) > 1 -->
- `GP_RCY` is the ISO 3166-1 numeric country code (the code list's `ISO1`; `country` holds its name). Join to other country tables on that number, not on `country`: the code list's names are older ones, such as `Libyan Arab Jamahiriya` and `Swaziland`.
  <!-- claim check: SELECT 'expected the code list name for Libya' WHERE NOT EXISTS (SELECT 1 FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/africa/africa.parquet') WHERE GP_RCY = 434 AND country = 'Libyan Arab Jamahiriya') -->
- `GP_RSI` names the source dataset of each road; `source_name` and `source_category` decode it.

## Licence: OpenStreetMap roads

The publisher states: "GRIP4 is provided under a Creative Commons License (CC-0) and is free to use." It also says "GRIP4 is based on many different sources (including OpenStreetMap)". Roads with `GP_RSI` = 54 (`source_name` `OpenStreetmap (OSM)`, `source_category` `VGI`) come from OpenStreetMap, whose data is under the ODbL. Their share of the road length is about a third (35 %):

```sql
INSTALL httpfs; LOAD httpfs;
SELECT round(100 * sum(length_m) FILTER (WHERE GP_RSI = 54) / sum(length_m), 1) AS osm_pct_of_length,
       round(100 * count(*) FILTER (WHERE GP_RSI = 54) / count(*), 1) AS osm_pct_of_rows
FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet');
```
<!-- claim check: SELECT p FROM (SELECT 100 * sum(length_m) FILTER (WHERE GP_RSI = 54) / sum(length_m) AS p FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet')) WHERE p < 34 OR p > 36 -->

To redistribute a subset free of ODbL obligations, filter `GP_RSI <> 54`, and treat the rows whose source is unknown (`GP_RSI` 8 or null, below) with care; otherwise credit © OpenStreetMap contributors and share a derived database under the ODbL. The density grids are computed from all roads, OpenStreetMap included.

## Quirks that produce silently wrong answers

- **`Shape_Length` is in degrees.** It is the file geodatabase's length in the units of the WGS 84 coordinates. Use `length_m`, which this mirror adds (geodesic metres).
- **Not a routable network.** "The dataset is not suitable for navigation" (GLOBIO download page): it was harmonised for modelling, not routing.
- **Sources differ by country and year.** `GP_RSY` is the year the source describes (0 = unspecified); densities across countries partly reflect source detail.
- **Codes outside the code list.** `GP_RSE` (surface) also holds -999, 254 and null, which the code list does not define; `road_surface` is null for them. `GP_RSI` (source) holds 8 on many North American rows, a code the code list does not define, and is null on a few rows; `source_name` and `source_category` are null for both. `GP_RCY` (country) holds 891, which the code list does not define, on a few rows in Europe and is null on a few; `country` is null for them.
  <!-- claim check: SELECT DISTINCT GP_RSI FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet') WHERE GP_RSI IS NOT NULL AND source_name IS NULL AND GP_RSI <> 8 -->
  <!-- claim check: SELECT DISTINCT GP_RCY FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet') WHERE GP_RCY IS NOT NULL AND country IS NULL AND GP_RCY <> 891 -->
  <!-- claim check: SELECT DISTINCT GP_RSE FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet') WHERE GP_RSE IS NOT NULL AND GP_RSE NOT IN (-999, 0, 1, 2, 3, 4, 5, 6, 254) -->
- **No unspecified road type.** `GP_RTP` is always 1 to 5, although the code list also defines 0.
  <!-- claim check: SELECT GP_RTP, count(*) FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet') WHERE GP_RTP NOT BETWEEN 1 AND 5 OR GP_RTP IS NULL GROUP BY 1 -->
- **A country can span region files.** The download regions do not follow borders: China, Turkey, Thailand, Poland, Norway, Finland, Pakistan, Belarus, Ukraine and others have rows in two region files (Thailand's in `europe` and `south-east-asia`). For a whole country, filter `GP_RCY` over every partition, not one file:

  ```sql
  INSTALL httpfs; LOAD httpfs;
  SELECT gp_gripreg, count(*) AS roads, round(sum(length_m) / 1000) AS km
  FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet')
  WHERE GP_RCY = 764
  GROUP BY gp_gripreg ORDER BY gp_gripreg;
  ```
  <!-- claim check: SELECT n FROM (SELECT count(DISTINCT gp_gripreg) AS n FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet') WHERE GP_RCY = 764) WHERE n <> 2 -->
- **Repeated geometries.** Some rows are extra copies of another row's geometry, most within one file and some across two (Thai roads in both `europe` and `south-east-asia`); the counts per file are in the [roads README](roads/README.md#uses-and-limits-of-use), regenerated at every sync. Summed lengths count them more than once; deduplicate on the geometry when that matters:

  ```sql
  INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
  -- Thailand's road length, with and without the repeated geometries, over both files that hold it
  SELECT round(sum(length_m) / 1000) AS km_as_stored, round(sum(once) / 1000) AS km_deduplicated
  FROM (SELECT any_value(length_m) AS once, sum(length_m) AS length_m
        FROM read_parquet(['https://data.source.coop/portolan-mirrors/grip4/roads/europe/europe.parquet',
                           'https://data.source.coop/portolan-mirrors/grip4/roads/south-east-asia/south-east-asia.parquet'])
        WHERE GP_RCY = 764
        GROUP BY hash(ST_AsWKB(geometry)));
  ```
  <!-- claim check: SELECT 'expected Thai geometries in both files' WHERE NOT EXISTS (SELECT 1 FROM (SELECT hash(ST_AsWKB(geometry)) AS h FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/europe/europe.parquet') WHERE GP_RCY = 764) e JOIN (SELECT hash(ST_AsWKB(geometry)) AS h FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/south-east-asia/south-east-asia.parquet') WHERE GP_RCY = 764) s USING (h)) -->
- **Two region columns.** `gp_gripreg` is the download region (1 to 7, the file a row is in); `GP_RRG` is one of the publisher's 25 finer analysis regions (`road_region`).

## Coordinates

`geometry` is WKB MultiLineString in WGS 84 longitude and latitude, as the file geodatabases hold it (EPSG:4326, written as OGC:CRS84 in the GeoParquet metadata). For lengths use `length_m`, or `ST_Length_Spheroid(geometry)` after `SET geometry_always_xy = true`. The grids are on the same datum, 1/12 degree cells from -180, 90.
