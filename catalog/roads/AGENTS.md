# Agent guide: GRIP4 roads

Read the [catalog guide](../AGENTS.md) first: it has the region names, the join keys, the OpenStreetMap licence notes and the quirks. Every claim here is quoted from the publisher or measured from the data, with the query beside it.

## What a row is

One road feature of the publisher's regional file geodatabase `GRIP4_region<n>.gdb`, with every upstream column (`OBJECTID`, `GP_RTP` to `GP_RSY`, `gp_gripreg`, `Shape_Length`) and the columns this mirror adds: `length_m`, the label columns (`road_type`, `road_existence`, `road_availability`, `road_region`, `road_surface`, `country`, `source_name`, `source_category`) and `bbox`. The codes and their meanings are in the [README](README.md#columns).

Every row of a region file has that region in `gp_gripreg`, so the seven files do not overlap.
<!-- claim check: SELECT gp_gripreg, count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/europe/europe.parquet') WHERE gp_gripreg IS DISTINCT FROM 4 GROUP BY ALL -->

<!-- claim check: SELECT gp_gripreg, count(*) FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/europe/europe.parquet') WHERE gp_gripreg <> 4 GROUP BY 1 -->

## Recipes

Roads of one country, by type and source (Kenya, ISO 3166-1 numeric 404):

```sql
INSTALL httpfs; LOAD httpfs;
SELECT road_type, source_name, count(*) AS roads, round(sum(length_m) / 1000) AS km
FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/africa/africa.parquet')
WHERE GP_RCY = 404
GROUP BY ALL
ORDER BY km DESC;
```

Roads in a bounding box, with the `bbox` column so DuckDB skips row groups outside it (Nairobi):

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SELECT OBJECTID, road_type, road_surface, round(length_m) AS length_m, ST_NPoints(geometry) AS vertices
FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/africa/africa.parquet')
WHERE bbox.xmin > 36.65 AND bbox.xmax < 37.05 AND bbox.ymin > -1.45 AND bbox.ymax < -1.15
  AND GP_RTP <= 2
LIMIT 20;
```

The share of OpenStreetMap roads per country in South and East Asia, longest networks first:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT country, round(sum(length_m) / 1000) AS km,
       round(100 * sum(length_m) FILTER (WHERE GP_RSI = 54) / sum(length_m), 1) AS osm_pct
FROM read_parquet('https://data.source.coop/portolan-mirrors/grip4/roads/south-east-asia/south-east-asia.parquet')
GROUP BY country
ORDER BY km DESC
LIMIT 10;
```

Paved share of the road length per road type, every region:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT road_type,
       round(100 * sum(length_m) FILTER (WHERE GP_RSE = 1) / sum(length_m), 1) AS paved_pct,
       round(100 * sum(length_m) FILTER (WHERE GP_RSE = 0) / sum(length_m), 1) AS unspecified_pct
FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet')
GROUP BY GP_RTP, road_type
ORDER BY GP_RTP;
```

## Quirks

- `road_surface` is `Unspecified` (`GP_RSE` 0) for about half of the rows; a "paved share" is a share of the roads whose surface the source recorded.
  <!-- claim check: SELECT p FROM (SELECT 100.0 * count(*) FILTER (WHERE GP_RSE = 0) / count(*) AS p FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet')) WHERE p < 45 OR p > 55 -->
- `GP_RAV` is "Yes ( = seasonal access)" for 1 and "No ( = all year access)" for 2 (code list): 1 means the road is seasonal.
- Local roads (`GP_RTP` 5) are three quarters of the rows but under a quarter of the length: most of them come from OpenStreetMap.
  <!-- claim check: SELECT r, l, o FROM (SELECT count(*) FILTER (WHERE GP_RTP = 5) * 1.0 / count(*) AS r, sum(length_m) FILTER (WHERE GP_RTP = 5) / sum(length_m) AS l, count(*) FILTER (WHERE GP_RTP = 5 AND GP_RSI = 54) * 1.0 / count(*) FILTER (WHERE GP_RTP = 5) AS o FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/grip4/roads/*/*.parquet')) WHERE r < 0.74 OR r > 0.78 OR l > 0.25 OR o <= 0.5 -->

## Map tiles

`roads.pmtiles` (layer `roads`) carries `OBJECTID`, `GP_RTP`, `road_type`, `road_surface`, `country`, `source_name`, `GP_RSY`, `gp_gripreg` and `length_m` (rounded). Highways appear from zoom 0, primary roads from 3, secondary from 5, tertiary from 7 and local roads from 9; at low zooms tippecanoe also drops the smallest features when a tile is too large. Query the GeoParquet for analysis, not the tiles.
