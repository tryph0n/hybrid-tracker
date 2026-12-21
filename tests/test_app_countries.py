"""The Countries affected page run headless with AppTest, on the sample data."""

import json

import pandas as pd
import pytest
from conftest import APP
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    body_notes,
    clear_streamlit_cache,
    fake_hub,
    fetch_dated,
    metrics,
    open_page,
    run_app,
)

from tracker.reference.population import load_population

MOST_INCIDENTS = "DE"
"""The state with the most incidents in the sample data, with 4."""


def countries_at(**params: str | list[str]) -> AppTest:
    """A new session that opens the Countries affected page at an address, as a shared link does."""
    at = AppTest.from_file(str(APP), default_timeout=30)
    at._page_hash = calc_hash("countries")
    for key, value in params.items():
        at.query_params[key] = value
    at.run()
    assert not at.exception, [error.value for error in at.exception]
    return at


def selector(at: AppTest):
    return at.selectbox(key="country")


def table_with_columns(at: AppTest, column: str) -> pd.DataFrame:
    found = [d.value for d in at.dataframe if column in d.value.columns]
    assert len(found) == 1, column
    return found[0]


def ranking(at: AppTest) -> pd.DataFrame:
    return table_with_columns(at, "rank").set_index("country")


def state_of(at: AppTest) -> dict:
    """Everything the page shows for the chosen country, as values."""
    return {
        "code": selector(at).value,
        "address": at.query_params["country"],
        "tiles": metrics(at),
        "latest": table_with_columns(at, "title")["title"].tolist(),
        "ranking": ranking(at).fillna(-1).to_dict("list"),
    }


def test_a_link_with_a_country_shows_its_tiles_charts_and_latest_incidents_and_keeps_the_code_in_the_address(
    sample_data_dir,
):
    at = countries_at(country="FR")

    assert selector(at).value == "FR"
    assert at.query_params["country"] == "FR"
    assert metrics(at) == {
        "Incidents": "1",
        "Last 30 days": "0",
        "Officially attributed": "0.0%",
    }
    assert len(at.get("plotly_chart")) == 2
    assert len(table_with_columns(at, "title")) == 1
    assert list(table_with_columns(at, "title").columns) == [
        "date",
        "title",
        "domain_label",
    ]


@pytest.mark.parametrize(
    "params",
    [
        pytest.param({}, id="no-country"),
        pytest.param({"country": "XX"}, id="unknown-code"),
    ],
)
def test_no_valid_country_in_the_link_opens_the_country_with_the_most_incidents(
    sample_data_dir, params
):
    at = countries_at(**params)

    assert selector(at).value == MOST_INCIDENTS
    assert at.query_params["country"] == MOST_INCIDENTS
    assert metrics(at)["Incidents"] == "4"


def test_choosing_another_country_writes_its_code_and_choosing_the_first_back_restores_the_page(
    sample_data_dir,
):
    at = countries_at()
    first = state_of(at)

    selector(at).select("FR").run()
    other = state_of(at)
    selector(at).select(MOST_INCIDENTS).run()

    assert other["address"] == "FR"
    assert other["tiles"]["Incidents"] == "1"
    assert other["latest"] != first["latest"]
    assert other["ranking"] == first["ranking"]
    assert state_of(at) == first


def test_the_ranking_ignores_the_countries_filter_and_the_panels_follow_the_chosen_country(
    sample_data_dir,
):
    at = countries_at(country=MOST_INCIDENTS, countries="PL")

    rows = ranking(at)
    assert len(rows) == 43
    assert rows.loc["Germany", "events"] == 4
    assert rows.loc["Poland", "events"] == 3
    assert metrics(at)["Incidents"] == "4"
    assert "Hanover" in table_with_columns(at, "title")["title"].iloc[0]


def test_the_ranking_shows_the_population_and_the_rate_of_the_reference_year_with_their_formats(
    sample_data_dir,
):
    at = countries_at()
    rows = ranking(at)

    population = load_population()
    assert rows.loc["Germany", "population"] == population.values["DE"]
    assert rows.loc["Germany", "rate"] == pytest.approx(
        4 * 1_000_000 / population.values["DE"]
    )
    formats = {
        name: column.get("type_config", {}).get("format")
        for name, column in json.loads(
            next(d for d in at.dataframe if "rank" in d.value.columns).proto.columns
        ).items()
    }
    assert formats["rate"] == "%.1f"
    assert formats["population"] == "localized"


