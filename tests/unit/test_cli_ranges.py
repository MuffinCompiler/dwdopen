"""The selection text of the command line: all, one value, a list, a range."""

import pytest

from dwdopen import Between, Every
from dwdopen.cli.ranges import number, parse_selection


@pytest.mark.parametrize(
    ("text", "convert", "expected"),
    [
        ("all", str, "all"),
        ("ALL", int, "all"),
        ("6h", str, "6h"),
        ("0h,6h,12h", str, ["0h", "6h", "12h"]),
        ("0h, 6h", str, ["0h", "6h"]),
        ("850", number, 850),
        ("850,500", number, [850, 500]),
        ("0.005,0.02", number, [0.005, 0.02]),
        ("1,2,5", int, [1, 2, 5]),
        (" 3 ", int, 3),
        ("0h..24h", str, Between("0h", "24h")),
        ("..24h", str, Between(None, "24h")),
        ("6h..", str, Between("6h", None)),
        (" 1 .. 5 ", int, Between(1, 5)),
        ("0.005..0.18", number, Between(0.005, 0.18)),
        ("0h..24h/3h", str, Every("0h", "24h", "3h")),
        (" 0h .. 24h / 3h ", str, Every("0h", "24h", "3h")),
        ("1..20/2", int, Every(1, 20, 2)),
    ],
)
def test_parse_selection(text, convert, expected):
    assert parse_selection(text, convert) == expected


def test_the_selection_can_be_passed_to_select(fake_dwd):
    from dwdopen.cli import nwp

    with nwp.DWD() as dwd:  # the fake, swapped in by the fixture
        icon_eu = dwd.nwp.model("icon-eu")
        query = icon_eu.select(
            "T",
            steps=parse_selection("0h,3h", str),
            level_type="pressure",
            levels=parse_selection("850,500", number),
        )
    assert repr(query) == (
        "Query('icon-eu', ['T'], steps=['0h', '3h'], level_type='pressure', "
        "levels=[850, 500])"
    )


@pytest.mark.parametrize(
    ("steps", "expected_hours"),
    [
        ("..3h", [0, 3]),
        ("0h..6h/6h", [0, 6]),
    ],
)
def test_a_range_selects_the_steps(fake_dwd, steps, expected_hours):
    from dwdopen.cli import nwp

    with nwp.DWD() as dwd:  # the fake, steps 0h, 3h and 6h
        icon_eu = dwd.nwp.model("icon-eu")
        query = icon_eu.select("T_2M", steps=parse_selection(steps, str))
        resolved = query.resolve()
    hours = [asset.step.total_seconds() / 3600 for asset in resolved.assets]
    assert hours == expected_hours


@pytest.mark.parametrize("text", ["..24h/3h", "0h../3h"])
def test_every_needs_both_ends(text):
    with pytest.raises(ValueError, match="needs a start and a stop"):
        parse_selection(text, str)


def test_number_keeps_whole_levels_whole():
    assert number("850") == 850
    assert isinstance(number("850"), int)
    assert number("147.48") == 147.48


def test_a_typed_soil_level_matches_the_server_exactly():
    from decimal import Decimal

    from dwdopen.nwp.selectors import LevelType

    soil = LevelType.coerce("soil")
    assert soil.to_server(number("0.005")) == Decimal("0.005")
