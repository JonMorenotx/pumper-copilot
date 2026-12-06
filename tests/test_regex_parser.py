import pytest

from pumper_copilot.regex_parser import parse_notes


def one(text, **kw):
    rows = parse_notes(text, lease="Example Lease A", day="2026-12-01", **kw)
    return rows


@pytest.mark.parametrize("text,ft,inch", [
    ("T1 12ft 3in", "12", "3"),
    ("T1 12' 3\"", "12", "3"),
    ("T1 12-3", "12", "3"),
    ("tank 1 9-6 1/2", "9", "6.5"),
    ("T1 9ft 6 1/4in", "9", "6.25"),
    ("T1 6ft", "6", "0"),
    ("T1 9ft 14in", "10", "2"),
])
def test_tank_formats(text, ft, inch):
    (r,) = one(text)
    assert (r.record, r.tank, r.kind, r.feet, r.inches) == ("tank", "T1", "oil", ft, inch)


def test_water_tank_number_not_confused_with_level():
    (r,) = one("WT 4-2")
    assert (r.tank, r.kind, r.feet, r.inches) == ("WT", "water", "4", "2")
    (r,) = one("water tank 4ft")
    assert (r.tank, r.feet) == ("WT", "4")
    (r,) = one("WT2 3-1")
    assert (r.tank, r.feet, r.inches) == ("WT2", "3", "1")


def test_several_tanks_on_one_line_without_commas():
    rows = one("t1 6-6  t2 10ft  wt 4ft 4in")
    assert [(r.tank, r.feet, r.inches) for r in rows] == [("T1", "6", "6"), ("T2", "10", "0"), ("WT", "4", "4")]


def test_the_readme_example():
    rows = one("T1 12ft 3in, T2 9-6, water tank 4ft, casing 120psi, well 3 down, pump jack belt")
    kinds = [r.record for r in rows]
    assert kinds == ["tank", "tank", "tank", "pressure", "well_down", "issue"]
    assert rows[3].kind == "casing" and rows[3].value == "120"
    assert rows[4].well == "3"
    assert rows[5].note == "pump jack belt"


def test_pressures_with_well():
    rows = one("csg 118 tbg 60 well 2")
    assert [(r.kind, r.value, r.well) for r in rows] == [("casing", "118", "2"), ("tubing", "60", "2")]


def test_run_ticket():
    (r,) = one("ran T2 ticket 40117 110 bbl")
    assert (r.record, r.tank, r.ticket, r.value, r.unit) == ("run_ticket", "T2", "40117", "110", "bbl")


def test_water_haul_ticket():
    (r,) = one("hauled WT tkt 9981 80 bbls")
    assert (r.record, r.tank, r.kind, r.ticket, r.value) == ("run_ticket", "WT", "water", "9981", "80")


def test_unknown_text_is_kept_as_issue():
    (r,) = one("gate latch broke on east side")
    assert r.record == "issue" and r.note == "gate latch broke on east side"


def test_date_headers_and_lease(examples):
    rows = parse_notes((examples / "daily_notes.txt").read_text(), default_year=2026)
    assert {r.date for r in rows} == {f"2026-12-0{d}" for d in range(1, 6)}
    assert {r.lease for r in rows} == {"Example Lease A"}
    assert sum(r.record == "tank" for r in rows) == 15


def test_inline_date_header():
    rows = parse_notes("12/7 Example Lease B: T1 5-5, T2 6-6", default_year=2026)
    assert [(r.date, r.lease, r.tank) for r in rows] == [
        ("2026-12-07", "Example Lease B", "T1"), ("2026-12-07", "Example Lease B", "T2")]


def test_iso_date_and_decimal_bbl():
    rows = parse_notes("2026-12-08 Example Lease A\nran T1 ticket A-77 165.5 bbl", default_year=2026)
    (r,) = rows
    assert (r.date, r.ticket, r.value) == ("2026-12-08", "A-77", "165.5")
