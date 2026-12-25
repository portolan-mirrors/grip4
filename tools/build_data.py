#!/usr/bin/env python3
"""Convert the GRIP4 downloads into this mirror's files.

    python3 tools/build_data.py --work ../grip4-work [--memory 40GB] [--threads 16]
                                [--skip-tiles] [--tiles-only] [--rasters-only]

Input: the zips in <work>/raw (tools/fetch.py), tools/codes.json (the
publisher's code list, tools/codes.py) and the record summary in
tools/upstream.json. Output, under <work>/publish/:

    roads/<region>/<region>.parquet       one partition per GRIP region
    roads/roads.pmtiles                   all regions, Web Mercator tiles
    road-density/<id>/<id>.tif            one COG per density grid, and land area
    road-density/overview-<id>.tif        8-bit RGBA picture of each density grid

and tools/build_report.json (row counts, extents, sizes, checksums, value
counts, raster statistics, guard results).

Roads. Each partition keeps every upstream column and value of the
regional file geodatabase unchanged (`Shape` is renamed `geometry`), and adds:
`length_m`, the geodesic length on the WGS 84 ellipsoid (DuckDB
ST_Length_Spheroid); one label column per coded column, decoded with the
publisher's code list (null where the code list has no entry for the value);
and a GeoParquet 1.1 bbox covering column. Rows are sorted on a Hilbert curve
over the region's extent, then OBJECTID. `gpio check all` must pass.

Guards (the build stops before writing on any failure): every region file
is present and non-empty; OBJECTID is unique within the region; every row's
gp_gripreg equals the region of its file, so no row is in two files (a few
geometries are: `repeats` in the build report counts them);
every geometry is a non-empty MULTILINESTRING; every GP_RTP value is in the
code list; the row count of each written file equals the count read.

Density grids. Each ASCII grid becomes a COG (DEFLATE, 512 px tiles,
internal overviews by averaging; the data type and the -9999 nodata are
kept). Guards: the grid is 4320 x 2160 cells of 5 arc-minutes from -180,-90;
the total grid is the sum of the five type grids within 5 m/km2 in every
cell where all six have a value (GRIP4: at most 2); each density grid is
nodata exactly where the land area grid is 0.

The build report also records, for the roads, the extra copies of repeated
geometries (rows beyond the first with a byte-identical geometry), in all,
per file and across files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grip  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "tools" / "build_report.json"
UPSTREAM = ROOT / "tools" / "upstream.json"
CODES = ROOT / "tools" / "codes.json"

# Upstream column -> the label column this mirror adds, decoded with the code list.
LABELS = {
    "GP_RTP": "road_type", "GP_REX": "road_existence", "GP_RAV": "road_availability",
    "GP_RRG": "road_region", "GP_RSE": "road_surface", "GP_RCY": "country",
    "GP_RSI": "source_name",
}
UPSTREAM_COLUMNS = ["OBJECTID", "GP_RTP", "GP_REX", "GP_RAV", "GP_RRG", "GP_RCY", "GP_RSE",
                    "GP_RSI", "GP_RSY", "gp_gripreg", "Shape_Length"]
COUNT_COLUMNS = ["GP_RTP", "GP_REX", "GP_RAV", "GP_RRG", "GP_RSE", "GP_RSI", "GP_RCY"]
ROW_GROUP = 100_000

# Map tiles: the styled columns and the labels a reader clicks for.
TILE_COLUMNS = ["OBJECTID", "GP_RTP", "road_type", "road_surface", "country", "source_name",
                "GP_RSY", "gp_gripreg"]
# Highways from zoom 0; each lower road type joins at a deeper zoom; every
# road from zoom 9 (the -j filter).
TYPE_MINZOOM = {1: 0, 2: 3, 3: 5, 4: 7, 5: 9}
TILE_MAXZOOM = 12


def zoom_filter() -> str:
    clauses = ["any"] + [["all", [">=", "$zoom", z], ["==", "GP_RTP", t]]
                         for t, z in TYPE_MINZOOM.items()]
    clauses.append([">=", "$zoom", max(TYPE_MINZOOM.values())])
    return json.dumps({"*": clauses})


TILE_ARGS = ["-Z0", f"-z{TILE_MAXZOOM}", "--simplification=4", "-j", zoom_filter(),
             "--drop-smallest-as-needed", "--maximum-tile-bytes=1500000"]


def file_multihash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return "1220" + h.hexdigest()


def connect(memory: str, threads: int, tmp: Path):
    import duckdb

    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial")
    con.execute(f"SET memory_limit='{memory}'; SET threads={threads}; "
                f"SET temp_directory='{tmp}'; SET preserve_insertion_order=false; "
                "SET geometry_always_xy = true")
    return con


def q(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


# ------------------------------------------------------------------ extract

def zip_md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_fresh(zpath: Path, dest: Path, members: list[str]) -> None:
    """Extract members of zpath into dest, reusing dest only when a marker
    records the md5 of this very zip; otherwise clear dest first, so a
    replaced zip never leaves old files behind."""
    marker = dest / ".source-md5"
    md5 = zip_md5(zpath)
    if marker.exists() and marker.read_text().strip() == md5 \
            and all((dest / m).exists() for m in members):
        return
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(dest, members)
    marker.write_text(md5 + "\n")


def extract_region(work: Path, n: int, drop_zip: bool) -> Path:
    """The file geodatabase of region n, extracted under <work>/extract."""
    zpath = work / "raw" / grip.region_zip(n)
    dest = work / "extract" / f"region{n}"
    with zipfile.ZipFile(zpath) as z:
        members = [m for m in z.namelist() if m.startswith(f"GRIP4_region{n}.gdb/")]
    if not members:
        raise SystemExit(f"{zpath.name} has no GRIP4_region{n}.gdb")
    extract_fresh(zpath, dest, members)
    if drop_zip:
        zpath.unlink()
    return dest / f"GRIP4_region{n}.gdb"


def extract_density(work: Path, stem: str) -> dict[str, Path]:
    """The ASCII grids of one density zip: its density grid and the land area grid."""
    zpath = work / "raw" / grip.density_zip(stem)
    dest = work / "extract" / f"density-{stem}"
    out = {}
    with zipfile.ZipFile(zpath) as z:
        for m in z.namelist():
            low = m.lower()
            if low == f"grip4_{stem}_dens_m_km2.asc":
                out["density"] = dest / m
            elif low == "grip4_area_land_km2.asc":
                out["land"] = dest / m
    if "density" not in out:
        raise SystemExit(f"{zpath.name} has no grip4_{stem}_dens_m_km2.asc")
    extract_fresh(zpath, dest, [p.name for p in out.values()])
    return out


# ------------------------------------------------------------------ roads

def lookup_table(con, codes: dict) -> None:
    """codes.json as a table: (col, code, label)."""
    rows = []
    for col in LABELS:
        block = codes["countries"] if col == "GP_RCY" else codes["codes"][col.lower()]
        for k, v in block.items():
            rows.append((col, int(k), v["label"] if isinstance(v, dict) else v))
    con.execute("CREATE OR REPLACE TEMP TABLE lk (col VARCHAR, code INTEGER, label VARCHAR)")
    con.executemany("INSERT INTO lk VALUES (?, ?, ?)", rows)
    src = [(int(k), v["category"]) for k, v in codes["codes"]["gp_rsi"].items()]
    con.execute("CREATE OR REPLACE TEMP TABLE lk_cat (code INTEGER, category VARCHAR)")
    con.executemany("INSERT INTO lk_cat VALUES (?, ?)", src)


def guards(con, gdb: Path, n: int, codes: dict) -> int:
    row = con.execute(
        f"SELECT count(*), count(DISTINCT OBJECTID), "
        f"count(*) FILTER (WHERE gp_gripreg IS DISTINCT FROM {n}), "
        f"count(*) FILTER (WHERE Shape IS NULL OR ST_IsEmpty(Shape)), "
        f"count(*) FILTER (WHERE ST_GeometryType(Shape)::VARCHAR <> 'MULTILINESTRING') "
        f"FROM ST_Read({q(gdb)})").fetchone()
    rows, ids, badreg, empty, badtype = row
    if rows == 0 or ids != rows or badreg or empty or badtype:
        raise SystemExit(f"guard: region {n}: rows={rows} distinct OBJECTID={ids} "
                         f"gp_gripreg not {n}={badreg} null or empty={empty} "
                         f"not MULTILINESTRING={badtype}")
    known = {int(k) for k in codes["codes"]["gp_rtp"]}
    bad = con.execute(f"SELECT DISTINCT GP_RTP FROM ST_Read({q(gdb)}) "
                      f"WHERE GP_RTP IS NULL OR GP_RTP NOT IN {tuple(sorted(known))}").fetchall()
    if bad:
        raise SystemExit(f"guard: region {n}: GP_RTP values not in the code list: {bad}")
    return rows


def geo_metadata(bbox: list[float]) -> str:
    """GeoParquet 1.1 metadata with the bbox covering (CRS omitted: OGC:CRS84)."""
    return json.dumps({
        "version": "1.1.0", "primary_column": "geometry",
        "columns": {"geometry": {
            "encoding": "WKB", "geometry_types": ["MultiLineString"], "bbox": bbox,
            "covering": {"bbox": {k: ["bbox", k] for k in ("xmin", "ymin", "xmax", "ymax")}}}}})


def write_partition(con, gdb: Path, dst: Path, n_in: int) -> int:
    ext = [float(v) for v in con.execute(
        f"SELECT min(ST_XMin(Shape)), min(ST_YMin(Shape)), max(ST_XMax(Shape)), "
        f"max(ST_YMax(Shape)) FROM ST_Read({q(gdb)})").fetchone()]
    box = "{'min_x': %r, 'min_y': %r, 'max_x': %r, 'max_y': %r}::BOX_2D" % tuple(ext)
    geo = geo_metadata(ext).replace("'", "''")
    joins = "\n".join(
        f"LEFT JOIN lk AS l_{c} ON l_{c}.col = '{c}' AND l_{c}.code = s.{c}" for c in LABELS)
    labels = ", ".join(f"l_{c}.label AS {name}" for c, name in LABELS.items())
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = dst.with_name(dst.stem + ".tmp.parquet")
    con.execute(f"""
        COPY (SELECT {', '.join('s.' + c for c in UPSTREAM_COLUMNS)},
                     ST_Length_Spheroid(s.Shape) AS length_m,
                     {labels}, cat.category AS source_category,
                     ST_AsWKB(s.Shape) AS geometry,
                     struct_pack(xmin := ST_XMin(s.Shape)::DOUBLE,
                                 ymin := ST_YMin(s.Shape)::DOUBLE,
                                 xmax := ST_XMax(s.Shape)::DOUBLE,
                                 ymax := ST_YMax(s.Shape)::DOUBLE) AS bbox
              FROM ST_Read({q(gdb)}) s
              {joins}
              LEFT JOIN lk_cat cat ON cat.code = s.GP_RSI
              ORDER BY ST_Hilbert(s.Shape, {box}), s.OBJECTID)
        TO {q(tmp_out)} (FORMAT parquet, COMPRESSION zstd, COMPRESSION_LEVEL 9,
                         ROW_GROUP_SIZE {ROW_GROUP}, GEOPARQUET_VERSION 'NONE',
                         KV_METADATA {{geo: '{geo}'}})""")
    n_out = con.execute(f"SELECT count(*) FROM {q(tmp_out)}").fetchone()[0]
    if n_in != n_out:
        raise SystemExit(f"guard: {dst} has {n_out} rows, read {n_in}")
    res = subprocess.run(["gpio", "check", "all", str(tmp_out)], capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"gpio check failed on {dst}:\n{res.stdout}{res.stderr}")
    tmp_out.replace(dst)
    return n_out


def describe(con, path: Path) -> dict:
    row = con.execute(
        f"SELECT count(*), min(bbox.xmin), min(bbox.ymin), max(bbox.xmax), max(bbox.ymax), "
        f"sum(length_m) FROM {q(path)}").fetchone()
    counts = {}
    for c in COUNT_COLUMNS:
        counts[c] = {str(k): v for k, v in con.execute(
            f"SELECT {c}, count(*) FROM {q(path)} GROUP BY 1 ORDER BY 1 NULLS FIRST").fetchall()}
    km_by_type = {str(k): round(v / 1000) for k, v in con.execute(
        f"SELECT GP_RTP, sum(length_m) FROM {q(path)} GROUP BY 1 ORDER BY 1").fetchall()}
    osm = con.execute(f"SELECT count(*), coalesce(sum(length_m), 0) FROM {q(path)} "
                      "WHERE GP_RSI = 54").fetchone()
    schema = [(r[0], r[1]) for r in con.execute(f"DESCRIBE SELECT * FROM {q(path)}").fetchall()]
    return {"rows": row[0], "bbox": [round(v, 6) for v in row[1:5]],
            "length_km": round(row[5] / 1000), "length_km_by_type": km_by_type,
            "osm_rows": osm[0], "osm_length_km": round(osm[1] / 1000),
            "file:size": path.stat().st_size, "file:checksum": file_multihash(path),
            "value_counts": counts, "schema": schema}


def pmtiles_header(path: Path) -> dict:
    import struct

    with path.open("rb") as f:
        h = f.read(127)
    if h[:7] != b"PMTiles":
        raise SystemExit(f"{path} is not a PMTiles v3 archive")
    minlon, minlat, maxlon, maxlat = (struct.unpack("<i", h[i:i + 4])[0] / 1e7
                                      for i in (102, 106, 110, 114))
    clon, clat = (struct.unpack("<i", h[i:i + 4])[0] / 1e7 for i in (119, 123))
    return {"minzoom": h[100], "maxzoom": h[101], "center_zoom": h[118],
            "center": [round(clon, 6), round(clat, 6)],
            "bounds": [round(minlon, 6), round(minlat, 6), round(maxlon, 6), round(maxlat, 6)]}


# The PMTiles header's centre: tippecanoe puts it at the densest tile at the
# maximum zoom; a viewer opening the archive should see the whole world.
TILE_CENTER = (10.0, 20.0, 1)


def set_center(path: Path, lon: float, lat: float, zoom: int) -> None:
    """Rewrite the centre zoom and position of a PMTiles v3 header in place."""
    import struct

    with path.open("r+b") as f:
        h = bytearray(f.read(127))
        if h[:7] != b"PMTiles" or h[7] != 3:
            raise SystemExit(f"{path} is not a PMTiles v3 archive")
        h[118] = zoom
        h[119:123] = struct.pack("<i", round(lon * 1e7))
        h[123:127] = struct.pack("<i", round(lat * 1e7))
        f.seek(0)
        f.write(h)


def build_tiles(con, parts: list[Path], out: Path, tmp: Path) -> dict:
    seq = tmp / "roads.geojsonl"
    sel = ", ".join(TILE_COLUMNS)
    union = " UNION ALL ".join(f"SELECT {sel}, round(length_m) AS length_m, "
                               f"geometry FROM {q(p)}"
                               for p in parts)
    con.execute(f"COPY ({union}) TO {q(seq)} (FORMAT gdal, DRIVER 'GeoJSONSeq', "
                "LAYER_CREATION_OPTIONS 'COORDINATE_PRECISION=6')")
    tmp_out = out.with_name(out.stem + ".tmp.pmtiles")
    cmd = ["tippecanoe", "-o", str(tmp_out), "--force", "-l", "roads",
           "-P", "--temporary-directory", str(tmp), "--quiet",
           "--attribution", grip.TILE_ATTRIBUTION, *TILE_ARGS, str(seq)]
    subprocess.run(cmd, check=True)
    seq.unlink()
    set_center(tmp_out, *TILE_CENTER)
    tmp_out.replace(out)
    return {"file:size": out.stat().st_size, "file:checksum": file_multihash(out),
            "layer": "roads", "columns": TILE_COLUMNS + ["length_m"], **pmtiles_header(out),
            "args": TILE_ARGS}


# ------------------------------------------------------------------ rasters

def to_cog(src: Path, dst: Path) -> dict:
    import numpy as np
    import rasterio
    import rasterio.shutil

    with rasterio.open(src) as ds:
        if (ds.width, ds.height) != (4320, 2160):
            raise SystemExit(f"guard: {src.name} is {ds.width} x {ds.height}, not 4320 x 2160")
        t = ds.transform
        if abs(t.a - 1 / 12) > 1e-9 or abs(t.e + 1 / 12) > 1e-9 or abs(t.c + 180) > 1e-6 \
                or abs(t.f - 90) > 1e-6:
            raise SystemExit(f"guard: {src.name} grid {t} is not 5 arc-minutes from -180,90")
        arr = ds.read(1, masked=True)
        nodata = ds.nodata
        dtype = ds.dtypes[0]
    valid = arr.compressed()
    stats = {"minimum": float(valid.min()), "maximum": float(valid.max()),
             "mean": float(valid.mean()), "stddev": float(valid.std()),
             "valid_percent": round(100 * valid.size / arr.size, 4)}
    pct = {str(p): float(np.percentile(valid, p)) for p in (50, 90, 98, 99)}
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.stem + ".tmp.tif")
    plain = dst.with_name(dst.stem + ".plain.tif")
    with rasterio.open(plain, "w", driver="GTiff", width=4320, height=2160, count=1,
                       dtype=dtype, crs="EPSG:4326",
                       transform=rasterio.transform.from_origin(-180, 90, 1 / 12, 1 / 12),
                       nodata=nodata) as out:
        out.write(arr.filled(nodata), 1)
        out.update_tags(1, STATISTICS_MINIMUM=stats["minimum"],
                        STATISTICS_MAXIMUM=stats["maximum"], STATISTICS_MEAN=stats["mean"],
                        STATISTICS_STDDEV=stats["stddev"],
                        STATISTICS_VALID_PERCENT=stats["valid_percent"])
    rasterio.shutil.copy(str(plain), str(tmp), driver="COG", compress="DEFLATE",
                         predictor=2 if dtype.startswith("int") else 3, blocksize=512,
                         overview_resampling="average")
    plain.unlink()
    with rasterio.open(tmp) as ds:
        if ds.overviews(1) == [] or "STATISTICS_MEAN" not in ds.tags(1):
            raise SystemExit(f"{tmp}: no overviews or statistics after the COG copy")
    tmp.replace(dst)
    return {"file:size": dst.stat().st_size, "file:checksum": file_multihash(dst),
            "data_type": dtype, "nodata": nodata, "statistics": stats, "percentiles": pct,
            "shape": [2160, 4320], "transform": [1 / 12, 0.0, -180.0, 0.0, -1 / 12, 90.0]}


def sum_guard(paths: dict[str, Path]) -> dict:
    """The total grid equals the sum of the five type grids within 5 m/km2, in
    every cell where all six grids have a value."""
    import numpy as np
    import rasterio

    arrs = {}
    for k, p in paths.items():
        with rasterio.open(p) as ds:
            arrs[k] = ds.read(1, masked=True).astype("float64")
    types = [arrs[s] for s in ("tp1", "tp2", "tp3", "tp4", "tp5")]
    mask = np.ma.getmaskarray(arrs["total"])
    for a in types:
        mask = mask | np.ma.getmaskarray(a)
    total = arrs["total"].filled(0)[~mask]
    parts = sum(a.filled(0) for a in types)[~mask]
    diff = np.abs(total - parts)
    off = int((diff > 5).sum())
    if off:
        raise SystemExit(f"guard: the total grid differs from the sum of the type grids by "
                         f"more than 5 m/km2 in {off} of {total.size} cells")
    return {"cells_compared": int(total.size), "cells_over_5": off,
            "max_abs_difference": float(diff.max())}


def mask_guard(paths: dict[str, Path], land: Path) -> dict:
    """Each density grid is nodata exactly where the land area grid is 0."""
    import rasterio

    with rasterio.open(land) as ds:
        sea = ds.read(1) == 0
    out = {}
    for k, p in paths.items():
        with rasterio.open(p) as ds:
            nodata = ds.read(1) == ds.nodata
        out[k] = int((nodata != sea).sum())
    if any(out.values()):
        raise SystemExit(f"guard: density nodata and zero land area differ in cells {out}")
    return {"mismatched_cells": out}


def overview(src: Path, dst: Path) -> dict:
    """8-bit RGBA picture of a density grid in the publisher's five classes."""
    import numpy as np
    import rasterio
    import rasterio.shutil
    from rasterio.enums import ColorInterp

    with rasterio.open(src) as ds:
        v = ds.read(1, masked=True).astype("float64")
        transform, crs = ds.transform, ds.crs
    filled = v.filled(np.nan)
    edges = [c["max"] for c in grip.DENSITY_CLASSES[:-1]]
    cls = (np.digitize(filled, edges, right=True) + 1).astype("uint8")
    cls[np.ma.getmaskarray(v) | ~np.isfinite(filled) | (filled <= 0)] = 0
    lut = np.zeros((256, 4), np.uint8)
    for i, c in enumerate(grip.DENSITY_CLASSES, 1):
        hx = c["color"].lstrip("#")
        lut[i] = (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), 255)
    bands = lut[cls].transpose(2, 0, 1)
    h, w = cls.shape
    tmp = dst.with_name(dst.stem + ".plain.tif")
    with rasterio.open(tmp, "w", driver="GTiff", height=h, width=w, count=4, dtype="uint8",
                       crs=crs, transform=transform, photometric="RGB", alpha="YES",
                       tiled=True, blockxsize=512, blockysize=512) as out:
        out.write(bands)
        out.colorinterp = [ColorInterp.red, ColorInterp.green, ColorInterp.blue,
                           ColorInterp.alpha]
        for i, band in enumerate(bands, 1):
            out.update_tags(i, STATISTICS_MINIMUM=int(band.min()),
                            STATISTICS_MAXIMUM=int(band.max()),
                            STATISTICS_MEAN=float(band.mean()),
                            STATISTICS_STDDEV=float(band.std()), STATISTICS_VALID_PERCENT=100)
    rasterio.shutil.copy(str(tmp), str(dst), driver="COG", compress="DEFLATE",
                         overview_resampling="nearest", blocksize=512)
    tmp.unlink()
    counts = {str(k): int(n) for k, n in zip(*np.unique(cls, return_counts=True))}
    return {"file:size": dst.stat().st_size, "file:checksum": file_multihash(dst),
            "class_counts": counts}


