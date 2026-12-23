"""The Countries affected page run headless with AppTest, on the sample data."""

import json

import pandas as pd
import pytest
from conftest import APP
from streamlit.proto.Metric_pb2 import Metric as MetricProto
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    BROGEL_EODI,
    body_notes,
    card_children,
    clear_streamlit_cache,
    event_table,
    fake_hub,
    fetch_dated,
    follow_page_link,
    link_incidents,
    metrics,
    official_count,
    open_page,
    page_column,
    read_events,
    run_app,
    set_today,
)

from tracker.display import formats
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


def test_the_latest_incidents_table_keeps_the_column_configuration_of_the_incident_table(
    sample_data_dir,
):
    at = countries_at(country="FR")

    table = next(d for d in at.dataframe if "title" in d.value.columns)
    columns = json.loads(table.proto.columns)

    assert columns["date"]["label"] == "Date"
    assert "approximate" in columns["date"]["help"]
    assert columns["title"]["label"] == "What"
    assert columns["title"]["width"] == "large"
    assert columns["domain_label"]["label"] == "Domain"


def test_the_three_tiles_are_one_row_of_the_tile_row_and_the_change_is_grey_with_its_base_period(
    sample_data_dir, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    link_incidents(**{BROGEL_EODI: {"date": "2026-11-27"}})

    at = countries_at(country="BE")

    (grid,) = at.grid
    assert [card_children(cell)[0].label for cell in grid.children.values()] == [
        "Incidents",
        "Last 30 days",
        "Officially attributed",
    ]
    assert all(card_children(cell)[0].help for cell in grid.children.values())
    last_30 = next(m for m in at.metric if m.label == "Last 30 days")
    assert (last_30.value, last_30.delta) == ("1", "1")
    assert last_30.proto.color == MetricProto.MetricColor.GRAY
    assert last_30.proto.delta_description == "vs. prior 30 days"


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


def test_the_country_page_shows_the_caption_of_the_last_30_days_for_a_month_dated_event(
    sample_data_dir, monkeypatch
):
    set_today(monkeypatch, "2026-12-02")
    link_incidents(**{BROGEL_EODI: {"date": "2026-11-01", "date_precision": "month"}})

    at = countries_at(country="BE")

    assert "counts in a window only if that date falls" in " ".join(
        caption.value for caption in at.caption
    )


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

    order = [child.type for child in page_column(at).children.values()][1:]
    assert order[:15] == [
        "title",
        "caption",
        "caption",
        "caption",
        "header",
        "caption",
        "dataframe",
        "caption",
        "caption",
        "caption",
        "header",
        "selectbox",
        "caption",
        "grid_container",
        "flex_container",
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


def test_the_ranking_has_no_sort_control_says_what_the_rank_follows_and_pins_rank_and_country(
    sample_data_dir,
):
    at = countries_at()

    assert not any(c.label == "Sort by" for c in at.segmented_control)
    assert "The rank follows the number of incidents" in ranking_caption(at)
    columns = ranking_columns(at)
    for name in ("rank", "country"):
        assert columns[name]["pinned"] is True
        assert "width" not in columns[name]


def main_domains_of(at: AppTest) -> dict[str, str]:
    return ranking(at)["main_domain"].to_dict()


def test_the_main_domain_of_a_state_is_the_biggest_bar_of_its_domain_panel_with_the_same_number(
    sample_data_dir,
):
    at = countries_at(country=MOST_INCIDENTS)

    mix = json.loads(at.get("plotly_chart")[-1].proto.spec)["data"][0]
    bars = dict(zip(mix["y"], mix["x"], strict=True))
    top = max(bars.values())
    expected = ", ".join(f"{name} ({top})" for name in bars if bars[name] == top)
    assert main_domains_of(at)["Germany"] == expected == "Information (3)"
    assert list(ranking(at).columns)[:3] == ["rank", "events", "main_domain"]


def test_the_main_domains_follow_the_filters_but_not_the_countries_filter(
    sample_data_dir,
):
    at = countries_at()
    before = main_domains_of(at)

    at.multiselect(key="countries").set_value(["PL"]).run()
    assert main_domains_of(at) == before

    at.multiselect(key="countries").set_value([]).run()
    at.multiselect(key="sources").set_value(["leiden"]).run()
    assert before["Poland"] == "Air (2)"
    assert main_domains_of(at)["Poland"] == "Air (1), Information (1)"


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


def tile_links(at: AppTest) -> list:
    """The link of each tile of the row, in order, None for a tile with no link."""
    (grid,) = at.grid
    cards = [card_children(cell) for cell in grid.children.values()]
    return [card[1] if len(card) > 1 else None for card in cards]


@pytest.fixture
def belgium_with_an_older_incident(sample_data_dir, monkeypatch):
    """Belgium with an incident in the last 30 days attributed by an authority, and an older one with no attribution."""
    set_today(monkeypatch, "2026-12-02")
    older = read_events("eodi")["event_id"].iloc[0]
    link_incidents(
        **{
            BROGEL_EODI: {
                "date": "2026-11-27",
                "attribution": "official",
                "actors": "RU",
            },
            older: {"date": "2026-10-20", "countries": "BE", "attribution": "none"},
        }
    )


@pytest.mark.parametrize(
    ("tile", "count"),
    [
        pytest.param(1, lambda at: int(metrics(at)["Last 30 days"]), id="last-30"),
        pytest.param(2, official_count, id="official"),
    ],
)
def test_following_a_tile_link_opens_the_events_page_on_the_country_alone_with_as_many_incidents_as_its_tile(
    belgium_with_an_older_incident, tile, count
):
    at = countries_at(country="BE", countries=["FR", "BE"])
    expected = count(at)
    assert 0 < expected < int(metrics(at)["Incidents"])

    follow_page_link(at, tile_links(at)[tile])

    assert [t.value for t in at.title] == ["Events"]
    assert at.query_params["where"] == "all"
    assert at.multiselect(key="countries").value == ["BE"]
    assert len(event_table(at)) == expected


@pytest.mark.parametrize(
    ("country", "has_link"),
    [
        pytest.param("DE", [True, False, False], id="last-30-and-official-are-zero"),
        pytest.param("PL", [True, False, True], id="only-last-30-is-zero"),
    ],
)
def test_a_tile_of_zero_has_no_link_and_the_other_tiles_keep_theirs(
    sample_data_dir, country, has_link
):
    at = countries_at(country=country)

    assert [link is not None for link in tile_links(at)] == has_link


def test_the_latest_incidents_end_with_the_link_of_the_incidents_tile_that_opens_the_events_page_on_that_country_alone(
    sample_data_dir,
):
    at = countries_at(country="PL", countries=["FR", "PL"], sources=["leiden"])
    assert not at.main.button
    tile_link, latest = [
        link for link in at.get("page_link") if link.proto.label == "All incidents"
    ]
    assert latest.proto.icon == ":material/list:"
    assert (latest.proto.page_script_hash, latest.proto.query_string) == (
        tile_link.proto.page_script_hash,
        tile_link.proto.query_string,
    )
    assert "Up to 10 incidents of this country, the newest first." in [
        c.value for c in at.caption
    ]
    tile = metrics(at)["Incidents"]

    follow_page_link(at, latest)

    assert [t.value for t in at.title] == ["Events"]
    assert at.multiselect(key="countries").value == ["PL"]
    assert at.query_params["countries"] == "PL"
    assert at.query_params["where"] == "all"
    assert at.query_params["sources"] == "leiden"
    assert f"Filters on: {tile} of" in next(c.value for c in at.caption)
    assert "lang" not in at.query_params


def test_the_incidents_tile_of_a_country_takes_its_number_from_the_format_module(
    sample_data_dir, monkeypatch
):
    monkeypatch.setattr(formats, "number", lambda value: f"<{value}>")

    at = countries_at(country="BE")

    assert metrics(at)["Incidents"] == "<1>"
