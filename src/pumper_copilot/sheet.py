"""Gauge sheet data model and CSV input/output.

A gauge sheet is a flat CSV. Each row is one record from a pumper's day:

record      meaning                          key columns
---------   ------------------------------   ---------------------------------
tank        a tank gauge                     tank, kind (oil/water), feet, inches
pressure    a pressure reading               well, kind (casing/tubing), value (psi)
well_down   a well reported down             well, note
run_ticket  a run ticket / haul              tank, kind, ticket, value (bbl, optional)
issue       anything else worth flagging     well (optional), note
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Iterable

COLUMNS = ["date", "lease", "record", "tank", "well", "kind", "feet", "inches",
           "value", "unit", "ticket", "note"]

RECORD_TYPES = {"tank", "pressure", "well_down", "run_ticket", "issue"}


@dataclass
class Row:
    date: str = ""
    lease: str = ""
    record: str = ""
    tank: str = ""
    well: str = ""
    kind: str = ""
    feet: str = ""
    inches: str = ""
    value: str = ""
    unit: str = ""
    ticket: str = ""
    note: str = ""

    @property
    def total_inches(self) -> float | None:
        if self.record != "tank" or self.feet == "":
            return None
        return float(self.feet) * 12 + float(self.inches or 0)


def fmt_num(x: float | int | None) -> str:
    if x is None:
        return ""
    x = float(x)
    return str(int(x)) if x.is_integer() else f"{x:g}"


def write_sheet(rows: Iterable[Row], path: str | Path | None, handle=None) -> None:
    def _write(fh):
        w = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow(asdict(r))

    if handle is not None:
        _write(handle)
    else:
        with open(path, "w", newline="") as fh:
            _write(fh)


def read_sheet(path: str | Path) -> list[Row]:
    names = {f.name for f in fields(Row)}
    with open(path, newline="") as fh:
        reader = csv.DictReader(fh)
        missing = {"date", "lease", "record"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing columns {sorted(missing)}")
        return [Row(**{k: (v or "").strip() for k, v in rec.items() if k in names})
                for rec in reader]
