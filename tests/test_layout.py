#!/usr/bin/env python3
"""Check the collection layout and the stac-geoparquet item index.

Structure (always): every collection with item links has an `items` asset
(role collection-mirror, ./items.parquet), its item directories match the
regions in tools/build_report.json, and each item's data asset names a
partition of the report with the same size and checksum. A collection with
no item links (a single-file collection, PORTO-CORE-017 and rashid
PTL-COL-001) is exempt from the items.parquet rule; none exists today, and
the exemption is tested below so a future one does not fail by mistake.
Region items (roads) and grid items (road-density) both come from the
build report.

Bytes (when LAYOUT_DATA_DIR names the built publish directory, or the
default ../grip4-work/publish exists and CI_LIGHT is unset): items.parquet
exists for each collection with items, is stac-geoparquet (stac_version,
assets, bbox, geometry columns) with one row per item, and its size and
checksum match the collection asset.

    python3 tests/test_layout.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
sys.path.insert(0, str(ROOT / "tools"))

import make_catalog  # noqa: E402

errors: list[str] = []


def needs_items_parquet(coll: dict) -> bool:
    """A collection that links items needs items.parquet; a single-file one does not."""
    return any(lk["rel"] == "item" for lk in coll["links"])


# The exemption itself, on two synthetic collections.
assert needs_items_parquet({"links": [{"rel": "item", "href": "./a/a.json"}]})
assert not needs_items_parquet({"links": [{"rel": "root", "href": "../catalog.json"}],
                                "assets": {"data": {"href": "./data.parquet"}}})

report = json.loads((ROOT / "tools" / "build_report.json").read_text())
data_dir = os.environ.get("LAYOUT_DATA_DIR")
if not data_dir and not os.environ.get("CI_LIGHT") and (ROOT / "../grip4-work/publish").exists():
    data_dir = str(ROOT / "../grip4-work/publish")

def expected(cid: str) -> dict[str, dict]:
    """item id -> {file:size, file:checksum} of its data asset, from the build report."""
    rep = report[cid]
    return rep["partitions"] if cid == "roads" else rep["items"]


SUFFIX = {"roads": "parquet", "road-density": "tif"}

for cid in make_catalog.COLLECTIONS:
    coll = json.loads((CATALOG / cid / "collection.json").read_text())
    items = [lk for lk in coll["links"] if lk["rel"] == "item"]
    if not needs_items_parquet(coll):
        continue
    a = coll["assets"].get("items")
    if not a or a["href"] != "./items.parquet" or a["roles"] != ["collection-mirror"]:
        errors.append(f"{cid}: no items asset with role collection-mirror at ./items.parquet")
    dirs = sorted(p.name for p in (CATALOG / cid).iterdir() if p.is_dir() and p.name != "styles")
    want = sorted(expected(cid))
    if dirs != want:
        errors.append(f"{cid}: item directories {dirs} differ from the report's items {want}")
    if len(items) != len(want):
        errors.append(f"{cid}: {len(items)} item links for {len(want)} items")
    for iid, part in expected(cid).items():
        item = json.loads((CATALOG / cid / iid / f"{iid}.json").read_text())
        d = item["assets"]["data"]
        if d["href"] != f"./{iid}.{SUFFIX[cid]}":
            errors.append(f"{cid}/{iid}: data href {d['href']}")
        if (d["file:size"], d["file:checksum"]) != (part["file:size"], part["file:checksum"]):
            errors.append(f"{cid}/{iid}: data size or checksum differs from the report")
    if data_dir and a:
        path = Path(data_dir) / cid / "items.parquet"
        if not path.exists():
            errors.append(f"{cid}: {path} is missing")
            continue
        import pyarrow.parquet as pq

        t = pq.read_table(path)
        for col in ("stac_version", "assets", "bbox", "geometry", "id"):
            if col not in t.column_names:
                errors.append(f"{cid}: items.parquet has no {col} column")
        if t.num_rows != len(items):
            errors.append(f"{cid}: items.parquet has {t.num_rows} rows for {len(items)} items")
        blob = path.read_bytes()
        if (len(blob), "1220" + hashlib.sha256(blob).hexdigest()) != (a["file:size"],
                                                                    a["file:checksum"]):
            errors.append(f"{cid}: items.parquet size or checksum differs from the asset")

for e in errors:
    print(f"error  {e}")
print(f"layout: {len(errors)} error(s)" + ("" if data_dir else " (structure only)"))
raise SystemExit(1 if errors else 0)