def build_rasters(work: Path, pub: Path) -> dict:
    out: dict = {"items": {}, "overviews": {}}
    grids: dict[str, Path] = {}
    land = None
    for stem, (iid, _title) in grip.DENSITY.items():
        files = extract_density(work, stem)
        grids[stem] = files["density"]
        if "land" in files:
            if land is None:
                land = files["land"]
            elif file_multihash(land) != file_multihash(files["land"]):
                raise SystemExit("guard: the land area grids in the density zips differ")
        dst = pub / "road-density" / iid / f"{iid}.tif"
        out["items"][iid] = {**to_cog(files["density"], dst), "source_zip": grip.density_zip(stem),
                             "source_member": files["density"].name}
        out["overviews"][iid] = overview(dst, pub / "road-density" / f"overview-{iid}.tif")
        print(f"road-density/{iid}: {out['items'][iid]['file:size'] / 1e6:.1f} MB")
    if land is None:
        raise SystemExit("guard: no density zip holds grip4_area_land_km2.asc")
    iid = grip.LAND_AREA_ID
    out["items"][iid] = {**to_cog(land, pub / "road-density" / iid / f"{iid}.tif"),
                         "source_zip": grip.density_zip("total"), "source_member": land.name}
    out["sum_guard"] = sum_guard(grids)
    out["mask_guard"] = mask_guard(grids, land)
    return out


