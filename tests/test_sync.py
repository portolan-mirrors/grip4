#!/usr/bin/env python3
"""Unit tests of the sync decision, the licence guard and the code-list parser
(no network).

    python3 tests/test_sync.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import fetch  # noqa: E402
import grip  # noqa: E402
import sync  # noqa: E402


def rec(record_id: str, change: dict | None = None, licence: str = "cc-by-4.0") -> dict:
    files = {k: {"size": 1, "checksum": "md5:aa"} for k in grip.wanted_files()}
    files["GRIP4_Region1_vector_shp.zip"] = {"size": 1, "checksum": "md5:ff"}
    for k, v in (change or {}).items():
        files[k] = {"size": 1, "checksum": v}
    return {"record_id": record_id, "version": "Version 4 - 2018", "license": licence,
            "publication_date": "2018-05-23", "doi": f"10.5281/zenodo.{record_id}",
            "files": files}


fails = 0


def check(name: str, ok: bool) -> None:
    global fails
    print(("ok    " if ok else "FAIL  ") + name)
    fails += not ok


base = rec("1")
check("same record and files: nothing due", sync.decide(base, rec("1")) is None)
check("new record: due", "new record 2" in (sync.decide(base, rec("2")) or ""))
check("a changed region zip: due, full rebuild",
      "GRIP4_Region3_vector_fgdb.zip" in (sync.decide(base, rec("1", {
          "GRIP4_Region3_vector_fgdb.zip": "md5:bb"})) or "")
      and not sync.rasters_only(base, rec("1", {"GRIP4_Region3_vector_fgdb.zip": "md5:bb"})))
check("a changed density zip only: rasters only",
      sync.rasters_only(base, rec("1", {"GRIP4_density_tp2.zip": "md5:bb"})))
check("a file the mirror does not read is ignored",
      sync.decide(base, rec("1", {"GRIP4_Region1_vector_shp.zip": "md5:cc"})) is None)
gone = rec("1")
del gone["files"]["GRIP4_density_tp5.zip"]
check("a file removed upstream is due", "GRIP4_density_tp5.zip" in (sync.decide(base, gone) or ""))

desc = "<p>GRIP4 is provided under a&nbsp;<a href='x'>Creative Commons License (CC-0)</a> and</p>"
check("licence guard passes on today's record", sync.licence_ok(base, desc) is None)
check("licence guard stops on a new licence field",
      sync.licence_ok(rec("1", licence="cc-by-nc-4.0"), desc) is not None)
check("licence guard stops when the CC-0 statement is gone",
      sync.licence_ok(base, "<p>All rights reserved.</p>") is not None)

up = json.loads((ROOT / "tools" / "upstream.json").read_text())
check("upstream.json records the md5 and sha256 of every file read",
      all(up["record"]["files"][k]["checksum"].startswith("md5:")
          and len(up["record"]["files"][k].get("sha256", "")) == 64
          for k in grip.wanted_files()))
codes = json.loads((ROOT / "tools" / "codes.json").read_text())
check("code list: formula codes are evaluated (GP_RRG 11 to 25)",
      codes["codes"]["gp_rrg"].get("11") == "Western Europe"
      and codes["codes"]["gp_rrg"].get("25") == "Greenland")
check("code list: OpenStreetMap is source 54",
      codes["codes"]["gp_rsi"]["54"]["label"] == "OpenStreetmap (OSM)")


def fake_download(host: str) -> tuple[dict, dict]:
    """Run fetch.download with the network stubbed; returns (hosts per key, record)."""
    import contextlib
    import io
    import tempfile

    seen: dict[str, str] = {}
    saved = (fetch.download_file, fetch.sha256_file, fetch.get_json, fetch._open, fetch.time.sleep)

    def dl(record_id, key, dest, md5, h="zenodo"):
        seen[key] = h
        return dest

    fetch.download_file = dl
    fetch.sha256_file = lambda p: "0" * 64
    fetch.get_json = lambda url: {"metadata": {"description": ""}}
    fetch._open = lambda url, timeout=120: contextlib.nullcontext(io.BytesIO(b""))
    fetch.time.sleep = lambda s: None
    try:
        r = rec("1")
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "raw").mkdir()
            fetch.download(r, Path(d), host=host)
    finally:
        (fetch.download_file, fetch.sha256_file, fetch.get_json, fetch._open,
         fetch.time.sleep) = saved
    return seen, r


for host in ("zenodo", "pbl"):
    seen, r = fake_download(host)
    check(f"--host {host}: every file read is fetched and gets a sha256",
          set(seen) == set(grip.wanted_files())
          and all("sha256" in r["files"][k] for k in grip.wanted_files()))
    check(f"--host {host}: the code list comes from Zenodo, the rest from {host}",
          seen[grip.ATTRIBUTE_XLSX] == "zenodo"
          and all(h == host for k, h in seen.items() if k != grip.ATTRIBUTE_XLSX))
raise SystemExit(1 if fails else 0)
