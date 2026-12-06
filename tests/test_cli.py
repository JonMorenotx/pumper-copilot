from pumper_copilot.cli import main


def test_parse_auto_without_key_uses_regex(examples, tmp_path, capsys):
    out = tmp_path / "g.csv"
    assert main(["parse", str(examples / "daily_notes.txt"), "--year", "2026", "-o", str(out)]) == 0
    assert "offline regex" in capsys.readouterr().err
    assert out.read_text() == (examples / "gauge_sheet.csv").read_text()


def test_parse_grok_engine_without_key_fails_cleanly(examples, capsys):
    assert main(["parse", str(examples / "daily_notes.txt"), "--engine", "grok"]) == 2
    assert "XAI_API_KEY is not set" in capsys.readouterr().err


def test_barrels_single(capsys):
    assert main(["barrels", "9", "6", "--strap", "210"]) == 0
    assert "132.89 bbl" in capsys.readouterr().out


def test_barrels_sheet(examples, tmp_path):
    out = tmp_path / "b.csv"
    assert main(["barrels", "--sheet", str(examples / "gauge_sheet.csv"),
                 "--tanks", str(examples / "tanks.csv"), "-o", str(out)]) == 0
    assert "132.89,bbl" in out.read_text()


def test_reconcile_writes_reports(examples, tmp_path, capsys):
    rc = main(["reconcile", str(examples / "gauge_sheet.csv"), str(examples / "scada_export.csv"),
               "--tanks", str(examples / "tanks.csv"), "--out-dir", str(tmp_path), "--fail-on-high"])
    assert rc == 1
    assert (tmp_path / "report.md").exists() and (tmp_path / "exceptions.csv").exists()
    assert "5 exceptions (2 high)" in capsys.readouterr().out


def test_missing_file_is_friendly(capsys):
    assert main(["reconcile", "nope.csv", "nope2.csv"]) == 2
