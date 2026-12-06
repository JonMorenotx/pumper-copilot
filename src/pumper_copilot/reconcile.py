"""Reconcile a pumper gauge sheet against a SCADA export.

SCADA export CSV columns:
    date,lease,tank,level_in[,prod_bbl]
`level_in` is the tank level in total inches at gauge time. `prod_bbl` is the
optional production the SCADA/automation system reports for that tank and day.

Checks (all tolerances configurable):
    missing_gauge       SCADA has a reading but the pumper sheet does not
    missing_scada       pumper gauged a tank but SCADA has no reading
    level_mismatch      pumper and SCADA levels differ by more than tol_in inches
    over_capacity       gauge is above the top of the tank's strap table
    impossible_jump     level rose more than max_rise_bbl per day
    run_ticket_gap      level dropped more than drop_tol_bbl with no run ticket
    ticket_short        drop is larger than the ticket barrels (+ drop_tol_bbl)
    ticket_without_drop a run ticket was logged but the level did not fall
    ticket_no_tank      a run ticket has no tank, so it cannot be checked
    prod_mismatch       production implied by gauges + tickets differs from SCADA prod_bbl
    no_strap            a gauged tank has no strap table in tanks.csv
"""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from .sheet import Row
from .strap import StrapTable

SEVERITY = {
    "run_ticket_gap": "high", "impossible_jump": "high", "over_capacity": "high",
    "ticket_short": "high", "level_mismatch": "medium", "prod_mismatch": "medium",
    "ticket_without_drop": "medium", "missing_gauge": "medium", "missing_scada": "low",
    "ticket_no_tank": "low", "no_strap": "low",
}
SEV_ORDER = {"high": 0, "medium": 1, "low": 2}


@dataclass
class Tolerances:
    tol_in: float = 1.0          # pumper vs SCADA level, inches
    drop_tol_bbl: float = 5.0    # unexplained drop allowed (bbl)
    max_rise_bbl: float = 75.0   # max believable rise per tank per day (bbl)
    prod_tol_bbl: float = 2.0    # production vs SCADA prod_bbl, absolute (bbl)
    prod_tol_pct: float = 10.0   # ... or percent of SCADA prod_bbl, whichever is larger


@dataclass
class Exception_:
    date: str
    lease: str
    tank: str
    check: str
    severity: str
    detail: str


@dataclass
class DayLine:
    date: str
    lease: str
    tank: str
    gauge_in: float | None
    gauge_bbl: float | None
    scada_in: float | None
    tickets_bbl: float
    implied_prod_bbl: float | None
    scada_prod_bbl: float | None


@dataclass
class Result:
    exceptions: list[Exception_] = field(default_factory=list)
    lines: list[DayLine] = field(default_factory=list)
    field_notes: list[Row] = field(default_factory=list)


def read_scada(path) -> dict[tuple[str, str, str], dict]:
    out = {}
    with open(path, newline="") as fh:
        reader = csv.DictReader(l for l in fh if not l.lstrip().startswith("#"))
        need = {"date", "lease", "tank", "level_in"}
        if not need <= set(reader.fieldnames or []):
            raise ValueError(f"{path}: SCADA export needs columns {sorted(need)}")
        for r in reader:
            key = (r["date"].strip(), r["lease"].strip(), r["tank"].strip())
            lvl = (r.get("level_in") or "").strip()
            prod = (r.get("prod_bbl") or "").strip()
            out[key] = {"level_in": float(lvl) if lvl else None,
                        "prod_bbl": float(prod) if prod else None}
    return out


def _f(x: float) -> str:
    return f"{x:.1f}"


