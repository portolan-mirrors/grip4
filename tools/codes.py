#!/usr/bin/env python3
"""Read the publisher's code list (GRIP4_AttributeDescription.xlsx) into tools/codes.json.

    python3 tools/codes.py --work ../grip4-work

The workbook (Zenodo record 6420961, also inside every regional zip) has one
sheet, CODELIST. Columns A to G list each attribute block: the attribute name
(A), its UNSDI-T name (B), the column name in the data (C, lower case, on the
block's first row), the code (D) and its description (E); the road source
block adds the source URL (F) and category (G). Columns J and K list every
country name with its ISO 3166-1 numeric code, the values of gp_rcy.

Some codes are spreadsheet formulas (=D29+1): each is the code above plus
one, and is evaluated here the same way. Header rows whose code is text
("ID", "YYYY", "ISO1 code ...") are skipped.

The output keeps the publisher's wording unchanged. tools/build_data.py
decodes the integer columns with it and make_catalog.py quotes it.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import grip  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tools" / "codes.json"
FORMULA = re.compile(r"^=D(\d+)\+1$")


def parse(path: Path) -> dict:
    import openpyxl

    ws = openpyxl.load_workbook(path)["CODELIST"]
    codes: dict[str, dict] = {}
    names: dict[str, dict] = {}
    countries: dict[str, str] = {}
    current = None
    by_row: dict[int, int] = {}
    for row in ws.iter_rows(min_row=2):
        cell = {c.column_letter: c.value for c in row}
        n = row[0].row
        if cell.get("J") is not None and isinstance(cell.get("K"), int):
            countries[str(cell["K"])] = str(cell["J"]).strip()
        if cell.get("C"):
            current = str(cell["C"]).strip().lower()
            codes.setdefault(current, {})
            names[current] = {"attribute": str(cell.get("A") or "").strip(),
                              "unsdi": str(cell.get("B") or "").strip()}
        elif cell.get("A") and current:
            # a block heading without a column name ends the previous block
            current = None
        if not current:
            continue
        if cell.get("B") and not cell.get("C"):
            names[current]["unsdi_name"] = str(cell["B"]).strip()
        d = cell.get("D")
        if isinstance(d, str) and FORMULA.match(d):
            prev = int(FORMULA.match(d).group(1))
            if prev not in by_row:
                raise SystemExit(f"{path.name}: D{n} = {d} names a row with no code")
            d = by_row[prev] + 1
        if not isinstance(d, int) or cell.get("E") is None:
            continue
        by_row[n] = d
        entry = {"label": str(cell["E"]).strip()}
        if cell.get("F"):
            entry["url"] = str(cell["F"]).strip()
        if cell.get("G"):
            entry["category"] = str(cell["G"]).strip()
        codes[current][str(d)] = entry if len(entry) > 1 else entry["label"]
    return {"source": grip.ATTRIBUTE_XLSX, "attributes": names, "codes": codes,
            "countries": countries}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, default=Path("../grip4-work"))
    a = ap.parse_args()
    out = parse(a.work / "raw" / grip.ATTRIBUTE_XLSX)
    want = {"gp_rtp", "gp_rex", "gp_rav", "gp_rrg", "gp_rcy", "gp_rse", "gp_rsi", "gp_rsy",
            "gp_gripreg"}
    missing = want - set(out["codes"])
    if missing:
        raise SystemExit(f"code list has no block for {sorted(missing)}")
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT}: " + ", ".join(f"{k} {len(v)}" for k, v in out["codes"].items())
          + f", {len(out['countries'])} countries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
