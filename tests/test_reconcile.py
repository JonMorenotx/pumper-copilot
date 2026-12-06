from pumper_copilot.reconcile import Tolerances, exceptions_csv, markdown_report, read_scada, reconcile
from pumper_copilot.regex_parser import parse_notes
from pumper_copilot.sheet import Row, read_sheet
from pumper_copilot.strap import load_strap, load_tank_config

L = "Example Lease A"


def tank(day, t, ft, inch):
    return Row(date=day, lease=L, record="tank", tank=t, kind="oil", feet=str(ft), inches=str(inch))


def run(rows, scada, tol=None):
    return reconcile(rows, scada, {(L, "T1"): load_strap("210")}, tol)


def checks(res):
    return sorted((e.date, e.check) for e in res.exceptions)


def test_example_data_flags_the_planted_problems(examples):
    rows = read_sheet(examples / "gauge_sheet.csv")
    res = reconcile(rows, read_scada(examples / "scada_export.csv"), load_tank_config(examples / "tanks.csv"))
    got = {(e.date, e.tank, e.check) for e in res.exceptions}
    assert got == {
        ("2026-12-04", "T1", "run_ticket_gap"),
        ("2026-12-05", "WT", "impossible_jump"),
        ("2026-12-03", "T2", "level_mismatch"),
        ("2026-12-05", "T1", "prod_mismatch"),
        ("2026-12-05", "WT", "missing_scada"),
    }
    assert res.exceptions[0].severity == "high"


def test_example_sheet_matches_parser_output(examples):
    parsed = parse_notes((examples / "daily_notes.txt").read_text(), default_year=2026)
    assert parsed == read_sheet(examples / "gauge_sheet.csv")


def test_clean_day_has_no_exceptions():
    rows = [tank("2026-12-01", "T1", 6, 0), tank("2026-12-02", "T1", 6, 3)]
    scada = {("2026-12-01", L, "T1"): {"level_in": 72, "prod_bbl": None},
             ("2026-12-02", L, "T1"): {"level_in": 75.5, "prod_bbl": 3.5}}
    assert run(rows, scada).exceptions == []


def test_tolerance_is_configurable():
    rows = [tank("2026-12-01", "T1", 6, 0)]
    scada = {("2026-12-01", L, "T1"): {"level_in": 74, "prod_bbl": None}}
    assert checks(run(rows, scada)) == [("2026-12-01", "level_mismatch")]
    assert run(rows, scada, Tolerances(tol_in=3)).exceptions == []


def test_ticket_explains_drop():
    rows = [tank("2026-12-01", "T1", 10, 0), tank("2026-12-02", "T1", 2, 0),
            Row(date="2026-12-02", lease=L, record="run_ticket", tank="T1", kind="oil", ticket="1", value="110")]
    res = run(rows, {})
    assert ("2026-12-02", "run_ticket_gap") not in checks(res)
    assert ("2026-12-02", "ticket_short") not in checks(res)


def test_ticket_short():
    rows = [tank("2026-12-01", "T1", 10, 0), tank("2026-12-02", "T1", 2, 0),
            Row(date="2026-12-02", lease=L, record="run_ticket", tank="T1", kind="oil", ticket="1", value="80")]
    assert ("2026-12-02", "ticket_short") in checks(run(rows, {}))


def test_ticket_without_drop_and_no_tank():
    rows = [tank("2026-12-01", "T1", 5, 0), tank("2026-12-02", "T1", 5, 3),
            Row(date="2026-12-02", lease=L, record="run_ticket", tank="T1", kind="oil", ticket="7", value="100"),
            Row(date="2026-12-02", lease=L, record="run_ticket", kind="oil", ticket="8")]
    c = checks(run(rows, {}))
    assert ("2026-12-02", "ticket_without_drop") in c
    assert ("2026-12-02", "ticket_no_tank") in c


def test_missing_gauge_over_capacity_and_no_strap():
    rows = [tank("2026-12-01", "T1", 15, 6), tank("2026-12-01", "T9", 3, 0)]
    scada = {("2026-12-02", L, "T1"): {"level_in": 70, "prod_bbl": None}}
    c = checks(run(rows, scada))
    assert ("2026-12-01", "over_capacity") in c
    assert ("2026-12-02", "missing_gauge") in c
    assert ("2026-12-01", "no_strap") in c


def test_reports_render(examples):
    rows = read_sheet(examples / "gauge_sheet.csv")
    res = reconcile(rows, read_scada(examples / "scada_export.csv"), load_tank_config(examples / "tanks.csv"))
    md = markdown_report(res, summary="test summary")
    assert "| high | 2026-12-04 |" in md and "AI-generated" in md and "Field notes" in md
    assert exceptions_csv(res).splitlines()[0] == "date,lease,tank,check,severity,detail"
