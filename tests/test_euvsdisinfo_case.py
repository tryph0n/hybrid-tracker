"""The row of a EUvsDisinfo case: its day, its countries and its address."""

import json
import pathlib

import pandas as pd
import pytest

from tracker import clock
from tracker.errors import UserError
from tracker.sources.euvsdisinfo import case_day, case_row, country_codes

RECORDED = json.loads(
    (pathlib.Path(__file__).parent / "fixtures" / "euvsdisinfo_cases.json").read_text()
)
CASES = RECORDED["result"]["structuredContent"]["cases"]
URL = "https://euvsdisinfo.eu/report/a-case/"
# 2021-12-31 23:59:59 UTC, 2022-01-01 00:00:00 UTC, 1999-12-31 23:59:59 UTC and
# 2000-01-01 00:00:00 UTC.
LAST_OF_2021, FIRST_OF_2022, LAST_OF_1999, FIRST_OF_2000 = (
    1640995199,
    1640995200,
    946684799,
    946684800,
)
# 2026-12-09 00:00:00 UTC, the day of the run in these tests.
RUN_DAY = 1796774400


@pytest.fixture(autouse=True)
def run_at_noon(monkeypatch):
    now = pd.Timestamp("2026-12-09 12:00:00", tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)


def case(**fields):
    base = {
        "id": "c1",
        "date": FIRST_OF_2022,
        "url": URL,
        "title": "T",
        "countries": [],
    }
    return {**base, **fields}


def test_recorded_cases_give_rows_with_the_five_columns():
    assert [case_row(each) for each in CASES] == [
        {
            "case_id": "202131ea-2078-480a-863e-ad1639183cd7",
            "day": "2026-12-01",
            "countries_discussed": "UA;DE",
            "title": "Polls show the Russia panic circus isn’t selling in Germany",
            "url": "https://euvsdisinfo.eu/report/polls-show-the-russia-panic-circus-isn-t-selling-in-germany/",
        },
        {
            "case_id": "ce7134f7-596b-4b88-b3cc-976155138fdc",
            "day": "2026-11-30",
            "countries_discussed": "RU;UA;GB",
            "title": "Ukraine, European countries, the UK, are not interested in peace",
            "url": "https://euvsdisinfo.eu/report/neither-ukraine-nor-european-countries-particularly-the-uk-are-interested-in-peace/",
        },
        {
            "case_id": "5521bfe0-60e9-44a0-9839-6a3ebabce4c7",
            "day": "2026-11-30",
            "countries_discussed": "RU;UA;CA;KZ",
            "title": "Holodomor is a myth not reality",
            "url": "https://euvsdisinfo.eu/report/holodomor-is-a-myth-not-reality/",
        },
    ]


def named(*titles):
    return [{"_id": f"country_{n}", "title": title} for n, title in enumerate(titles)]


@pytest.mark.parametrize(
    ("countries", "expected"),
    [
        pytest.param(named("Poland"), "PL", id="standard name"),
        pytest.param(named("Kosovo"), "XK", id="listed exception"),
        pytest.param(named("US"), "US", id="listed title that is also a code"),
        pytest.param(named("EU"), "", id="region alone"),
        pytest.param(named("USSR"), "", id="former state alone"),
        pytest.param(named("Baltic states"), "EE;LV;LT", id="title of three codes"),
        pytest.param(
            named("Latvia", "Baltic states"), "LV;EE;LT", id="codes of a title repeat"
        ),
        pytest.param(
            named("Baltic states", "Latvia"), "EE;LV;LT", id="code after a title"
        ),
        pytest.param(named("EU", "Germany"), "DE", id="region among countries"),
        pytest.param([], "", id="empty list"),
        pytest.param(None, "", id="null"),
        pytest.param(named("Ukraine", "Germany"), "UA;DE", id="order of the case"),
        pytest.param(named("Germany", "France", "Germany"), "DE;FR", id="repeat"),
    ],
)
def test_countries_give_codes(countries, expected):
    assert country_codes(countries) == expected


