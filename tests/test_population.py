"""The population script on recorded World Bank answers, and the checked-in table."""

import copy
import importlib.util
import json
import re

import pytest
from conftest import ROOT

from tracker.errors import UserError
from tracker.reference.population import load_population
from tracker.schema import EUROPEAN_STATES

spec = importlib.util.spec_from_file_location(
    "fetch_population", ROOT / "scripts" / "fetch_population.py"
)
fetch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch)

FIXTURES = ROOT / "tests" / "fixtures"
STATES = frozenset({"FR", "GB", "XK"})


def recorded(name):
    """A recorded answer cut to FR, GB, XK and two aggregates (EU, 1W)."""
    return json.loads((FIXTURES / f"worldbank_population_{name}.json").read_text())


def reader(latest, by_year):
    """A `get_json` that serves the answer of each call and records the URLs."""
    urls = []

    def get_json(url):
        urls.append(url)
        if "mrnev=1" in url:
            return latest
        return by_year[url.split("date=")[1].split("&")[0]]

    get_json.urls = urls
    return get_json


def row_of(answer, code):
    return next(r for r in answer[1] if r["country"]["id"] == code)


def test_table_holds_the_year_the_date_and_each_state_but_no_aggregate():
    get_json = reader(recorded("latest"), {"2025": recorded("year")})

    table = fetch.build_table(get_json, STATES | {"VA"})

    assert table == {
        "year": 2025,
        "lastupdated": "2026-11-11",
        "values": {"FR": 68720337, "GB": 69487000, "XK": 1576876},
    }
    assert all("per_page=400" in url for url in get_json.urls)
    assert "mrnev=1" in get_json.urls[0]
    assert "date=2025" in get_json.urls[1]


def test_reference_year_is_the_smallest_of_the_latest_years():
    latest = recorded("latest")
    row_of(latest, "XK")["date"] = "2023"
    row_of(latest, "FR")["date"] = "2024"
    year_2023 = recorded("year")
    for row in year_2023[1]:
        row["date"] = "2023"
    get_json = reader(latest, {"2023": year_2023})

    table = fetch.build_table(get_json, STATES)

    assert table["year"] == 2023
    assert "date=2023" in get_json.urls[1]


def test_a_state_missing_from_the_answer_stops_the_script_with_its_code():
    get_json = reader(recorded("latest"), {"2025": recorded("year")})

    with pytest.raises(UserError, match="DE"):
        fetch.build_table(get_json, STATES | {"DE"})


def test_a_state_with_no_value_in_the_reference_year_stops_the_script():
    by_year = recorded("year")
    row_of(by_year, "GB")["value"] = None
    get_json = reader(recorded("latest"), {"2025": by_year})

    with pytest.raises(UserError, match="GB"):
        fetch.build_table(get_json, STATES)


@pytest.mark.parametrize("call", ["latest", "year"])
def test_an_answer_of_more_than_one_page_stops_the_script(call):
    latest, by_year = recorded("latest"), recorded("year")
    paged = copy.deepcopy(latest if call == "latest" else by_year)
    paged[0]["pages"] = 2
    get_json = reader(
        paged if call == "latest" else latest,
        {"2025": paged if call == "year" else by_year},
    )

    with pytest.raises(UserError, match="2 pages"):
        fetch.build_table(get_json, STATES)


def test_the_checked_in_table_has_a_positive_value_for_each_state_but_the_holy_see():
    population = load_population()

    assert set(population.values) == EUROPEAN_STATES - {"VA"}
    assert all(value > 0 for value in population.values.values())
    assert population.year >= 2025
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", population.updated)


def test_the_reader_returns_what_the_script_wrote(tmp_path):
    table = {"year": 2024, "lastupdated": "2025-01-02", "values": {"FR": 5}}
    path = tmp_path / "population.json"

    fetch.write_table(table, path)

    assert tuple(load_population(path)) == (2024, "2025-01-02", {"FR": 5})
