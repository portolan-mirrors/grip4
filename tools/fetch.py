#!/usr/bin/env python3
"""Read the newest GRIP record on Zenodo and download its files, gently.

    python3 tools/fetch.py probe                    # print the newest record
    python3 tools/fetch.py download --work DIR      # regional fgdb, density grids, docs

Zenodo rate-limits automated clients. Every request here is serial, sends a
generic User-Agent (tools/grip.py), and backs off on 429, 403 and 5xx:
it waits the Retry-After header when there is one, otherwise 60 s, 120 s,
240 s. After the last retry it raises, so a run that Zenodo refuses stops
instead of hammering it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grip  # noqa: E402

RETRY_CODES = {403, 429, 500, 502, 503, 504}
WAITS = (60, 120, 240)


def _open(url: str, timeout: int = 120):
    req = urllib.request.Request(url, headers={"User-Agent": grip.USER_AGENT,
                                               "Accept": "application/json, */*"})
    for attempt in range(len(WAITS) + 1):
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRY_CODES or attempt == len(WAITS):
                raise
            retry_after = exc.headers.get("Retry-After", "")
            wait = int(retry_after) if retry_after.isdigit() else WAITS[attempt]
            print(f"zenodo answered {exc.code} for {url}; waiting {wait} s", file=sys.stderr)
            time.sleep(wait)
        except urllib.error.URLError as exc:
            if attempt == len(WAITS):
                raise
            print(f"network error for {url} ({exc.reason}); waiting {WAITS[attempt]} s",
                  file=sys.stderr)
            time.sleep(WAITS[attempt])
    raise AssertionError("unreachable")


def get_json(url: str) -> dict:
    with _open(url) as r:
        return json.load(r)


def latest_record() -> dict:
    """The newest version of the GRIP concept record, as a small summary.

    One request: /records/<concept>/versions/latest redirects to the newest
    version's record JSON.
    """
    rec = get_json(f"{grip.ZENODO_API}/{grip.CONCEPT_RECID}/versions/latest")
    files = {f["key"]: {"size": f["size"], "checksum": f["checksum"]} for f in rec["files"]}
    meta = rec["metadata"]
    return {
        "record_id": str(rec["id"]),
        "doi": meta.get("doi") or rec.get("doi"),
        "version": meta.get("version"),
        "publication_date": meta.get("publication_date"),
        "license": (meta.get("license") or {}).get("id"),
        "updated": rec.get("updated"),
        "files": files,
    }


def record_description(record_id: str) -> str:
    """The HTML description of a record (one more request, 2 s after the last)."""
    time.sleep(2)
    return get_json(f"{grip.ZENODO_API}/{record_id}")["metadata"].get("description") or ""


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(record_id: str, key: str, dest: Path, expect_md5: str,
                  host: str = "zenodo") -> Path:
    """Download one record file to dest, checked against Zenodo's md5.

    host "zenodo" reads the record's file; host "pbl" reads the same file name
    from the publisher's own download directory (grip.PBL_DOWNLOADS), which
    serves the same bytes faster. Either way the md5 Zenodo lists must match.
    A file already at dest with the right md5 is kept (no request).
    """
    want = expect_md5.removeprefix("md5:")
    if dest.exists() and md5_file(dest) == want:
        print(f"have  {dest.name} (md5 matches)")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + f".{host}.part")
    url = (f"{grip.ZENODO_API}/{record_id}/files/{key}/content" if host == "zenodo"
           else grip.PBL_DOWNLOADS + key)
    print(f"get   {url}")
    with _open(url, timeout=600) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f, 1 << 22)
    got = md5_file(tmp)
    if got != want:
        tmp.unlink()
        raise SystemExit(f"{key}: md5 {got} does not match the record's {want}")
    tmp.replace(dest)
    return dest


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def download(rec: dict, work: Path, docs_only: bool = False, host: str = "zenodo",
             reverse: bool = False) -> dict[str, Path]:
    """The files of `rec` that the build reads, into work/raw.

    Serial, one request at a time and at least 2 s apart (Zenodo is a
    fragile host). Records the sha256 of each file in rec["files"][key]["sha256"].
    """
    keys = [grip.ATTRIBUTE_XLSX] if docs_only else grip.wanted_files()
    if reverse:
        keys.reverse()
    out = {}
    for key in keys:
        if key not in rec["files"]:
            raise SystemExit(f"record {rec['record_id']} has no file {key}")
        out[key] = download_file(rec["record_id"], key, work / "raw" / key,
                                 rec["files"][key]["checksum"],
                                 # the PBL portal does not serve the code list
                                 "zenodo" if key == grip.ATTRIBUTE_XLSX else host)
        rec["files"][key]["sha256"] = sha256_file(out[key])
        time.sleep(2)  # serial and spaced
    # The texts the catalog quotes, for tests/test_quotes.py: the record's
    # description and the publisher's download page.
    raw = work / "raw"
    meta = get_json(f"{grip.ZENODO_API}/{rec['record_id']}")["metadata"]
    (raw / grip.RECORD_DESCRIPTION).write_text(meta.get("description") or "")
    time.sleep(2)
    with _open(grip.GLOBIO_PAGE) as r:
        (raw / grip.GLOBIO_PAGE_FILE).write_bytes(r.read())
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe", "download"])
    ap.add_argument("--work", type=Path, default=Path("../grip4-work"))
    ap.add_argument("--docs-only", action="store_true")
    ap.add_argument("--host", choices=["zenodo", "pbl"], default="zenodo",
                    help="where the bytes come from; the md5 is always Zenodo's")
    ap.add_argument("--reverse", action="store_true", help="fetch the files in reverse order")
    a = ap.parse_args()
    rec = latest_record()
    if a.cmd == "probe":
        print(json.dumps(rec, indent=1))
        return 0
    download(rec, a.work, a.docs_only, a.host, a.reverse)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
