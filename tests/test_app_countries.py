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


def main_headings(at: AppTest, *, with_type: bool = False) -> list:
    """The headings of the page body, in order, with the sidebar left out."""
    found = [c for c in at.main.children.values() if c.type in {"header", "subheader"}]
    return [(c.type, c.value) if with_type else c.value for c in found]


def ranking_columns(at: AppTest) -> dict:
    """The column configuration that the ranking table sends to the browser."""
    return json.loads(
        next(d for d in at.dataframe if "rank" in d.value.columns).proto.columns
    )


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
    columns = ranking_columns(at)
    assert columns["rate"]["type_config"]["format"] == "%.1f"
    assert columns["population"]["type_config"]["format"] == "%,d"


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
    assert not at.main.button
    assert len(ranking(at)) == 43


def test_with_no_incident_in_the_selection_the_ranking_stays_and_the_selector_starts_on_the_first_state_in_name_order(
    sample_data_dir,
):
    at = countries_at(domains="")

    rows = ranking(at)
    assert len(rows) == 43
    assert selector(at).value == "AL"
    columns = ranking_columns(at)
    assert columns["events"]["type_config"]["max_value"] == 1
    assert columns["rate"]["type_config"]["max_value"] == 1.0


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


def test_the_page_draws_the_title_and_its_caption_then_the_ranking_then_one_country_with_its_selector(
    sample_data_dir,
):
    at = countries_at()

    order = [child.type for child in at.main.children.values()][1:]
    assert order[:16] == [
        "title",
        "caption",
        "caption",
        "caption",
        "header",
        "button_group",
        "caption",
        "dataframe",
        "caption",
        "caption",
        "caption",
        "header",
        "selectbox",
        "caption",
        "flex_container",
        "flex_container",
    ]
    assert main_headings(at) == [
        "Ranking of the states",
        "One country",
        "Latest incidents",
    ]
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


def ranking_caption(at: AppTest) -> str:
    (found,) = [c.value for c in at.caption if c.value.startswith("All 43 states")]
    return found


def sort_control(at: AppTest):
    return at.segmented_control(key="ranking_sort")


def test_the_ranking_opens_sorted_by_incidents_with_rank_and_country_pinned_and_no_width(
    sample_data_dir,
):
    at = countries_at()

    assert sort_control(at).value == "events"
    assert sort_control(at).label == "Sort by"
    assert sort_control(at).options == ["Incidents", "Incidents per million"]
    assert ranking_caption(at) == (
        "All 43 states of the European list, with the filters of the sidebar "
        "except the Countries filter. States with the same number of incidents "
        "share a rank."
    )
    columns = ranking_columns(at)
    for name in ("rank", "country"):
        assert columns[name]["pinned"] is True
        assert "width" not in columns[name]


def test_the_rate_sort_orders_the_table_by_rate_and_leaves_the_selector_in_the_order_of_the_count(
    sample_data_dir,
):
    at = countries_at()
    by_count = option_labels(at)
    help_text = selector(at).help

    sort_control(at).set_value("rate").run()

    rows = ranking(at)
    rates = rows["rate"]
    assert rows["rank"].iloc[0] == 1
    assert rates.dropna().round(1).is_monotonic_decreasing
    assert rates.isna().iloc[-3:].all() and rows["rank"].iloc[-3:].isna().all()
    assert ranking_caption(at) == (
        "All 43 states of the European list, with the filters of the sidebar "
        "except the Countries filter. States with the same rate share a rank. "
        "A state with no rate comes last, with no rank."
    )
    assert option_labels(at) == by_count
    assert selector(at).help == help_text
    assert help_text.startswith("The states are in the order of their incidents")


def test_the_sort_goes_back_to_incidents_and_gives_the_first_table_again(
    sample_data_dir,
):
    at = countries_at()
    first = ranking(at).reset_index().fillna(-1).to_dict("list")

    sort_control(at).set_value("rate").run()
    sort_control(at).set_value("events").run()

    assert ranking(at).reset_index().fillna(-1).to_dict("list") == first


def test_the_bars_of_the_ranking_end_at_the_largest_value_of_their_column(
    sample_data_dir,
):
    at = countries_at()
    columns = ranking_columns(at)

    assert columns["events"]["type_config"] == {
        "type": "progress",
        "format": "%,d",
        "min_value": 0,
        "max_value": 4,
        "color": "#151513",
    }
    rate = columns["rate"]["type_config"]
    assert rate["type"] == "progress"
    assert rate["min_value"] == 0
    assert rate["max_value"] == pytest.approx(1.2709, rel=1e-4)
    assert rate["color"] == "#151513"
    for name in ("events", "rate"):
        assert columns[name]["help"] == (
            "The bar runs from 0 to the highest value of this column."
        )


def test_the_latest_incidents_end_with_a_button_that_opens_the_events_page_on_that_country_alone(
    sample_data_dir,
):
    at = countries_at(country="PL", countries=["FR", "PL"], sources=["leiden"])
    (button,) = at.main.button
    assert button.label == "List the incidents of Poland"
    assert button.proto.icon == ":material/list:"
    assert "Up to 10 incidents of this country, the newest first." in [
        c.value for c in at.caption
    ]
    tile = metrics(at)["Incidents"]

    button.click()
    at.run()

    assert not at.exception, [error.value for error in at.exception]
    assert [t.value for t in at.title] == ["Events"]
    assert at.multiselect(key="countries").value == ["PL"]
    assert at.query_params["countries"] == "PL"
    assert at.query_params["where"] == "all"
    assert at.query_params["sources"] == "leiden"
    assert f"Filters on: {tile} of" in next(c.value for c in at.caption)


def test_the_click_keeps_lang_in_the_address_of_the_events_page(sample_data_dir):
    at = countries_at(country="PL", lang="en")

    at.main.button[0].click()
    at.run()

    assert [t.value for t in at.title] == ["Events"]
    assert at.query_params["lang"] == "en"
    assert at.query_params["countries"] == "PL"


def test_a_click_merged_with_a_move_to_another_page_does_not_open_the_events_page_later(
    sample_data_dir,
):
    at = countries_at(country="PL")
    at.main.button[0].click()
    open_page(at, "map")
    assert [t.value for t in at.title] != ["Events"]

    at.multiselect(key="countries").set_value(["DE"]).run()
    open_page(at, "countries")

    assert [t.value for t in at.title] == ["Countries affected"]
    assert at.multiselect(key="countries").value == ["DE"]
