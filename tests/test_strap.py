import math

import pytest

from pumper_copilot.strap import builtin_names, load_strap, load_tank_config


def test_builtin_aliases_load():
    assert len(builtin_names()) == 4
    for alias in ("210", "300", "400", "500"):
        assert load_strap(alias).name.startswith("example_")


def test_210_matches_ideal_cylinder():
    s = load_strap("210")
    per_inch = math.pi * 5 ** 2 / 12 / 5.614583  # 10 ft ID, cubic feet per bbl
    assert s.to_barrels(114) == pytest.approx(114 * per_inch, abs=0.01)
    assert s.capacity_bbl == pytest.approx(209.8, abs=0.1)


def test_interpolates_fractional_inches():
    s = load_strap("210")
    assert s.to_barrels(10.5) == pytest.approx((s.to_barrels(10) + s.to_barrels(11)) / 2)


def test_above_top_raises():
    with pytest.raises(ValueError, match="above the top"):
        load_strap("210").to_barrels(181)


def test_custom_strap_csv(tmp_path):
    p = tmp_path / "my_tank.csv"
    p.write_text("# custom\ninches,barrels\n0,0\n12,10\n24,22\n")
    s = load_strap(str(p))
    assert s.to_barrels(18) == pytest.approx(16)


def test_bad_strap_table(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("inches,barrels\n0,0\n")
    with pytest.raises(ValueError):
        load_strap(str(p))


def test_tank_config(examples):
    cfg = load_tank_config(examples / "tanks.csv")
    assert cfg[("Example Lease A", "WT")].name == "example_300bbl_12ft_x_15ft"
