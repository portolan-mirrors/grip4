#!/usr/bin/env python3
"""Generate the STAC metadata, styles, item indexes and READMEs under catalog/.

    python3 tools/make_catalog.py [--data-dir ../grip4-work/publish]

Inputs: tools/grip.py (URLs, regions, density grids, classes),
tools/build_report.json (counts, extents, checksums, value counts, raster
statistics; tools/build_data.py), tools/codes.json (the publisher's code list;
tools/codes.py) and tools/upstream.json (the Zenodo record and the sync times;
tools/sync.py).

Writes catalog/catalog.json, catalog/README.md and, for the `roads` and
`road-density` collections, collection.json, README.md, styles/*.json and
one item per region or grid. With --data-dir it also writes
<data-dir>/<collection>/items.parquet, the stac-geoparquet mirror of the
items, and records its size and checksum; without it the values already in
collection.json are kept. The AGENTS.md files are hand-written and never
touched.

Every `match` branch of a road style is checked against the value counts in
the build report: a branch with no rows stops the script.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grip  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
REPORT = ROOT / "tools" / "build_report.json"
UPSTREAM = ROOT / "tools" / "upstream.json"
CODES = ROOT / "tools" / "codes.json"

STAC = "1.1.0"
PORTOLAN = "https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"
FILE_EXT = "https://stac-extensions.github.io/file/v2.1.0/schema.json"
TABLE_EXT = "https://stac-extensions.github.io/table/v1.2.0/schema.json"
WEB_MAP = "https://stac-extensions.github.io/web-map-links/v1.3.0/schema.json"
PROJ_EXT = "https://stac-extensions.github.io/projection/v2.0.0/schema.json"
RASTER_EXT = "https://stac-extensions.github.io/raster/v2.0.0/schema.json"
RENDER_EXT = "https://stac-extensions.github.io/render/v2.0.0/schema.json"
PARQUET = "application/vnd.apache.parquet"
PMTILES = "application/vnd.pmtiles"
STYLE = "application/vnd.mapbox.style+json"
COG = "image/tiff; application=geotiff; profile=cloud-optimized"
CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
ODBL_URL = "https://opendatacommons.org/licenses/odbl/1-0/"
OSM_COPYRIGHT = "https://www.openstreetmap.org/copyright"
OSM_SOURCE_ID = 54
ROOT_TITLE = "GRIP4: Global Roads Inventory Project"
TITLES = {"roads": "GRIP4 roads", "road-density": "GRIP4 road density grids"}
COLLECTIONS = ("roads", "road-density")
# STAC takes one SPDX id or "other": the roads are CC0 by the publisher's
# statement and ODbL where they come from OpenStreetMap, so "other" with both
# licence links; the grids are a produced work, CC0 by the same statement.
LICENSES = {"roads": "other", "road-density": "CC0-1.0"}
ATTRIBUTION = ("GRIP4: Meijer, J.R., Huijbregts, M.A.J., Schotten, C.G.J. and Schipper, "
               "A.M. (2018), Global patterns of current and future road infrastructure, "
               "Environmental Research Letters 13-064006; data from PBL Netherlands "
               "Environmental Assessment Agency (GLOBIO). Includes data © OpenStreetMap "
               "contributors, available under the Open Database License (ODbL).")
PUBLISHER_LICENCE = "GRIP4 is provided under a Creative Commons License (CC-0) and is free to use."
TYPE_NAMES = {"BIGINT": "int64", "INTEGER": "int32", "SMALLINT": "int16", "DOUBLE": "float64",
              "VARCHAR": "string", "BOOLEAN": "boolean"}

# ------------------------------------------------------------------ columns
CODE_NOTE = "decoded in `{label}`; the codes are listed in the collection README"
COLUMN_DOCS = {
    "OBJECTID": ("Feature id from the regional file geodatabase. Unique within a region "
                 "file only: every region numbers its rows from 1."),
    "GP_RTP": "RoadType (UNSDI-T FCLASS): 1 highways, 2 primary, 3 secondary, 4 tertiary, "
              "5 local roads; " + CODE_NOTE.format(label="road_type") + ".",
    "GP_REX": "RoadExistence (UNSDI-T OpStatus): 1 open, 2 restricted, 3 closed, "
              "4 under construction/repair, 0 unspecified; "
              + CODE_NOTE.format(label="road_existence") + ".",
    "GP_RAV": "RoadAvailability (UNSDI-T IsSeasonal): 1 yes (seasonal access), 2 no (all "
              "year access), 0 unspecified; " + CODE_NOTE.format(label="road_availability") + ".",
    "GP_RRG": "RoadRegion: one of the publisher's 25 analysis regions (24 occur); "
              + CODE_NOTE.format(label="road_region") + ".",
    "GP_RCY": ("RoadCountry (UNSDI-T Adm0_code): the ISO 3166-1 numeric country code, "
               "named in the country sheet of the publisher's code list (the `code-list` "
               "asset); 891 and null also occur and are not in it; decoded in `country`."),
    "GP_RSE": "RoadSurface (UNSDI-T SrfTpe): 1 paved, 2 gravel, 3 dirt/sand, 4 steel, 5 wood, "
              "6 grass, 0 unspecified; -999, 254 and null also occur and are not in the "
              "code list; " + CODE_NOTE.format(label="road_surface") + ".",
    "GP_RSI": "RoadSourceId: the source dataset of the road, one of the 53 sources in the "
              "publisher's code list (54 = OpenStreetMap); 8 and null also occur and are not "
              "in it; " + CODE_NOTE.format(label="source_name") + ".",
    "GP_RSY": "RoadYear: the year the source dataset describes (YYYY); 0 unspecified.",
    "gp_gripreg": "The GRIP download region (1 to 7) the road belongs to; equals the item's "
                  "`grip:region`.",
    "Shape_Length": ("Length from the file geodatabase, in degrees of the WGS 84 "
                     "coordinates, not metres; use `length_m`."),
    "length_m": ("Added by this mirror: geodesic length on the WGS 84 ellipsoid, in metres "
                 "(DuckDB ST_Length_Spheroid of the geometry)."),
    "road_type": "Added by this mirror: the code list description of `GP_RTP`.",
    "road_existence": "Added by this mirror: the code list description of `GP_REX`.",
    "road_availability": "Added by this mirror: the code list description of `GP_RAV`.",
    "road_region": "Added by this mirror: the code list name of `GP_RRG`.",
    "road_surface": ("Added by this mirror: the code list description of `GP_RSE`; null for "
                     "values the code list does not have (-999, 254, null)."),
    "country": ("Added by this mirror: the country name the code list gives for `GP_RCY`; "
                "null for codes it does not list."),
    "source_name": ("Added by this mirror: the source name the code list gives for "
                    "`GP_RSI` (`OpenStreetmap (OSM)` for 54); null for codes it does not list "
                    "(8, null)."),
    "source_category": ("Added by this mirror: the code list category of the source: GOV, "
                        "Research, NGO, UN, VMAP or VGI (OpenStreetMap); null where `source_name` is."),
    "geometry": "Road centreline, MULTILINESTRING in WGS 84 longitude/latitude (OGC:CRS84).",
    "bbox": "Added by this mirror: the feature's bounding box, the GeoParquet 1.1 covering column.",
}

# ------------------------------------------------------------------ road styles
ROAD_TYPES = [(1, "Highways", "#b2182b", 2.2), (2, "Primary roads", "#ef8a62", 1.6),
              (3, "Secondary roads", "#4d9221", 1.2), (4, "Tertiary roads", "#2166ac", 0.9),
              (5, "Local roads", "#878787", 0.6)]
SURFACES = [(1, "Paved", "#2c7bb6"), (2, "Gravel", "#fdae61"), (3, "Dirt/Sand", "#a6611a")]


def line_width() -> list:
    by_type = ["match", ["get", "GP_RTP"]]
    for code, _l, _c, w in ROAD_TYPES:
        by_type += [code, w]
    by_type.append(0.6)
    return ["interpolate", ["linear"], ["zoom"], 0, ["*", 0.4, by_type], 6, ["*", 0.7, by_type],
            10, by_type, 14, ["*", 2, by_type]]


def road_styles() -> list[tuple]:
    """(id, title, description, paint, (column, codes that must have rows), default)."""
    rtp = ["match", ["get", "GP_RTP"]]
    for code, _l, colour, _w in ROAD_TYPES:
        rtp += [code, colour]
    rtp.append("#cccccc")
    rse = ["match", ["get", "road_surface"]]
    for _code, label, colour in SURFACES:
        rse += [label, colour]
    rse.append("#c7c7c7")
    src = ["case", ["==", ["get", "source_name"], "OpenStreetmap (OSM)"], "#7b3294", "#1b7837"]
    return [
        ("road-type", "Road type", (
            "Roads coloured and widened by `GP_RTP`: highways red, primary orange, secondary "
            "green, tertiary blue, local grey. Highways show from zoom 0, primary roads from "
            "zoom 3, secondary from 5, tertiary from 7 and local roads from 9."),
         {"line-color": rtp, "line-width": line_width()},
         ("GP_RTP", [c for c, *_ in ROAD_TYPES]), True),
        ("surface", "Road surface", (
            "Roads by `road_surface`: paved blue, gravel orange, dirt/sand brown; unspecified "
            "and the rare steel, wood, grass and undocumented codes light grey."),
         {"line-color": rse, "line-width": line_width()},
         ("GP_RSE", [c for c, *_ in SURFACES]), False),
        ("source", "OpenStreetMap or another source", (
            "Roads taken from OpenStreetMap (`GP_RSI` 54, ODbL) in purple; roads from the "
            "other 52 sources in green."),
         {"line-color": src, "line-width": line_width()},
         ("GP_RSI", [OSM_SOURCE_ID]), False),
    ]


def multihash(data: bytes) -> str:
    return "1220" + hashlib.sha256(data).hexdigest()


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")


def link(rel: str, href: str, typ: str, title: str, **extra) -> dict:
    return {"rel": rel, "href": href, "type": typ, "title": title, **extra}


def nav_links(json_path: str, title: str) -> list[dict]:
    return [
        link("alternate", f"{grip.BROWSER}/{json_path}", "text/html",
             f"{title} in the Portolan data browser"),
        link("vcs", grip.REPO, "text/html", "Source repository"),
        link("issues", f"{grip.REPO}/issues", "text/html", "Issue tracker"),
        link("about", grip.HOSTING, "text/html", "Hosting page on Source Cooperative"),
    ]


def nav_markdown(json_path: str) -> str:
    return (f"[Open in data browser]({grip.BROWSER}/{json_path}) · "
            f"[Source repository]({grip.REPO}) · [Report a problem]({grip.REPO}/issues) · "
            f"[Hosting repository]({grip.HOSTING})")


def record_page(rec: dict) -> str:
    return f"{grip.ZENODO_RECORD}/{rec['record_id']}"


def zenodo_file(rec: dict, key: str) -> str:
    return f"{grip.ZENODO_API}/{rec['record_id']}/files/{key}/content"


def providers(coll: str) -> list[dict]:
    out = [
        {"name": "PBL Netherlands Environmental Assessment Agency (GLOBIO team)",
         "description": "Gathered, harmonised and integrated the GRIP4 roads (Meijer, "
                        "Huijbregts, Schotten and Schipper, 2018) and publishes them on the "
                        "GLOBIO website, the PBL data portal and Zenodo.",
         "roles": ["producer", "licensor"], "url": grip.GLOBIO_PAGE},
        {"name": "OpenStreetMap contributors",
         "description": "Source of the roads with `GP_RSI` 54, the largest of GRIP4's 53 "
                        "sources; OpenStreetMap data is available under the Open Database "
                        "License (ODbL).",
         "roles": ["producer", "licensor"], "url": OSM_COPYRIGHT},
        {"name": "Portolan Mirrors",
         "description": ("Converts the regional file geodatabases to region-partitioned "
                         "GeoParquet with decoded labels and geodesic lengths, builds "
                         "PMTiles, styles and documentation, and hosts the mirror on Source "
                         "Cooperative." if coll == "roads" else
                         "Converts the ASCII grids to COGs, draws RGBA overviews in the "
                         "publisher's density classes, writes styles and documentation, and "
                         "hosts the mirror on Source Cooperative."),
         "roles": ["processor", "host"], "url": grip.REPO, "email": grip.CONTACT},
    ]
    return out


def license_links(osm: bool = True) -> list[dict]:
    """The CC0 link everywhere; the ODbL link where OpenStreetMap roads are held
    (the roads and the root), not on the grids, whose licence is CC0-1.0."""
    return [
        link("license", CC0_URL, "text/html",
             "CC0 1.0, as the publisher states: \"" + PUBLISHER_LICENCE + "\""),
    ] + [
        link("license", ODBL_URL, "text/html",
             "Open Database License 1.0: OpenStreetMap-derived roads (GP_RSI 54), "
             "© OpenStreetMap contributors"),
    ] * osm


def provenance_links(rec: dict, osm: bool = True) -> list[dict]:
    return [
        link("via", grip.GLOBIO_PAGE, "text/html",
             "GRIP global roads database download page (GLOBIO, PBL): original source"),
        link("cite-as", f"https://doi.org/{rec['doi']}", "text/html",
             f"DOI of GRIP4 on Zenodo (record {rec['record_id']})"),
        link("related", record_page(rec), "text/html",
             f"Zenodo record {rec['record_id']}: GRIP4, {rec['version']}"),
        link("describedby", grip.PAPER_DOI, "text/html",
             "Meijer et al. (2018), Environmental Research Letters 13 064006"),
        *license_links(osm),
    ]


def iso(day: str) -> str:
    return f"{day}T00:00:00Z"


def bbox_polygon(b: list[float]) -> dict:
    w, s, e, n = b
    return {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}


def write_items_parquet(items: list[dict], dest: Path) -> dict:
    import rustac

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part.parquet")
    rustac.write_sync(str(tmp), sorted(items, key=lambda i: i["id"]))
    back = rustac.read_sync(str(tmp))["features"]
    if sorted(i["id"] for i in back) != sorted(i["id"] for i in items):
        raise SystemExit("items.parquet does not round-trip the items")
    tmp.replace(dest)
    data = dest.read_bytes()
    return {"file:size": len(data), "file:checksum": multihash(data)}


def keep(path: Path, key: str) -> dict:
    a = json.loads(path.read_text())["assets"].get(key) if path.exists() else None
    if not a or "file:size" not in a:
        raise SystemExit(f"no size and checksum for {key}: pass --data-dir with the built files")
    return {"file:size": a["file:size"], "file:checksum": a["file:checksum"]}


def thumbnail_asset(coll: str, where: str, how: str) -> dict | None:
    thumb = CATALOG / coll / "thumbnail.png"
    if not thumb.exists():
        return None
    data = thumb.read_bytes()
    return {"href": "./thumbnail.png", "type": "image/png",
            "title": f"{TITLES[coll]}: default style, {where}",
            "description": f"{how} over {where}, on the Esri World Light Gray Base basemap "
                           "(Esri, HERE, Garmin, OpenStreetMap contributors).",
            "roles": ["thumbnail"], "file:size": len(data), "file:checksum": multihash(data)}


def item_links(coll: str, iid: str, title: str) -> list[dict]:
    return [
        link("root", "../../catalog.json", "application/json", ROOT_TITLE),
        link("parent", "../collection.json", "application/json", TITLES[coll]),
        link("collection", "../collection.json", "application/json", TITLES[coll]),
        link("self", f"{grip.PUBLIC}/{coll}/{iid}/{iid}.json", "application/json", title),
        link("via", grip.GLOBIO_PAGE, "text/html",
             "GRIP global roads database download page (GLOBIO, PBL): original source"),
    ]


def collection_links(coll: str, rec: dict, items: list[dict]) -> list[dict]:
    return [
        link("root", "../catalog.json", "application/json", ROOT_TITLE),
        link("parent", "../catalog.json", "application/json", ROOT_TITLE),
        link("self", f"{grip.PUBLIC}/{coll}/collection.json", "application/json", TITLES[coll]),
        link("describedby", "./README.md", "text/markdown", "Collection README"),
        link("agents", "./AGENTS.md", "text/markdown", "Collection agent guide"),
        *provenance_links(rec, osm=coll == "roads"),
        *[link("item", f"./{i['id']}/{i['id']}.json", "application/geo+json",
               i["properties"]["title"]) for i in sorted(items, key=lambda i: i["id"])],
    ]


def upstream_file_links(rec: dict, keys: list[str], what: str) -> list[dict]:
    """The upstream zips, as links: Zenodo answers a Range request with the whole file,
    so they are not data assets of this catalog (BRIEF item 25)."""
    return [link("derived_from", zenodo_file(rec, k), "application/zip",
                 f"{k} on Zenodo: the {what} this collection is converted from",
                 **{"file:size": rec["files"][k]["size"],
                    "file:checksum": "1220" + rec["files"][k]["sha256"]}) for k in keys]


def column_table(cols: list[dict]) -> str:
    rows = ["| Column | Type | Description |", "|---|---|---|"]
    for c in cols:
        rows.append(f"| `{c['name']}` | {c['type']} | {c['description'].replace('|', '/')} |")
    return "\n".join(rows)


# ------------------------------------------------------------------ roads

def check_branches(sid: str, col: str, values: list, counts: dict) -> None:
    unused = [v for v in values if not counts.get(str(v))]
    if unused:
        raise SystemExit(f"style roads/{sid}: match branches on {col} with no rows {unused}")


def total_counts(rep: dict, col: str) -> dict:
    out: dict[str, int] = {}
    for part in rep["partitions"].values():
        for k, v in part["value_counts"][col].items():
            out[k] = out.get(k, 0) + v
    return out


def style_doc(name: str, desc: str, sources: dict, layers: list[dict]) -> dict:
    return {"version": 8, "name": name, "metadata": {"description": desc},
            "sources": sources, "layers": layers}


def road_style_assets(rep: dict) -> dict:
    out = {}
    for sid, title, desc, paint, check, default in road_styles():
        col, values = check
        check_branches(sid, col, values, total_counts(rep, col))
        doc = style_doc(f"GRIP4 roads: {title}", desc, {"roads": {
            "type": "vector", "url": "pmtiles://../roads.pmtiles",
            "attribution": grip.TILE_ATTRIBUTION}},
            [{"id": f"{sid}-line", "type": "line", "source": "roads", "source-layer": "roads",
              "layout": {"line-cap": "round", "line-join": "round",
                         "line-sort-key": ["-", 6, ["get", "GP_RTP"]]},
              "paint": paint}])
        path = CATALOG / "roads" / "styles" / f"{sid}.json"
        dump(path, doc)
        data = path.read_bytes()
        out[f"style-{sid}"] = {
            "href": f"./styles/{sid}.json", "type": STYLE, "title": title, "description": desc,
            "roles": ["style", "default"] if default else ["style"],
            "file:size": len(data), "file:checksum": multihash(data)}
    return out


def region_item(rid: str, part: dict, rec: dict, synced: str) -> dict:
    n = part["region"]
    name = grip.REGIONS[n][1]
    title = f"GRIP4 roads, region {n}: {name}"
    return {
        "type": "Feature", "stac_version": STAC, "stac_extensions": [FILE_EXT, TABLE_EXT],
        "id": rid, "collection": "roads",
        "geometry": bbox_polygon(part["bbox"]), "bbox": part["bbox"],
        "properties": {
            "title": title,
            "description": (f"The GRIP4 roads of download region {n}, {name}, one row per "
                            f"road feature of `GRIP4_region{n}.gdb`."),
            "datetime": iso(rec["publication_date"]),
            "grip:region": n,
            "table:row_count": part["rows"],
            "updated": synced,
        },
        "assets": {"data": {
            "href": f"./{rid}.parquet", "type": PARQUET, "title": f"{title}, GeoParquet",
            "description": "Columns are described in `table:columns` of the collection.",
            "roles": ["data"], "file:size": part["file:size"],
            "file:checksum": part["file:checksum"], "table:row_count": part["rows"],
            "table:primary_geometry": "geometry"}},
        "links": item_links("roads", rid, title),
    }


def roads_columns(rep: dict) -> list[dict]:
    schema = next(iter(rep["partitions"].values()))["schema"]
    out = []
    for name, t in schema:
        typ = ("binary" if name == "geometry" else "struct" if t.startswith("STRUCT")
               else TYPE_NAMES.get(t, t.lower()))
        if name not in COLUMN_DOCS:
            raise SystemExit(f"column {name} has no description in COLUMN_DOCS")
        out.append({"name": name, "type": typ, "description": COLUMN_DOCS[name]})
    return out


def roads_processing(rec: dict, tiles: dict) -> str:
    return (
        f"tools/fetch.py downloads the seven `GRIP4_Region<n>_vector_fgdb.zip` files of Zenodo "
        f"record {rec['record_id']} (or the same files from the PBL data portal), serially, "
        f"each checked against the md5 Zenodo lists. tools/build_data.py reads each regional "
        f"file geodatabase with DuckDB spatial, checks that OBJECTID is unique, that every "
        f"row's gp_gripreg is the region of its file (so no row is in two files, although a few "
        f"geometries are), "
        f"that every geometry is a non-empty MULTILINESTRING and every GP_RTP value is in the "
        f"code list, keeps every upstream column and value, adds `length_m` "
        f"(ST_Length_Spheroid), label columns decoded with the publisher's code list "
        f"(GRIP4_AttributeDescription.xlsx, read by tools/codes.py) and a bbox covering "
        f"column, and writes each region as GeoParquet 1.1 (zstd) sorted on a Hilbert curve; "
        f"`gpio check all` must pass. tippecanoe writes the PMTiles (zoom {tiles['minzoom']} "
        f"to {tiles['maxzoom']}, arguments {' '.join(tiles['args'])}). A weekly sync asks "
        f"Zenodo for the newest version of concept record {grip.CONCEPT_RECID} and rebuilds "
        f"only when a file's md5 moves.")


def roads_collection(rep: dict, up: dict, items: list[dict], mirror: dict) -> dict:
    rec = up["record"]
    tiles = rep["pmtiles"]
    assets = {
        "items": {"href": "./items.parquet", "type": PARQUET,
                  "title": "Item index (stac-geoparquet)",
                  "description": "One row per region item, with its assets and extents: the "
                                 "stac-geoparquet mirror of the item JSON.",
                  "roles": ["collection-mirror"], **mirror},
        "pmtiles": {"href": "./roads.pmtiles", "type": PMTILES,
                    "title": "GRIP4 roads, all regions, PMTiles (layer: roads)",
                    "description": (f"Vector tiles, zoom {tiles['minzoom']} to "
                                    f"{tiles['maxzoom']}, of every region. Carries "
                                    + ", ".join(f"`{c}`" for c in tiles["columns"])
                                    + "; query the GeoParquet for the other columns."),
                    "roles": ["visual", "overview"], "file:size": tiles["file:size"],
                    "file:checksum": tiles["file:checksum"], "pmtiles:layers": ["roads"]},
        "code-list": {"href": zenodo_file(rec, grip.ATTRIBUTE_XLSX),
                      "type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                      "title": "GRIP4 attribute description (code list), Zenodo",
                      "description": "The publisher's code list for every coded column, the "
                                     "53 road sources with their URLs and categories, and the "
                                     "country codes.",
                      "roles": ["metadata"],
                      "file:size": rec["files"][grip.ATTRIBUTE_XLSX]["size"],
                      "file:checksum": "1220" + rec["files"][grip.ATTRIBUTE_XLSX]["sha256"]},
        **road_style_assets(rep),
    }
    th = thumbnail_asset("roads", "Nairobi and the Kenyan highlands",
                         "Render of the default style with chiitiler (tools/thumbnail.py)")
    if th:
        assets["thumbnail"] = th
    links = collection_links("roads", rec, items) + [
        link("pmtiles", "./roads.pmtiles", PMTILES, "GRIP4 roads, PMTiles (layer: roads)",
             **{"pmtiles:layers": ["roads"]}),
        *upstream_file_links(rec, [grip.region_zip(n) for n in grip.REGIONS],
                             "regional file geodatabase"),
        *nav_links("roads/collection.json", TITLES["roads"]),
    ]
    bboxes = [p["bbox"] for _, p in sorted(rep["partitions"].items(),
                                           key=lambda kv: kv[1]["region"])]
    return {
        "type": "Collection", "stac_version": STAC,
        "stac_extensions": [PORTOLAN, FILE_EXT, TABLE_EXT, WEB_MAP],
        "id": "roads", "title": TITLES["roads"],
        "description": (
            "The road network of GRIP4, the [Global Roads Inventory Project]"
            f"({grip.GLOBIO_PAGE}) of PBL Netherlands Environmental Assessment Agency: road "
            "centrelines from nearly 60 government, research, UN and volunteered datasets "
            "(OpenStreetMap the largest), harmonised to five road types with surface, "
            "seasonal access, country and source attributes. One GeoParquet per GRIP "
            "download region, with map tiles of all regions. Part of the data is from "
            "OpenStreetMap under the ODbL: read the licence notes in the [agent guide]"
            "(AGENTS.md) before you redistribute it."),
        "license": LICENSES["roads"],
        "keywords": ["GRIP", "GRIP4", "roads", "road network", "transport", "infrastructure",
                     "GLOBIO", "OpenStreetMap", "global"],
        "providers": providers("roads"),
        "attribution": ATTRIBUTION,
        "extent": {"spatial": {"bbox": [union(bboxes), *bboxes]},
                   "temporal": {"interval": [[iso(rec["publication_date"]),
                                              iso(rec["publication_date"])]]}},
        "updated": up["synced"],
        "grip:version": rec["version"],
        "grip:zenodo_record": rec["record_id"],
        "grip:doi": rec["doi"],
        "processing_notes": roads_processing(rec, tiles),
        "assets": assets,
        "item_assets": {"data": {"type": PARQUET, "roles": ["data"],
                                 "title": "Region partition, GeoParquet"}},
        "links": links,
        "table:columns": roads_columns(rep),
        "table:row_count": rep["rows"],
        "table:primary_geometry": "geometry",
    }


def union(bs: list[list[float]]) -> list[float]:
    return [min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs),
            max(b[3] for b in bs)]


def code_table(codes: dict, col: str, counts: dict) -> str:
    rows = ["| Code | Description | Rows |", "|---|---|---|"]
    block = codes["codes"][col.lower()]
    for k, v in sorted(block.items(), key=lambda kv: int(kv[0])):
        rows.append(f"| {k} | {v if isinstance(v, str) else v['label']} | "
                    f"{counts.get(k, 0):,} |")
    for k in sorted(set(counts) - set(block), key=lambda s: (s == "None", s)):
        rows.append(f"| {'null' if k == 'None' else k} | not in the code list | {counts[k]:,} |")
    return "\n".join(rows)


def sources_table(codes: dict, rep: dict) -> str:
    counts = total_counts(rep, "GP_RSI")
    rows = ["| GP_RSI | Source | Category | Rows |", "|---|---|---|---|"]
    for k, v in sorted(codes["codes"]["gp_rsi"].items(), key=lambda kv: -counts.get(kv[0], 0)):
        rows.append(f"| {k} | {v['label']} | {v['category']} | {counts.get(k, 0):,} |")
    for k in sorted((k for k in counts if k not in codes["codes"]["gp_rsi"] and k != "None"),
                    key=int):
        rows.append(f"| {k} | not in the code list | | {counts[k]:,} |")
    if counts.get("None"):
        rows.append(f"| null | no source recorded | | {counts['None']:,} |")
    return "\n".join(rows)


def roads_readme(c: dict, rep: dict, rec: dict, codes: dict) -> str:
    parts = "\n".join(
        f"| {p['region']} | [{grip.REGIONS[p['region']][1]}]({grip.BROWSER}/roads/{r}/{r}.json) "
        f"| `{r}` | {p['rows']:,} | {p['file:size'] / 1e6:,.0f} MB |"
        for r, p in sorted(rep["partitions"].items(), key=lambda kv: kv[1]["region"]))
    styles = "\n".join(f"| {t}{' (default)' if d else ''} | `{s}` | {desc} |"
                       for s, t, desc, _, _, d in road_styles())
    url = f"{grip.PUBLIC}/roads/africa/africa.parquet"
    return f"""# {c['title']}

