#!/usr/bin/env python3
"""Keep the mirror in step with GRIP on Zenodo.

    python3 tools/sync.py --work ../grip4-work [--dry-run] [--force]
                          [--memory 40GB] [--threads 16] [--drop-zip] [--host zenodo|pbl]

GRIP4 was published in 2018 as Zenodo record 6420961 (concept record
6420960). Each run:

1. Probe, cheaply: one request to Zenodo's API for the newest version of the
   concept record (tools/fetch.py latest_record). It is compared with
   tools/upstream.json: the record id and the md5 of every file this mirror
   reads (seven regional file geodatabases, six density grids, the code
   list). Equal: the run records the time of the check in
   tools/upstream.json, prints `changed=false` and stops. The workflow
   publishes nothing and commits nothing on such a run.
2. Licence guard: the run stops when the record's description no longer
   carries the publisher's CC-0 statement or its licence field changes
   (today `cc-by-4.0`, which disagrees with the description; see README).
3. A new record or a changed file (or --force): download the files
   (serially, with backoff, md5-checked), re-read the code list
   (tools/codes.py), and rebuild. When only density grids changed, only the
   rasters are rebuilt (tools/build_data.py --rasters-only); otherwise both
   collections. Then the thumbnails (roads: when a chiitiler server answers;
   density: always), the metadata and items.parquet (tools/make_catalog.py),
   and the quotation gate (tests/test_quotes.py).
4. Print `changed=true` and leave the files to upload in <work>/publish.
   The workflow uploads the data first and the metadata last.

A failure anywhere after the probe restores tools/upstream.json,
tools/build_report.json, tools/codes.json and every generated catalog file,
so the next run sees the same change.

In GitHub Actions it also writes `changed=` to $GITHUB_OUTPUT.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fetch  # noqa: E402
import grip  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "tools" / "upstream.json"
STATE = [ROOT / "tools" / "upstream.json", ROOT / "tools" / "build_report.json",
         ROOT / "tools" / "codes.json"]
LICENCE_FIELD = "cc-by-4.0"
CC0_STATEMENT = "is provided under a"
PY = sys.executable


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def output(**kv) -> None:
    gh = os.environ.get("GITHUB_OUTPUT")
    for k, v in kv.items():
        print(f"{k}={v}")
        if gh:
            with open(gh, "a") as f:
                f.write(f"{k}={v}\n")


def changed_files(current: dict, latest: dict) -> list[str]:
    """The files this mirror reads whose md5 differs (or that are new or gone)."""
    out = []
    for key in grip.wanted_files():
        old = current["files"].get(key, {}).get("checksum")
        new = latest["files"].get(key, {}).get("checksum")
        if old != new:
            out.append(key)
    return out


def decide(current: dict, latest: dict) -> str | None:
    """Why a rebuild is due, or None when the published release is current."""
    if latest["record_id"] != current["record_id"]:
        return (f"new record {latest['record_id']} (version {latest['version']}, published "
                f"{latest['publication_date']}) replaces {current['record_id']}")
    moved = changed_files(current, latest)
    if moved:
        return f"record {latest['record_id']}: changed files {', '.join(moved)}"
    return None


def rasters_only(current: dict, latest: dict) -> bool:
    """True when only density grids moved on the same record."""
    moved = changed_files(current, latest)
    return (latest["record_id"] == current["record_id"] and bool(moved)
            and all(k.startswith("GRIP4_density_") for k in moved))


def licence_ok(latest: dict, description: str) -> str | None:
    """Why the licence needs a review, or None."""
    if latest.get("license") != LICENCE_FIELD:
        return f"the record's licence field is {latest.get('license')!r}, not {LICENCE_FIELD!r}"
    text = " ".join(description.split())
    if CC0_STATEMENT not in text or "CC-0" not in text:
        return "the record description no longer carries the publisher's CC-0 statement"
    return None


def generated() -> list[Path]:
    cat = ROOT / "catalog"
    return [p for p in cat.rglob("*") if p.is_file()
            and p.suffix in (".json", ".md", ".png")
            and p.name != "AGENTS.md" and p.parent.name != "_assets"]


def snapshot() -> Path:
    d = Path(tempfile.mkdtemp(prefix="grip4-sync-"))
    for p in STATE + generated():
        if p.exists():
            dst = d / p.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
    return d


def restore(snap: Path) -> None:
    for p in STATE + generated():
        if not (snap / p.relative_to(ROOT)).exists():
            p.unlink(missing_ok=True)
    for src in snap.rglob("*"):
        if src.is_file():
            dst = ROOT / src.relative_to(snap)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def chiitiler_up(port: int) -> bool:
    try:
        urllib.request.urlopen(f"http://localhost:{port}/health", timeout=5).read()
        return True
    except OSError:
        return False


def run(*args: str) -> None:
    print("+ " + " ".join(args), flush=True)
    subprocess.run([PY, *args], check=True, cwd=ROOT)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--memory", default="40GB")
    ap.add_argument("--threads", type=int, default=16)
    ap.add_argument("--drop-zip", action="store_true",
                    help="delete the zip after extraction (small CI disks)")
    ap.add_argument("--host", choices=["zenodo", "pbl"], default="zenodo",
                    help="where the bytes come from; the md5 is always Zenodo's")
    ap.add_argument("--port", type=int, default=int(os.environ.get("CHIITILER_PORT", 13654)))
    a = ap.parse_args()
    up = json.loads(UPSTREAM.read_text())
    latest = fetch.latest_record()
    why = licence_ok(latest, fetch.record_description(latest["record_id"]))
    if why:
        raise SystemExit(f"{why}: review the licence before mirroring")
    reason = decide(up["record"], latest)
    if reason is None and not a.force:
        print(f"record {latest['record_id']} ({latest['version']}) is the published release")
        if not a.dry_run:
            up["checked"] = now()
            UPSTREAM.write_text(json.dumps(up, indent=1) + "\n")
        output(changed="false")
        return 0
    reason = reason or f"--force: rebuild record {latest['record_id']}"
    if a.dry_run:
        print(f"dry run: would rebuild: {reason}")
        output(changed="false")
        return 0
    print(f"rebuild: {reason}")
    only_rasters = not a.force and rasters_only(up["record"], latest)
    snap = snapshot()
    try:
        a.work.mkdir(parents=True, exist_ok=True)
        fetch.download(latest, a.work, host=a.host)
        stamp = now()
        if latest["record_id"] != up["record"]["record_id"]:
            up.setdefault("history", []).insert(0, {
                k: up["record"][k] for k in ("record_id", "doi", "version", "publication_date")})
        up.update(record=latest, checked=stamp, synced=stamp)
        UPSTREAM.write_text(json.dumps(up, indent=1) + "\n")
        run("tools/codes.py", "--work", str(a.work))
        build = ["tools/build_data.py", "--work", str(a.work), "--memory", a.memory,
                 "--threads", str(a.threads)]
        if only_rasters:
            build.append("--rasters-only")
        if a.drop_zip:
            build.append("--drop-zip")
        run(*build)
        run("tools/make_catalog.py", "--data-dir", str(a.work / "publish"))
        try:
            run("tools/thumbnail_density.py", "--data-dir", str(a.work / "publish"))
        except subprocess.CalledProcessError:
            print("density thumbnail render failed; the previous thumbnail stays")
        if not only_rasters and chiitiler_up(a.port):
            try:
                run("tools/thumbnail.py", "--data-dir", str(a.work / "publish"),
                    "--port", str(a.port))
            except subprocess.CalledProcessError:
                print("roads thumbnail render failed; the previous thumbnail stays")
        elif not only_rasters:
            print(f"no chiitiler on port {a.port}; the previous roads thumbnail stays")
        run("tools/make_catalog.py", "--data-dir", str(a.work / "publish"))
        # Every quotation must still be in the new release's texts.
        print("+ tests/test_quotes.py", flush=True)
        subprocess.run([PY, "tests/test_quotes.py"], check=True, cwd=ROOT,
                       env={**os.environ, "QUOTE_SOURCES_DIR": str(a.work / "raw")})
    except BaseException:
        restore(snap)
        print("sync failed; restored the state files and the catalog", file=sys.stderr)
        raise
    finally:
        shutil.rmtree(snap, ignore_errors=True)
    output(changed="true")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
