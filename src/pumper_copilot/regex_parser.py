"""Deterministic, offline parser for pumper notes.

Handles the common shorthand pumpers write on a tally book or phone:

    12/01/2026 Example Lease A
    T1 12ft 3in, T2 9-6 1/2, water tank 4ft, casing 120psi, well 3 down, pump jack belt
    ran T2 ticket 40117 110 bbl

It is intentionally conservative: anything it does not recognize becomes an
`issue` row with the original text, so nothing the pumper wrote is dropped.
The Grok engine (grok.py) handles messier writing; this parser is the fallback
and what the tests run against.
"""

from __future__ import annotations

import re
from datetime import date

from .sheet import Row, fmt_num

DATE_RE = re.compile(r"^\s*(?P<d>(\d{4})-(\d{1,2})-(\d{1,2})|(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?)\b")
FRACTION = r"(?:\d+(?:\.\d+)?(?:\s+\d/\d)?|\d/\d)"
LEVEL_FT_IN = re.compile(
    rf"(?P<ft>\d+)\s*(?:ft|feet|foot|')\s*(?:(?P<in>{FRACTION})\s*(?:in|inch|inches|\")?)?",
    re.I)
LEVEL_DASH = re.compile(rf"(?P<ft>\d+)\s*-\s*(?P<in>{FRACTION})")
TANK_ID = re.compile(r"\b(?:t|tk|tank)\s*#?\s*(?P<n>\d+)\b", re.I)
WATER_TANK = re.compile(r"\b(?:water\s*tank|wtr\s*tank|w/t|wt|sw\s*tank)(?:\s*#\s*(?P<n>\d+)|(?P<n2>\d+))?(?![\w-])",
                        re.I)
PRESSURE = re.compile(r"\b(?P<kind>casing|csg|tubing|tbg)\s*(?:pressure|press)?\s*(?P<psi>\d+(?:\.\d+)?)\s*(?:psi|#)?",
                      re.I)
WELL = re.compile(r"\b(?:well|wl)\s*#?\s*(?P<w>[A-Za-z]?\d+[A-Za-z]?)\b|#(?P<w2>\d+)\b", re.I)
WELL_DOWN = re.compile(
    r"\b(?:well|wl)\s*#?\s*(?P<w>[A-Za-z]?\d+[A-Za-z]?)\s*(?:is\s+)?"
    r"(?P<state>down|off|dead|shut\s*-?\s*in|s/i)\b(?P<rest>.*)", re.I)
TICKET_HINT = re.compile(r"\b(?:ran|run|ticket|tkt|haul(?:ed)?|sold)\b", re.I)
TICKET_NO = re.compile(r"\b(?:ticket|tkt|rt)\s*#?\s*(?P<no>[A-Za-z0-9-]*\d[A-Za-z0-9-]*)", re.I)
BBL = re.compile(r"(?P<bbl>\d+(?:\.\d+)?)\s*(?:bbls?|barrels?)\b", re.I)


def _inches(text: str | None) -> float:
    if not text:
        return 0.0
    text = text.strip()
    total = 0.0
    for part in text.split():
        if "/" in part:
            n, d = part.split("/")
            total += float(n) / float(d)
        else:
            total += float(part)
    return total


def _normalize_date(m: re.Match, default_year: int) -> str:
    g = m.groups()
    if g[1]:
        y, mo, d = int(g[1]), int(g[2]), int(g[3])
    else:
        mo, d = int(g[4]), int(g[5])
        y = int(g[6]) if g[6] else default_year
        if y < 100:
            y += 2000
    return date(y, mo, d).isoformat()


def _split_fragments(text: str) -> list[str]:
    parts = re.split(r"[,;\n]|\.(?=\s|$)", text)
    return [p.strip() for p in parts if p and p.strip()]


def _tank_matches(fragment: str) -> list[tuple[int, int, str, str]]:
    """All tank ids in a fragment as (start, end, tank, kind), in order."""
    found = []
    for m in WATER_TANK.finditer(fragment):
        found.append((m.start(), m.end(), "WT" + (m.group("n") or m.group("n2") or ""), "water"))
    for m in TANK_ID.finditer(fragment):
        if not any(s <= m.start() < e for s, e, _, _ in found):
            found.append((m.start(), m.end(), "T" + m.group("n"), "oil"))
    return sorted(found)