{nav_markdown('roads/collection.json')}

{c['description']}

## What the data describes

The publisher describes GRIP as follows: "The Global Roads Inventory Project (GRIP) dataset was developed to provide a more recent and consistent global roads dataset for use in global environmental and biodiversity assessment models like GLOBIO." It "is mainly aimed at providing a roads dataset that is easily usable for scientific global environmental and biodiversity modelling projects", and "The UNSDI-Transportation datamodel was applied for harmonization of the individual source datasets" ([GLOBIO download page]({grip.GLOBIO_PAGE})). The paper says that "In the Global Roads Inventory Project we gathered, harmonized and integrated nearly 60 geospatial datasets on road infrastructure into a global roads dataset" ([Zenodo record]({record_page(rec)})).

This mirror holds GRIP4, version `{rec['version']}` on Zenodo ([DOI {rec['doi']}](https://doi.org/{rec['doi']})), one row per road feature of the regional file geodatabases. The row count is `table:row_count` in [collection.json](collection.json), and the length of every row is `length_m`; both come from the data and are regenerated at every sync.

## Uses and limits of use

- Global environmental and biodiversity modelling, the publisher's stated aim: GRIP "is mainly aimed at providing a roads dataset that is easily usable for scientific global environmental and biodiversity modelling projects" (GLOBIO download page).
- Not for routing: "The dataset is not suitable for navigation." (GLOBIO download page).
- Repeated geometries: {rep['repeats']['repeated_rows']:,} rows ({rep['repeats']['repeated_pct']} %, {rep['repeats']['repeated_km']:,} km) are extra copies of a geometry that another row already has, most of them in {' and '.join(f"`{f}` ({n:,})" for f, n in sorted(rep['repeats']['repeated_rows_by_file'].items(), key=lambda kv: -kv[1])[:2])}; {rep['repeats']['geometries_in_two_files']:,} geometries are in two region files. Summed lengths count them more than once; the [agent guide](../AGENTS.md) shows how to deduplicate. The build counts them at every sync.
- The sources describe different years (`GP_RSY`) and have different detail, so road density differences between countries partly reflect the sources.

## Licence and OpenStreetMap

The publisher states: "{PUBLISHER_LICENCE}" ([GLOBIO download page]({grip.GLOBIO_PAGE}); the Zenodo record description says the same, while the record's licence field reads CC BY 4.0). The publisher also says that "GRIP4 is based on many different sources (including OpenStreetMap) and to the best of our ability we have verified their public availability". OpenStreetMap data is © OpenStreetMap contributors and is available under the [Open Database License]({ODBL_URL}) ([copyright page]({OSM_COPYRIGHT})). The roads with `GP_RSI` = 54 come from OpenStreetMap; the [agent guide](AGENTS.md) has the query for their share. This mirror therefore records the licence as `other`, with a `license` link to each of CC0 1.0 and the ODbL 1.0: treat the OpenStreetMap-derived roads as ODbL (attribute OpenStreetMap contributors, and share a derived database under the ODbL), and the rest under the publisher's CC0 statement. This is not legal advice.

## Partitions

One item per GRIP download region, the regional files the publisher ships. Each item's `data` asset is that region's GeoParquet; [items.parquet]({grip.PUBLIC}/roads/items.parquet) indexes them all.

| Region | Name | Item | Rows | Size |
|---|---|---|---|---|
{parts}

## Quick start

Road length by type in Africa, in kilometres, with DuckDB:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT GP_RTP, road_type, count(*) AS roads, round(sum(length_m) / 1000) AS km
FROM read_parquet('{url}')
GROUP BY ALL
ORDER BY GP_RTP;
```

Recipes for one country, every region at once, a bounding box and the OpenStreetMap share are in [AGENTS.md](AGENTS.md).

## Columns

The upstream columns keep the publisher's names (`GP_*`, from the UNSDI-T attributes); the descriptions come from the publisher's [code list]({zenodo_file(rec, grip.ATTRIBUTE_XLSX)}). The label columns are added by this mirror.

{column_table(c['table:columns'])}

### Road type (GP_RTP)

{code_table(codes, 'GP_RTP', total_counts(rep, 'GP_RTP'))}

### Road surface (GP_RSE)

{code_table(codes, 'GP_RSE', total_counts(rep, 'GP_RSE'))}

### Road existence (GP_REX)

{code_table(codes, 'GP_REX', total_counts(rep, 'GP_REX'))}

### Seasonal access (GP_RAV)

{code_table(codes, 'GP_RAV', total_counts(rep, 'GP_RAV'))}

### Analysis region (GP_RRG)

{code_table(codes, 'GP_RRG', total_counts(rep, 'GP_RRG'))}

### Sources (GP_RSI)

The code list also gives the URL of each source.

{sources_table(codes, rep)}

## Map styles

Every style reads [roads.pmtiles]({grip.PUBLIC}/roads/roads.pmtiles). The data browser draws no legend for line layers; the classes are listed here.

| Style | Id | What it shows |
|---|---|---|
{styles}

## License and citation

The licence is described above. Cite the paper, as the publisher asks: {grip.CITATION} The filled-in credit is `attribution` in [collection.json](collection.json).

## Provenance

{c['processing_notes']}
"""


# ------------------------------------------------------------------ road density

def density_meta() -> dict[str, tuple[str, str]]:
    out = {iid: (title, stem) for stem, (iid, title) in grip.DENSITY.items()}
    out[grip.LAND_AREA_ID] = ("Land area per 5 arc-minute cell", "total")
    return out


def render(iid: str, r: dict) -> dict:
    if iid == grip.LAND_AREA_ID:
        return {"title": "Land area, ylgn, 0 to 86 km²", "assets": ["data"],
                "rescale": [[0, 86]], "colormap_name": "ylgn", "nodata": r["nodata"]}
    top = max(100, int(round(r["percentiles"]["98"], -2)))
    return {"title": f"Road density, magma, 0 to {top:,} m/km² (denser shares the top colour)",
            "assets": ["data"], "rescale": [[0, top]], "colormap_name": "magma",
            "nodata": r["nodata"]}


def density_item(iid: str, r: dict, rec: dict, synced: str) -> dict:
    title, _stem = density_meta()[iid]
    land = iid == grip.LAND_AREA_ID
    unit = "km2" if land else "m/km2"
    return {
        "type": "Feature", "stac_version": STAC,
        "stac_extensions": [FILE_EXT, PROJ_EXT, RASTER_EXT, RENDER_EXT],
        "id": iid, "collection": "road-density",
        "geometry": bbox_polygon([-180, -90, 180, 90]), "bbox": [-180, -90, 180, 90],
        "properties": {
            "title": f"GRIP4 {title[0].lower() + title[1:]}",
            "description": (
                f"`{r['source_member']}` from `{r['source_zip']}`: " +
                ("square kilometres of land in each cell; road density times this land area "
                 "gives metres of road per cell." if land else
                 f"{title}, in metres of road per square kilometre of land per 5 arc-minute "
                 "cell.")),
            "datetime": iso(rec["publication_date"]),
            "proj:code": "EPSG:4326", "proj:shape": r["shape"], "proj:transform": r["transform"],
            "renders": {"default": render(iid, r)},
            "updated": synced,
        },
        "assets": {"data": {
            "href": f"./{iid}.tif", "type": COG, "title": f"{title}, COG ({unit})",
            "description": ("Converted from the ASCII grid without changing a value: "
                            + (f"{r['data_type']}, 0 where a cell has no land (nodata "
                               f"{r['nodata']:g} is declared, and no cell uses it), DEFLATE, "
                               if land else
                               f"{r['data_type']}, nodata {r['nodata']:g} (no land), DEFLATE, ")
                            + 
                            "internal overviews by averaging."),
            "roles": ["data"], "file:size": r["file:size"], "file:checksum": r["file:checksum"],
            "bands": [{"data_type": r["data_type"], "nodata": r["nodata"], "unit": unit,
                       "statistics": r["statistics"],
                       "raster:spatial_resolution": 9265}]}},
        "links": item_links("road-density", iid, f"GRIP4 {title}"),
    }


def density_styles(rep: dict, rec: dict) -> tuple[dict, dict]:
    overviews, styles = {}, {}
    classes = "; ".join(f"{c['label']} {c['color']}" for c in grip.DENSITY_CLASSES)
    for stem, (iid, title) in grip.DENSITY.items():
        ov = rep["overviews"][iid]
        overviews[f"overview-{iid}"] = {
            "href": f"./overview-{iid}.tif", "type": COG,
            "roles": ["overview", "visual"] if iid == "total" else ["overview"],
            "title": f"Overview: {title}, density classes",
            "description": (f"`{iid}` classed in the publisher's five density classes "
                            f"({classes}) as an 8-bit RGBA COG on the same 5 arc-minute grid. "
                            "Zero and nodata are transparent. A picture of the data: read "
                            "values from the item's data asset. Built by "
                            "tools/build_data.py."),
            "file:size": ov["file:size"], "file:checksum": ov["file:checksum"],
            "datetime": iso(rec["publication_date"]),
            "proj:code": "EPSG:4326", "proj:shape": [2160, 4320],
            "proj:transform": [1 / 12, 0.0, -180.0, 0.0, -1 / 12, 90.0],
            "bands": [{"name": n, "data_type": "uint8"} for n in ("red", "green", "blue", "alpha")]}
        doc = style_doc(
            f"GRIP4 {title[0].lower() + title[1:]}",
            f"{title} in the publisher's five classes, from the RGBA overview COG. Needs "
            "maplibre-cog-protocol for cog:// sources.",
            {"basemap": {"type": "raster", "tileSize": 256,
                         "attribution": "Esri, HERE, Garmin, (c) OpenStreetMap contributors",
                         "tiles": ["https://services.arcgisonline.com/ArcGIS/rest/services/"
                                   "Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"]},
             "density": {"type": "raster", "tileSize": 256,
                         "url": f"cog://{grip.PUBLIC}/road-density/overview-{iid}.tif",
                         "attribution": grip.TILE_ATTRIBUTION}},
            [{"id": "basemap", "type": "raster", "source": "basemap"},
             {"id": "density", "type": "raster", "source": "density",
              "paint": {"raster-resampling": "nearest", "raster-opacity": 0.9}}])
        doc["metadata"]["grip:legend"] = [{"color": c["color"], "label": c["label"]}
                                          for c in grip.DENSITY_CLASSES]
        path = CATALOG / "road-density" / "styles" / f"{iid}.json"
        dump(path, doc)
        data = path.read_bytes()
        styles[f"style-{iid}"] = {
            "href": f"./styles/{iid}.json", "type": STYLE, "title": title,
            "description": f"{title} in the publisher's five classes ({classes}).",
            "roles": ["style", "default"] if iid == "total" else ["style"],
            "file:size": len(data), "file:checksum": multihash(data)}
    return overviews, styles


def density_collection(rep: dict, up: dict, items: list[dict], mirror: dict) -> dict:
    rec = up["record"]
    overviews, styles = density_styles(rep, rec)
    assets = {
        "items": {"href": "./items.parquet", "type": PARQUET,
                  "title": "Item index (stac-geoparquet)",
                  "description": "One row per grid item: the stac-geoparquet mirror of the "
                                 "item JSON.",
                  "roles": ["collection-mirror"], **mirror},
        **overviews, **styles,
    }
    th = thumbnail_asset("road-density", "Europe, North Africa and the Middle East",
                         "The total density overview, framed by tools/thumbnail_density.py,")
    if th:
        assets["thumbnail"] = th
    links = collection_links("road-density", rec, items) + [
        *upstream_file_links(rec, [grip.density_zip(s) for s in grip.DENSITY],
                             "ASCII grid zip"),
        *nav_links("road-density/collection.json", TITLES["road-density"]),
    ]
    return {
        "type": "Collection", "stac_version": STAC,
        "stac_extensions": [PORTOLAN, FILE_EXT, PROJ_EXT, RENDER_EXT],
        "id": "road-density", "title": TITLES["road-density"],
        "description": (
            "Global road density grids that PBL derived from the GRIP4 roads: metres of road "
            "per square kilometre of land in each 5 arc-minute cell (about 8 km), for all "
            "roads and for each of the five road types, plus the land area grid they are "
            "computed against. One COG per grid, with an overview in the publisher's "
            "density classes. Read the [agent guide](AGENTS.md) before you sum cells."),
        "license": LICENSES["road-density"],
        "keywords": ["GRIP", "GRIP4", "road density", "roads", "infrastructure", "GLOBIO",
                     "raster", "global"],
        "providers": providers("road-density"),
        "attribution": ATTRIBUTION,
        "extent": {"spatial": {"bbox": [[-180, -90, 180, 90]]},
                   "temporal": {"interval": [[iso(rec["publication_date"]),
                                              iso(rec["publication_date"])]]}},
        "updated": up["synced"],
        "grip:version": rec["version"],
        "grip:zenodo_record": rec["record_id"],
        "grip:doi": rec["doi"],
        "processing_notes": (
            f"tools/fetch.py downloads the six `GRIP4_density_<grid>.zip` files of Zenodo "
            f"record {rec['record_id']} (or the same files from the PBL data portal), each "
            "checked against the md5 Zenodo lists. tools/build_data.py checks that every grid "
            "is 4320 x 2160 cells of 5 arc-minutes from -180, 90, that the land area grid is "
            "the same in every zip, and that the total grid equals the sum of the five type "
            "grids within 5 m/km² in every cell; it writes each grid as a COG (rasterio, DEFLATE, 512 px tiles, average "
            "overviews, band statistics) without changing a value, and an RGBA overview in "
            "the publisher's density classes (from `GRIP4_density_m_km2.lyr`: 0 - 10, 10 - "
            "100, 100 - 250, 250 - 1,000, > 1000 m/km²; colours chosen by this mirror)."),
        "renders": {"default": {"title": "Total road density, publisher's classes",
                                "assets": ["overview-total"]}},
        "assets": assets,
        "item_assets": {"data": {"type": COG, "roles": ["data"],
                                 "title": "Grid, COG"}},
        "links": links,
    }


def density_readme(c: dict, rep: dict, rec: dict) -> str:
    rows = "\n".join(
        f"| [{density_meta()[iid][0]}]({grip.BROWSER}/road-density/{iid}/{iid}.json) | `{iid}` "
        f"| `{r['source_member']}` | {r['data_type']} | {r['statistics']['maximum']:,.0f} | "
        f"{r['percentiles']['98']:,.0f} |"
        for iid, r in rep["items"].items())
    classes = "\n".join(f"| {cl['label']} | `{cl['color']}` |" for cl in grip.DENSITY_CLASSES)
    styles = "\n".join(f"| {s['title']}{' (default)' if 'default' in s['roles'] else ''} | "
                       f"`{k.removeprefix('style-')}` |"
                       for k, s in c["assets"].items() if k.startswith("style-"))
    return f"""# {c['title']}

{nav_markdown('road-density/collection.json')}

{c['description']}

## What the data describes

"Since the vector dataset is quite large, we also provide derived global road density rasters, to enable easier usage of the GRIP data" ([GLOBIO download page]({grip.GLOBIO_PAGE})). The grids are "global raster datasets of road density at a 5 arcminutes resolution (~8x8km)". The read-me in each zip gives the unit as "meters per km2 per cell" and the spatial reference as "WGS84, lat lon, degrees". Cells with no land are nodata (-9999); land cells with no road are 0.

## Uses and limits of use

- Mapping and modelling road pressure at a global scale, without reading the road vectors: the publisher made the grids "to enable easier usage of the GRIP data" (GLOBIO download page).
- Not for local analysis: a cell is about 8 km wide.
- The density is per km² of land in the cell, so coastal cells with little land can show very high values; multiply by the `land-area` grid to get metres of road per cell.

## Items

| Grid | Item | Upstream file | Type | Maximum | 98th percentile |
|---|---|---|---|---|---|
{rows}

The density grids are integers in m/km² and the land area grid is float32 in km². Statistics are in each item's `bands`.

## Quick start

Road length in one cell near Nairobi, from the COGs, with rasterio:

```python
import rasterio
base = "{grip.PUBLIC}/road-density"
lon, lat = 36.82, -1.29
with rasterio.open(f"{{base}}/total/total.tif") as d, rasterio.open(f"{{base}}/land-area/land-area.tif") as a:
    density = next(d.sample([(lon, lat)]))[0]   # m of road per km2 of land
    land = next(a.sample([(lon, lat)]))[0]      # km2 of land in the cell
print(density, land, density * land / 1000, "km of road")
```

More recipes are in [AGENTS.md](AGENTS.md).

## Overviews and styles

Each density grid has an RGBA overview, `overview-<item>.tif`, in the publisher's five classes (from `GRIP4_density_m_km2.lyr` in each zip). The colours are this mirror's. Zero and nodata are transparent. Each item also carries a `renders` entry that the data browser can apply to the data COG.

| Class | Colour |
|---|---|
{classes}

| Style | Id |
|---|---|
{styles}

## License and citation

The publisher states: "{PUBLISHER_LICENCE}" (GLOBIO download page). The grids are computed from all GRIP4 roads, including the roads from OpenStreetMap; attribute OpenStreetMap contributors as the `attribution` in [collection.json](collection.json) does. Cite: {grip.CITATION}

## Provenance

{c['processing_notes']}
"""


# ------------------------------------------------------------------ root

def root_readme(report: dict, rec: dict) -> str:
    return f"""# {ROOT_TITLE}

{nav_markdown('catalog.json')}

A Portolan mirror of GRIP4, the [Global Roads Inventory Project]({grip.GLOBIO_PAGE}) of PBL Netherlands Environmental Assessment Agency (Meijer et al. 2018): a global road network harmonised from nearly 60 source datasets, and the road density grids derived from it. The publisher ships the roads as zipped file geodatabases and the grids as ASCII grids; this mirror holds them as GeoParquet partitioned by the publisher's seven download regions, with map tiles, and as COGs.

| Collection | Id | What a row or item is |
|---|---|---|
| [{TITLES['roads']}]({grip.BROWSER}/roads/collection.json) ([README](roads/README.md)) | `roads` | one road feature; one item per download region |
| [{TITLES['road-density']}]({grip.BROWSER}/road-density/collection.json) ([README](road-density/README.md)) | `road-density` | one grid: total, the five road types, land area |

Row counts are `table:row_count` on the roads collection, regenerated at every sync. Start with the [agent guide](AGENTS.md).

## Licence

The publisher states: "{PUBLISHER_LICENCE}" GRIP4 also includes roads from OpenStreetMap, which are © OpenStreetMap contributors under the [ODbL]({ODBL_URL}). This mirror records both: `other` with links to CC0 1.0 and the ODbL on the roads, `{LICENSES['road-density']}` on the grids, and the OpenStreetMap credit in every `attribution`. See the [roads README](roads/README.md#licence-and-openstreetmap).

## Citation

{grip.CITATION} Data: [Zenodo, DOI {rec['doi']}](https://doi.org/{rec['doi']}).

## How this mirror stays current

GRIP4 was published in 2018. A [scheduled workflow]({grip.REPO}/blob/main/.github/workflows/sync.yml) asks Zenodo once a week for the newest version of the GRIP concept record and compares the md5 of every file this mirror reads. When one moves, it rebuilds the affected data and republishes; otherwise it does nothing. See the [repository README]({grip.REPO}#how-this-mirror-stays-current).
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data-dir", type=Path)
    args = ap.parse_args(argv)
    report = json.loads(REPORT.read_text())
    up = json.loads(UPSTREAM.read_text())
    codes = json.loads(CODES.read_text())
    rec = up["record"]
    if report["record_id"] != rec["record_id"]:
        raise SystemExit(f"build report is for record {report['record_id']}, upstream.json "
                         f"records {rec['record_id']}: rebuild the data first")
    for coll in COLLECTIONS:
        rep = report[coll]
        if coll == "roads":
            items = [region_item(r, p, rec, up["synced"]) for r, p in rep["partitions"].items()]
        else:
            items = [density_item(i, r, rec, up["synced"]) for i, r in rep["items"].items()]
        want = {i["id"] for i in items}
        for d in (CATALOG / coll).glob("*/"):
            if d.is_dir() and d.name != "styles" and d.name not in want:
                raise SystemExit(f"{d} has no item in the build report; remove it by hand")
        for item in items:
            dump(CATALOG / coll / item["id"] / f"{item['id']}.json", item)
        cpath = CATALOG / coll / "collection.json"
        mirror = (write_items_parquet(items, args.data_dir / coll / "items.parquet")
                  if args.data_dir else keep(cpath, "items"))
        if coll == "roads":
            c = roads_collection(rep, up, items, mirror)
            text = roads_readme(c, rep, rec, codes)
        else:
            c = density_collection(rep, up, items, mirror)
            text = density_readme(c, rep, rec)
        dump(cpath, c)
        (CATALOG / coll / "README.md").write_text(text)
    root = {
        "type": "Catalog", "stac_version": STAC, "stac_extensions": [PORTOLAN],
        "id": grip.SLUG, "title": ROOT_TITLE,
        "description": (
            "Mirror of GRIP4, the [Global Roads Inventory Project](" + grip.GLOBIO_PAGE + ") "
            "of PBL Netherlands Environmental Assessment Agency: the global road network "
            f"({report['roads']['rows'] / 1e6:.1f} million road features from nearly 60 "
            "sources, OpenStreetMap the largest) as GeoParquet partitioned by the publisher's seven regions with map "
            "tiles, and the 5 arc-minute road density grids as COGs. The publisher states "
            "CC0; the OpenStreetMap-derived roads are ODbL. Start with the "
            "[agent guide](AGENTS.md)."),
        "updated": up["synced"],
        "links": [
            link("root", "./catalog.json", "application/json", ROOT_TITLE),
            link("self", f"{grip.PUBLIC}/catalog.json", "application/json", ROOT_TITLE),
            link("describedby", "./README.md", "text/markdown", "Catalog README"),
            link("agents", "./AGENTS.md", "text/markdown", "Catalog agent guide"),
            link("icon", "./_assets/icon.png", "image/png",
                 "A road network motif (drawn for this mirror, not a PBL or GLOBIO logo)"),
            *provenance_links(rec),
            *[link("child", f"./{c}/collection.json", "application/json", TITLES[c])
              for c in COLLECTIONS],
            *nav_links("catalog.json", ROOT_TITLE),
        ],
    }
    dump(CATALOG / "catalog.json", root)
    (CATALOG / "README.md").write_text(root_readme(report, rec))
    print("catalog written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