def reconcile(rows: list[Row], scada: dict, straps: dict[tuple[str, str], StrapTable],
              tol: Tolerances | None = None) -> Result:
    tol = tol or Tolerances()
    res = Result()
    add = lambda d, l, t, c, msg: res.exceptions.append(Exception_(d, l, t, c, SEVERITY[c], msg))

    gauges: dict[tuple[str, str, str], float] = {}
    tickets: dict[tuple[str, str, str], list[Row]] = defaultdict(list)
    for r in rows:
        if r.record == "tank" and r.total_inches is not None:
            gauges[(r.date, r.lease, r.tank)] = r.total_inches
        elif r.record in ("well_down", "issue"):
            res.field_notes.append(r)
        elif r.record == "run_ticket":
            if r.tank:
                tickets[(r.date, r.lease, r.tank)].append(r)
            else:
                add(r.date, r.lease, "", "ticket_no_tank",
                    f"ticket {r.ticket or '(no number)'} has no tank; cannot check it against gauges")

    tanks = sorted({(k[1], k[2]) for k in gauges} | {(k[1], k[2]) for k in scada})
    for lease, tank in tanks:
        strap = straps.get((lease, tank))
        dates = sorted({k[0] for k in gauges if k[1:] == (lease, tank)} |
                       {k[0] for k in scada if k[1:] == (lease, tank)})
        if strap is None and any(k[1:] == (lease, tank) for k in gauges):
            add(dates[0], lease, tank, "no_strap",
                "no strap table in tanks.csv; barrel checks skipped for this tank")

        def bbl(inches):
            if strap is None or inches is None or inches > strap.max_inches:
                return None
            return strap.to_barrels(inches)

        for d in dates:
            g = gauges.get((d, lease, tank))
            s = scada.get((d, lease, tank), {})
            s_in, s_prod = s.get("level_in"), s.get("prod_bbl")
            tix = tickets.get((d, lease, tank), [])
            tix_bbl = sum(float(t.value) for t in tix if t.value)

            if g is None and s_in is not None:
                add(d, lease, tank, "missing_gauge", f"SCADA shows {s_in:g} in; no pumper gauge")
            if g is not None and (d, lease, tank) not in scada:
                add(d, lease, tank, "missing_scada", f"pumper gauged {g:g} in; no SCADA reading")
            if g is not None and s_in is not None and abs(g - s_in) > tol.tol_in:
                diff = g - s_in
                extra = ""
                if bbl(g) is not None and bbl(s_in) is not None:
                    extra = f" (~{_f(abs(bbl(g) - bbl(s_in)))} bbl)"
                add(d, lease, tank, "level_mismatch",
                    f"pumper {g:g} in vs SCADA {s_in:g} in, off {diff:+g} in{extra}")
            if g is not None and strap is not None and g > strap.max_inches:
                add(d, lease, tank, "over_capacity",
                    f"gauge {g:g} in is above strap top {strap.max_inches:g} in")

            implied = None
            prev_day = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
            g_prev = gauges.get((prev_day, lease, tank))
            b, b_prev = bbl(g), bbl(g_prev)
            if b is not None and b_prev is not None:
                change = b - b_prev
                implied = change + tix_bbl
                if not tix and change > tol.max_rise_bbl:
                    add(d, lease, tank, "impossible_jump",
                        f"rose {_f(change)} bbl in one day (limit {tol.max_rise_bbl:g}); check gauge or tank id")
                if not tix and -change > tol.drop_tol_bbl:
                    add(d, lease, tank, "run_ticket_gap",
                        f"level fell {_f(-change)} bbl with no run ticket logged")
                if tix and change >= 0:
                    add(d, lease, tank, "ticket_without_drop",
                        f"ticket(s) {', '.join(t.ticket or '?' for t in tix)} logged but level rose {_f(change)} bbl")
                elif tix and tix_bbl and -change > tix_bbl + tol.drop_tol_bbl:
                    add(d, lease, tank, "ticket_short",
                        f"level fell {_f(-change)} bbl but tickets total {_f(tix_bbl)} bbl")
                flagged = not tix and (change > tol.max_rise_bbl or -change > tol.drop_tol_bbl)
                if s_prod is not None and not flagged:
                    allowed = max(tol.prod_tol_bbl, abs(s_prod) * tol.prod_tol_pct / 100)
                    if abs(implied - s_prod) > allowed:
                        add(d, lease, tank, "prod_mismatch",
                            f"gauges + tickets imply {_f(implied)} bbl; SCADA reports {_f(s_prod)} bbl")

            res.lines.append(DayLine(d, lease, tank, g, b, s_in, tix_bbl, implied, s_prod))

    res.exceptions.sort(key=lambda e: (SEV_ORDER[e.severity], e.date, e.lease, e.tank, e.check))
    return res


EXC_COLUMNS = ["date", "lease", "tank", "check", "severity", "detail"]


def exceptions_csv(res: Result) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=EXC_COLUMNS, lineterminator="\n")
    w.writeheader()
    for e in res.exceptions:
        w.writerow(asdict(e))
    return buf.getvalue()


def _cell(x, nd=1) -> str:
    if x is None:
        return "-"
    return f"{round(float(x), nd):g}"


def markdown_report(res: Result, title: str = "Lease reconciliation", summary: str | None = None) -> str:
    out = [f"# {title}", ""]
    counts = defaultdict(int)
    for e in res.exceptions:
        counts[e.severity] += 1
    out.append(f"**{len(res.exceptions)} exceptions**: {counts['high']} high, "
               f"{counts['medium']} medium, {counts['low']} low.")
    out.append("")
    if summary:
        out += ["## Summary (AI-generated by Grok; verify against the table below)", "", summary, ""]
    out += ["## Exceptions", ""]
    if res.exceptions:
        out += ["| Severity | Date | Lease | Tank | Check | Detail |", "|---|---|---|---|---|---|"]
        for e in res.exceptions:
            out.append(f"| {e.severity} | {e.date} | {e.lease} | {e.tank or '-'} | {e.check} | {e.detail} |")
    else:
        out.append("No exceptions at the current tolerances.")
    if res.field_notes:
        out += ["", "## Field notes from the pumper", "", "| Date | Lease | Type | Well | Note |", "|---|---|---|---|---|"]
        for r in res.field_notes:
            out.append(f"| {r.date} | {r.lease} | {r.record.replace('_', ' ')} | {r.well or '-'} | {r.note} |")
    out += ["", "## Daily tank detail", "",
            "| Date | Lease | Tank | Gauge (in) | Gauge (bbl) | SCADA (in) | Tickets (bbl) | Implied prod (bbl) | SCADA prod (bbl) |",
            "|---|---|---|---|---|---|---|---|---|"]
    for l in sorted(res.lines, key=lambda x: (x.lease, x.tank, x.date)):
        out.append(f"| {l.date} | {l.lease} | {l.tank} | {_cell(l.gauge_in, 2)} | {_cell(l.gauge_bbl)} | "
                   f"{_cell(l.scada_in, 2)} | {_cell(l.tickets_bbl)} | {_cell(l.implied_prod_bbl)} | "
                   f"{_cell(l.scada_prod_bbl)} |")
    out += ["", "_Barrels come from the strap tables in tanks.csv. Example strap tables are idealized "
            "and are not valid for real tanks._", ""]
    return "\n".join(out)