# ------------------------------------------------------------------ main

def repeats(con, paths: list[Path]) -> dict:
    """Extra copies of repeated geometries: rows beyond the first that carry a
    byte-identical geometry, in all and per file, their length, and the number
    of geometries found in more than one file."""
    files = ", ".join(f"'{p}'" for p in paths)
    con.execute(f"""CREATE OR REPLACE TEMP TABLE geom_hash AS
        SELECT regexp_extract(filename, '([a-z-]+)\\.parquet$', 1) AS f, length_m,
               hash(ST_AsWKB(geometry)) AS h
        FROM read_parquet([{files}], filename = true)""")
    total, distinct, km = con.execute(
        "SELECT count(*), count(DISTINCT h), (sum(length_m) - (SELECT sum(l) FROM "
        "(SELECT any_value(length_m) AS l FROM geom_hash GROUP BY h))) / 1000 "
        "FROM geom_hash").fetchone()
    per_file = dict(con.execute(
        "SELECT f, count(*) - count(DISTINCT h) FROM geom_hash GROUP BY f").fetchall())
    cross = con.execute(
        "SELECT count(*) FROM (SELECT h FROM geom_hash GROUP BY h "
        "HAVING count(DISTINCT f) > 1)").fetchone()[0]
    con.execute("DROP TABLE geom_hash")
    return {"repeated_rows": total - distinct, "repeated_pct": round(100 * (total - distinct) / total, 2),
            "repeated_km": round(km), "repeated_rows_by_file": per_file,
            "geometries_in_two_files": cross}


