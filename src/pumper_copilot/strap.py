"""Strapping tables: convert a tank gauge (feet + inches) to barrels.

A strap table is a CSV with `inches,barrels` columns (lines starting with # are
comments). Barrels between table points are linearly interpolated.

The bundled tables are EXAMPLES computed for ideal flat-bottom vertical
cylinders. Real tanks need their own strap table: bottoms, internal deadwood,
tilt and shell thickness all change barrels per inch.
"""

from __future__ import annotations

import bisect
import csv
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

BUILTIN = {
    "210": "example_210bbl_10ft_x_15ft",
    "300": "example_300bbl_12ft_x_15ft",
    "400": "example_400bbl_12ft_x_20ft",
    "500": "example_500bbl_12ft_x_25ft",
}


@dataclass
class StrapTable:
    name: str
    inches: list[float]
    barrels: list[float]

    @property
    def max_inches(self) -> float:
        return self.inches[-1]

    @property
    def capacity_bbl(self) -> float:
        return self.barrels[-1]

    def to_barrels(self, total_inches: float) -> float:
        if total_inches < self.inches[0]:
            raise ValueError(f"gauge {total_inches} in is below the strap table start")
        if total_inches > self.max_inches:
            raise ValueError(
                f"gauge {total_inches:g} in is above the top of strap table "
                f"'{self.name}' ({self.max_inches:g} in)")
        i = bisect.bisect_left(self.inches, total_inches)
        if self.inches[i] == total_inches:
            return self.barrels[i]
        x0, x1 = self.inches[i - 1], self.inches[i]
        y0, y1 = self.barrels[i - 1], self.barrels[i]
        return y0 + (y1 - y0) * (total_inches - x0) / (x1 - x0)


def _parse(name: str, lines) -> StrapTable:
    rows = csv.DictReader(l for l in lines if l.strip() and not l.lstrip().startswith("#"))
    pts = sorted((float(r["inches"]), float(r["barrels"])) for r in rows)
    if len(pts) < 2:
        raise ValueError(f"strap table '{name}' needs at least two rows")
    xs = [p[0] for p in pts]
    if len(set(xs)) != len(xs):
        raise ValueError(f"strap table '{name}' has duplicate inch values")
    return StrapTable(name, xs, [p[1] for p in pts])


def builtin_names() -> list[str]:
    return sorted(BUILTIN.values())


def load_strap(ref: str, base_dir: str | Path | None = None) -> StrapTable:
    """Load a strap table by builtin alias (210/300/400/500), builtin name, or CSV path."""
    key = BUILTIN.get(str(ref).strip(), str(ref).strip())
    if key in BUILTIN.values():
        text = resources.files("pumper_copilot").joinpath("straps", key + ".csv").read_text()
        return _parse(key, text.splitlines())
    path = Path(ref)
    if not path.is_absolute() and base_dir is not None:
        path = Path(base_dir) / path
    if not path.exists():
        raise FileNotFoundError(
            f"strap table '{ref}' not found (builtins: 210, 300, 400, 500, or a CSV path)")
    return _parse(path.stem, path.read_text().splitlines())


def load_tank_config(path: str | Path) -> dict[tuple[str, str], StrapTable]:
    """tanks.csv: lease,tank,strap -> {(lease, tank): StrapTable}."""
    path = Path(path)
    out: dict[tuple[str, str], StrapTable] = {}
    with open(path, newline="") as fh:
        for r in csv.DictReader(l for l in fh if not l.lstrip().startswith("#")):
            out[(r["lease"].strip(), r["tank"].strip())] = load_strap(r["strap"], path.parent)
    return out