def test_missing_countries_give_an_empty_cell():
    row = case_row({k: v for k, v in case().items() if k != "countries"})
    assert row["countries_discussed"] == ""


@pytest.mark.parametrize("title", ["Atlantis", "AU", "au", "DE", "276"])
def test_unknown_country_stops_the_ingest_and_names_the_value(title):
    with pytest.raises(UserError, match=title):
        country_codes(named("Germany", title))


@pytest.mark.parametrize(
    "countries",
    [[{"_id": "country_1"}], "Germany"],
    ids=["country with no title", "not a list"],
)
def test_countries_of_another_form_stop_the_ingest(countries):
    with pytest.raises(UserError, match="euvsdisinfo"):
        country_codes(countries)


def test_a_day_ends_after_its_last_second():
    assert case_day(FIRST_OF_2022 - 1).isoformat() == "2021-12-31"
    assert case_day(FIRST_OF_2022).isoformat() == "2022-01-01"


@pytest.mark.parametrize(
    "timestamp",
    [
        pytest.param(LAST_OF_1999, id="before 2000"),
        pytest.param(RUN_DAY + 86400, id="day after the run"),
        pytest.param(RUN_DAY * 1000, id="milliseconds"),
        pytest.param(str(FIRST_OF_2022), id="text"),
        pytest.param(True, id="boolean"),
    ],
)
def test_a_date_outside_the_check_stops_the_ingest(timestamp):
    with pytest.raises(UserError, match="euvsdisinfo: date"):
        case_day(timestamp)


def test_first_day_of_2000_and_day_of_the_run_pass():
    assert case_day(FIRST_OF_2000).isoformat() == "2000-01-01"
    assert case_day(RUN_DAY + 86399).isoformat() == "2026-12-09"


def test_case_before_2022_gives_no_row_and_the_first_day_of_2022_gives_one():
    assert case_row(case(date=LAST_OF_2021)) is None
    assert case_row(case(date=FIRST_OF_2022))["day"] == "2022-01-01"


@pytest.mark.parametrize("field", ["id", "date", "url"])
@pytest.mark.parametrize(
    "blank", [None, "", "missing"], ids=["null", "empty", "missing"]
)
def test_case_without_id_date_or_url_stops_the_ingest(field, blank):
    fields = {k: v for k, v in case().items() if k != field}
    if blank != "missing":
        fields[field] = blank
    with pytest.raises(UserError, match=f"no {field}"):
        case_row(fields)


def test_case_before_2022_without_a_url_stops_the_ingest():
    with pytest.raises(UserError, match="no url"):
        case_row(case(date=LAST_OF_2021, url=None))


def test_case_before_2022_on_another_host_gives_no_row():
    assert case_row(case(date=LAST_OF_2021, url="https://example.invalid/")) is None


@pytest.mark.parametrize(
    "url",
    [
        "https://example.invalid/report/a-case/",
        "http://euvsdisinfo.eu/report/a-case/",
        "https://euvsdisinfo.eu@example.invalid/report/a-case/",
        "https://euvsdisinfo.eu.example.invalid/",
        "https://euvsdisinfo.eu/report/a-case/\n",
    ],
    ids=[
        "other host",
        "not https",
        "host in the user part",
        "longer host",
        "trailing newline",
    ],
)
def test_case_on_another_address_stops_the_ingest(url):
    with pytest.raises(UserError, match="url"):
        case_row(case(url=url))


def test_case_id_is_text():
    assert case_row(case(id=1234))["case_id"] == "1234"


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        pytest.param({"title": ""}, "", id="empty"),
        pytest.param({"title": None}, "", id="null"),
        pytest.param({"title": "  A title \n"}, "A title", id="spaces at the ends"),
    ],
)
def test_title_is_kept_as_written_without_spaces_at_its_ends(fields, expected):
    assert case_row(case(**fields))["title"] == expected


def test_missing_title_gives_an_empty_cell():
    row = case_row({k: v for k, v in case().items() if k != "title"})
    assert row["title"] == ""
