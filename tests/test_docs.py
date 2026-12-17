"""The data dictionary table that docs/conf.py builds from schema.py."""

import importlib.util

from conftest import ROOT

from tracker.schema import ALLOWED_VALUES, COLUMNS, REQUIRED
from tracker.sources import euvsdisinfo, stanford


def load_conf():
    spec = importlib.util.spec_from_file_location("conf", ROOT / "docs" / "conf.py")
    conf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(conf)
    return conf


def columns_table() -> list[list[str]]:
    rows = load_conf().columns_table().splitlines()[2:]
    return [[cell.strip() for cell in row.strip("|").split("|")] for row in rows]


def test_data_dictionary_describes_every_column():
    table = columns_table()
    assert [row[0].strip("`") for row in table] == COLUMNS
    for name, required, values, description in table:
        name = name.strip("`")
        assert required == ("yes" if name in REQUIRED else "no")
        assert bool(values) == (name in ALLOWED_VALUES), name
        assert description, f"{name} has no description"


def test_the_context_numbers_of_the_dictionary_come_from_the_constants_of_the_sources():
    substitutions = load_conf().myst_substitutions

    assert substitutions["lat_range"] == "34 to 72"
    assert substitutions["lon_range"] == "-25 to 45"
    assert substitutions["recheck_days"] == stanford.RECHECK_DAYS
    assert substitutions["start_day"] == "1 January 2022"
    assert substitutions["head_days"] == euvsdisinfo.HEAD_DAYS
    assert substitutions["full_interval"] == "7 or 8 days"
    assert (stanford.LAT_RANGE, stanford.LON_RANGE) == ((34.0, 72.0), (-25.0, 45.0))
    assert euvsdisinfo.START_DAY.isoformat() == "2022-01-01"
    assert euvsdisinfo.FULL_INTERVAL.days == 7