def _tank(fragment: str) -> tuple[str, str] | None:
    found = _tank_matches(fragment)
    return (found[0][2], found[0][3]) if found else None


def _level(fragment: str, after: int = 0) -> tuple[float, float] | None:
    tail = fragment[after:]
    for rx in (LEVEL_FT_IN, LEVEL_DASH):
        m = rx.search(tail)
        if m:
            ft = float(m.group("ft"))
            inch = _inches(m.group("in"))
            return ft, inch
    return None


def _well(fragment: str) -> str:
    m = WELL.search(fragment)
    if not m:
        return ""
    return (m.group("w") or m.group("w2") or "").upper()


def parse_fragment(fragment: str, day: str, lease: str) -> list[Row]:
    base = dict(date=day, lease=lease)

    # Run tickets first: "ran T1 ticket 40117 165 bbl" also contains a tank id.
    if TICKET_HINT.search(fragment):
        tank = _tank(fragment)
        tno = TICKET_NO.search(fragment)
        bbl = BBL.search(fragment)
        if tank or tno or bbl:
            return [Row(**base, record="run_ticket", tank=tank[0] if tank else "",
                        kind=tank[1] if tank else ("water" if "water" in fragment.lower() else "oil"),
                        ticket=tno.group("no") if tno else "",
                        value=bbl.group("bbl") if bbl else "", unit="bbl" if bbl else "",
                        note=fragment)]

    m = WELL_DOWN.search(fragment)
    if m:
        state = re.sub(r"\s+", " ", m.group("state").lower())
        rest = m.group("rest").strip(" -:")
        note = state + (f": {rest}" if rest else "")
        return [Row(**base, record="well_down", well=m.group("w").upper(), note=note)]

    rows: list[Row] = []
    pressures = list(PRESSURE.finditer(fragment))
    if pressures:
        well = _well(fragment)
        for p in pressures:
            kind = "casing" if p.group("kind").lower() in ("casing", "csg") else "tubing"
            rows.append(Row(**base, record="pressure", well=well, kind=kind,
                            value=p.group("psi"), unit="psi"))
        return rows

    # One or more tank gauges, e.g. "t1 6-6  t2 10ft  wt 4ft 4in".
    tanks = _tank_matches(fragment)
    leftovers = fragment[:tanks[0][0]].strip() if tanks else ""
    for i, (start, end, tank, kind) in enumerate(tanks):
        stop = tanks[i + 1][0] if i + 1 < len(tanks) else len(fragment)
        lvl = _level(fragment[:stop], end)
        if not lvl:
            leftovers = (leftovers + " " + fragment[start:stop]).strip()
            continue
        ft, inch = lvl
        extra, inch = divmod(inch, 12)  # normalize 9ft 14in -> 10ft 2in
        rows.append(Row(**base, record="tank", tank=tank, kind=kind, feet=fmt_num(ft + extra),
                        inches=fmt_num(round(inch, 4)), unit="ft-in"))
    if rows:
        if leftovers:
            rows.append(Row(**base, record="issue", well=_well(leftovers), note=leftovers))
        return rows

    return [Row(**base, record="issue", well=_well(fragment), note=fragment)]


def parse_notes(text: str, lease: str = "", day: str = "",
                default_year: int | None = None) -> list[Row]:
    """Parse free-text pumper notes into gauge sheet rows."""
    default_year = default_year or date.today().year
    cur_day, cur_lease = day, lease
    rows: list[Row] = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = DATE_RE.match(line)
        if m:
            cur_day = _normalize_date(m, default_year)
            rest = line[m.end():].strip(" -:\t")
            if ":" in rest:
                head, body = rest.split(":", 1)
                cur_lease = head.strip() or cur_lease
                line = body
            else:
                cur_lease = rest or cur_lease
                continue
        for frag in _split_fragments(line):
            rows.extend(parse_fragment(frag, cur_day, cur_lease))
    return rows