def roads(a, con, codes: dict, pub: Path, old: dict) -> dict:
    lookup_table(con, codes)
    parts = {}
    for n, (rid, _name) in grip.REGIONS.items():
        gdb = extract_region(a.work, n, a.drop_zip)
        rows = guards(con, gdb, n, codes)
        dst = pub / "roads" / rid / f"{rid}.parquet"
        write_partition(con, gdb, dst, rows)
        parts[rid] = {"region": n, **describe(con, dst)}
        if a.drop_zip:
            shutil.rmtree(gdb.parent)
        print(f"roads/{rid}: {rows} rows, {parts[rid]['file:size'] / 1e6:.0f} MB", flush=True)
    tiles_path = pub / "roads" / "roads.pmtiles"
    if a.skip_tiles and tiles_path.exists():
        tiles = old["roads"]["pmtiles"]
    else:
        tiles = build_tiles(con, [pub / "roads" / r / f"{r}.parquet" for r in parts],
                            tiles_path, a.work / "tmp")
    return {"partitions": parts, "pmtiles": tiles,
            "rows": sum(p["rows"] for p in parts.values()),
            "length_km": sum(p["length_km"] for p in parts.values()),
            "osm_rows": sum(p["osm_rows"] for p in parts.values()),
            "osm_length_km": sum(p["osm_length_km"] for p in parts.values()),
            "repeats": repeats(con, [pub / "roads" / r / f"{r}.parquet" for r in parts])}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--memory", default="40GB")
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--skip-tiles", action="store_true",
                    help="keep the PMTiles already in <work>/publish")
    ap.add_argument("--tiles-only", action="store_true",
                    help="rebuild only the PMTiles from the partitions in <work>/publish")
    ap.add_argument("--rasters-only", action="store_true",
                    help="rebuild only the density COGs and overviews")
    ap.add_argument("--drop-zip", action="store_true",
                    help="delete each zip and extracted geodatabase once converted "
                         "(for a CI runner's small disk)")
    a = ap.parse_args()
    a.work = a.work.resolve()
    up = json.loads(UPSTREAM.read_text())
    codes = json.loads(CODES.read_text())
    pub = a.work / "publish"
    tmp = a.work / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    old = json.loads(REPORT.read_text()) if REPORT.exists() else {}
    report = {"record_id": up["record"]["record_id"], **old}
    report["record_id"] = up["record"]["record_id"]
    if a.tiles_only:
        con = connect(a.memory, a.threads, tmp)
        parts = old["roads"]["partitions"]
        paths = [pub / "roads" / r / f"{r}.parquet" for r in parts]
        for r, p in zip(parts, paths):
            if file_multihash(p) != parts[r]["file:checksum"]:
                raise SystemExit(f"{p} is not the partition the build report records")
        report["roads"]["pmtiles"] = build_tiles(con, paths, pub / "roads" / "roads.pmtiles",
                                                 tmp)
    else:
        report["road-density"] = build_rasters(a.work, pub)
        if not a.rasters_only:
            con = connect(a.memory, a.threads, tmp)
            report["roads"] = roads(a, con, codes, pub, old)
    REPORT.write_text(json.dumps(report, indent=1) + "\n")
    print(f"wrote {REPORT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
