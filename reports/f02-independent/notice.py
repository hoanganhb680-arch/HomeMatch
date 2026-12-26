"""Offline-only. Read the verified price schedule into an ephemeral evaluation workspace."""

import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

import pdfplumber

meta = json.loads(Path(__file__).with_suffix(".json").read_text("utf8"))
source = Path(sys.argv[1])
if hashlib.sha256(source.read_bytes()).hexdigest() != meta["sha256"]:
    raise ValueError("Unreviewed notice or revised price schedule")
first, last = meta["pages"]
units = {}
with pdfplumber.open(source) as pdf:
    for page in pdf.pages[first - 1 : last]:
        for line in page.extract_text().splitlines():
            fields = line.split()
            if len(fields) < 2 or not fields[0].isdecimal():
                continue
            cells = dict(zip(meta["columns"], fields, strict=True))
            price = int(cells["monthly_vnd"].replace(",", ""))
            area = Decimal(cells["usable_m2"])
            code = cells["code"]
            if (
                int(cells["ordinal"]) != len(units) + 1
                or code in units
                or price <= 0
                or not 0 < area <= Decimal(cells["gross_m2"])
                or not code.startswith(cells["tower"] + "-")
            ):
                raise ValueError("Unreliable row binding")
            units[code] = {"rent": price, "area": float(area), "page": page.page_number}
if len(units) != meta["count"]:
    raise ValueError("Missing units")
with Path(sys.argv[2]).open("x", encoding="utf8") as f:
    json.dump(units, f)
print(
    "Units",
    len(units),
    "range VND",
    min(i["rent"] for i in units.values()),
    max(i["rent"] for i in units.values()),
)
