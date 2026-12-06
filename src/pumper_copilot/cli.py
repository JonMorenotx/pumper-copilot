"""Command line interface: pumper-copilot parse | barrels | reconcile | straps."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from . import __version__, grok
from .reconcile import Tolerances, exceptions_csv, markdown_report, read_scada, reconcile
from .regex_parser import parse_notes
from .sheet import read_sheet, write_sheet
from .strap import builtin_names, load_strap, load_tank_config


def _err(msg: str) -> None:
    print(f"pumper-copilot: {msg}", file=sys.stderr)


def cmd_parse(a) -> int:
    text = sys.stdin.read() if a.notes == "-" else Path(a.notes).read_text()
    year = a.year or date.today().year
    engine = a.engine
    if engine == "auto":
        engine = "grok" if grok.have_key() else "regex"
        if engine == "regex":
            _err("XAI_API_KEY not set; using the offline regex parser")
    if engine == "grok":
        try:
            rows = grok.parse_with_grok(text, lease=a.lease, day=a.date, year=year, model=a.model)
        except grok.GrokError as exc:
            if a.engine == "grok":
                _err(str(exc))
                return 2
            _err(f"Grok parse failed ({exc}); falling back to the offline regex parser")
            rows = parse_notes(text, lease=a.lease, day=a.date, default_year=year)
    else:
        rows = parse_notes(text, lease=a.lease, day=a.date, default_year=year)

    if a.output:
        write_sheet(rows, a.output)
        _err(f"wrote {len(rows)} rows to {a.output} (engine: {engine})")
    else:
        write_sheet(rows, None, handle=sys.stdout)
    return 0


def cmd_barrels(a) -> int:
    if a.sheet:
        if not a.tanks:
            _err("--sheet needs --tanks tanks.csv to know each tank's strap table")
            return 2
        straps = load_tank_config(a.tanks)
        rows = read_sheet(a.sheet)
        for r in rows:
            if r.record == "tank" and r.total_inches is not None:
                strap = straps.get((r.lease, r.tank))
                if strap is None:
                    r.note = (r.note + " no strap table").strip()
                    continue
                try:
                    r.value, r.unit = f"{strap.to_barrels(r.total_inches):.2f}", "bbl"
                except ValueError as exc:
                    r.note = (r.note + f" {exc}").strip()
        if a.output:
            write_sheet(rows, a.output)
            _err(f"wrote {a.output}")
        else:
            write_sheet(rows, None, handle=sys.stdout)
        return 0
    if a.feet is None:
        _err("give FEET [INCHES] or --sheet")
        return 2
    strap = load_strap(a.strap)
    total = a.feet * 12 + (a.inches or 0)
    bbl = strap.to_barrels(total)
    print(f"{a.feet:g} ft {a.inches or 0:g} in = {total:g} in = {bbl:.2f} bbl  (strap: {strap.name})")
    if strap.name.startswith("example_"):
        _err("note: example strap table (ideal cylinder). Use your tank's real strap table for actual volumes.")
    return 0


def cmd_reconcile(a) -> int:
    rows = read_sheet(a.sheet)
    scada = read_scada(a.scada)
    straps = load_tank_config(a.tanks) if a.tanks else {}
    tol = Tolerances(tol_in=a.tol_in, drop_tol_bbl=a.drop_tol, max_rise_bbl=a.max_rise,
                     prod_tol_bbl=a.prod_tol, prod_tol_pct=a.prod_tol_pct)
    res = reconcile(rows, scada, straps, tol)
    csv_text = exceptions_csv(res)
    summary = None
    if a.grok_summary:
        try:
            summary = grok.summarize_with_grok(csv_text, model=a.model)
        except grok.GrokError as exc:
            _err(f"Grok summary skipped: {exc}")
    md = markdown_report(res, title=a.title, summary=summary)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "exceptions.csv").write_text(csv_text)
    (out / "report.md").write_text(md)
    high = sum(e.severity == "high" for e in res.exceptions)
    print(f"{len(res.exceptions)} exceptions ({high} high). Wrote {out/'report.md'} and {out/'exceptions.csv'}")
    return 1 if (a.fail_on_high and high) else 0


def cmd_straps(a) -> int:
    for name in builtin_names():
        s = load_strap(name)
        print(f"{name:32} {s.max_inches:5g} in tall  {s.capacity_bbl:7.1f} bbl  "
              f"{s.capacity_bbl / s.max_inches:.4f} bbl/in")
    print("These are EXAMPLE ideal-cylinder tables. Real tanks need their own strap table.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pumper-copilot", description=__doc__)
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("parse", help="turn free-text pumper notes into a gauge sheet CSV")
    s.add_argument("notes", help="notes text file, or - for stdin")
    s.add_argument("-o", "--output", help="gauge sheet CSV to write (default: stdout)")
    s.add_argument("--engine", choices=["auto", "grok", "regex"], default="auto",
                   help="auto = Grok if XAI_API_KEY is set, else offline regex (default)")
    s.add_argument("--model", default=None, help=f"Grok model (default {grok.DEFAULT_MODEL})")
    s.add_argument("--lease", default="", help="lease name if the notes don't include one")
    s.add_argument("--date", default="", help="YYYY-MM-DD if the notes don't include one")
    s.add_argument("--year", type=int, default=0, help="year for dates written without one")
    s.set_defaults(func=cmd_parse)

    s = sub.add_parser("barrels", help="convert feet/inches to barrels with a strap table")
    s.add_argument("feet", type=float, nargs="?")
    s.add_argument("inches", type=float, nargs="?", default=0)
    s.add_argument("--strap", default="210", help="210/300/400/500 example, or a strap CSV path")
    s.add_argument("--sheet", help="add barrels to every tank row of a gauge sheet")
    s.add_argument("--tanks", help="tanks.csv mapping lease,tank -> strap")
    s.add_argument("-o", "--output")
    s.set_defaults(func=cmd_barrels)

    s = sub.add_parser("reconcile", help="compare a gauge sheet with a SCADA export")
    s.add_argument("sheet", help="gauge sheet CSV (from parse)")
    s.add_argument("scada", help="SCADA export CSV: date,lease,tank,level_in[,prod_bbl]")
    s.add_argument("--tanks", help="tanks.csv mapping lease,tank -> strap (enables barrel checks)")
    s.add_argument("--out-dir", default="report", help="folder for report.md and exceptions.csv")
    s.add_argument("--tol-in", type=float, default=1.0, help="level tolerance, inches (default 1)")
    s.add_argument("--drop-tol", type=float, default=5.0, help="unexplained drop tolerance, bbl (default 5)")
    s.add_argument("--max-rise", type=float, default=75.0, help="max rise per tank per day, bbl (default 75)")
    s.add_argument("--prod-tol", type=float, default=2.0, help="production tolerance, bbl (default 2)")
    s.add_argument("--prod-tol-pct", type=float, default=10.0, help="production tolerance, %% (default 10)")
    s.add_argument("--grok-summary", action="store_true", help="add a plain-English Grok summary to report.md")
    s.add_argument("--model", default=None)
    s.add_argument("--title", default="Lease reconciliation")
    s.add_argument("--fail-on-high", action="store_true", help="exit 1 if any high-severity exception")
    s.set_defaults(func=cmd_reconcile)

    s = sub.add_parser("straps", help="list the bundled example strap tables")
    s.set_defaults(func=cmd_straps)
    return p


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return a.func(a)
    except (FileNotFoundError, ValueError) as exc:
        _err(str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