def test_the_credit_line_and_the_notes_on_the_threshold_and_the_missing_figure_show(
    sample_data_dir,
):
    at = countries_at()

    text = " ".join(caption.value for caption in at.caption)
    assert f"reference year {load_population().year}" in text
    assert "World Bank, World Development Indicators" in text
    assert "A state of fewer than 100,000 people shows no rate" in text
    assert (
        "No rate is shown for Holy See (Vatican City State): the World Bank gives "
        "no population figure."
    ) in text


def test_a_country_with_no_incident_says_so_and_the_ranking_stays(sample_data_dir):
    at = countries_at(country="DK")

    assert selector(at).value == "DK"
    assert [info.value for info in at.info] == [
        "No incident of this country matches these filters."
    ]
    assert not at.metric
    assert len(ranking(at)) == 43


def test_with_no_incident_in_the_selection_the_ranking_stays_and_the_selector_starts_on_the_first_state_in_name_order(
    sample_data_dir,
):
    at = countries_at(domains="")

    rows = ranking(at)
    assert len(rows) == 43
    assert selector(at).value == "AL"


def test_the_chosen_country_stays_after_a_visit_to_another_page(sample_data_dir):
    at = open_page(open_page(countries_at(country="FR"), "events"), "countries")

    assert selector(at).value == "FR"
    assert at.query_params["country"] == "FR"


def test_with_a_countries_filter_the_selector_starts_on_the_filtered_country_with_the_most_incidents(
    sample_data_dir,
):
    at = countries_at(countries=["FR", "PL"])

    assert selector(at).value == "PL"
    assert metrics(at)["Incidents"] == "3"


def test_a_default_country_is_not_kept_after_a_visit_to_another_page(sample_data_dir):
    at = open_page(countries_at(), "overview")
    assert at.multiselect(key="countries").set_value(["PL"]).run()
    at = open_page(at, "countries")

    assert selector(at).value == "PL"


def test_a_country_picked_in_the_selector_is_kept_after_a_visit_to_another_page(
    sample_data_dir,
):
    at = countries_at()
    selector(at).select("FR").run()
    at = open_page(open_page(at, "events"), "countries")

    assert selector(at).value == "FR"


def option_labels(at: AppTest) -> list[str]:
    return list(selector(at).options)


def test_the_selector_lists_the_states_in_the_order_of_the_ranking_with_their_incidents(
    sample_data_dir,
):
    at = countries_at()

    rows = ranking(at)
    assert option_labels(at) == [
        f"{country} ({events})" for country, events in rows["events"].items()
    ]
    assert option_labels(at)[:3] == ["Germany (4)", "Moldova (3)", "Poland (3)"]
    assert selector(at).help


def test_a_picked_country_stays_chosen_when_a_filter_changes_the_order_of_the_list(
    sample_data_dir,
):
    at = countries_at()
    selector(at).select("FR").run()
    before = option_labels(at)

    assert at.multiselect(key="sources").set_value(["leiden"]).run()

    assert option_labels(at) != before
    assert option_labels(at) == [
        f"{country} ({events})" for country, events in ranking(at)["events"].items()
    ]
    assert selector(at).value == "FR"
    assert at.query_params["country"] == "FR"


def test_the_page_title_is_countries_affected_and_its_caption_comes_before_the_selector(
    sample_data_dir,
):
    at = countries_at()

    order = [child.type for child in at.main.children.values()][1:6]
    assert order == ["title", "caption", "caption", "caption", "selectbox"]
    assert at.title[0].value == "Countries affected"
    assert at.caption[2].value == (
        "An incident counts in each country that a source gives it: the country "
        "where the source places the incident, or the country of its target."
    )


def test_the_timeline_of_a_country_fades_the_bin_of_the_data_date_and_says_why(
    sample_data_dir, monkeypatch
):
    fetch_dated(monkeypatch, "2026-09-30")
    at = countries_at(country="MD")

    assert any(
        "The lighter last bar counts the incidents up to 2026-09-30" in note
        for note in body_notes(at)
    )
