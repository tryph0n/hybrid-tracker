"""The table behind each chart and the link in the card of the points map, run with AppTest.

The counts of the tables are proved on frames in `test_chart_tables.py`; these
tests prove the wiring: where a table sits, when it is drawn and what it is named.
"""

import json

import pandas as pd
import plotly.io as pio
import pytest
from conftest import events_path, read_events
from figure_helpers import decoded
from streamlit.testing.v1 import AppTest
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    captions,
    clear_streamlit_cache,
    fake_hub,
    fetch_dated,
    incident_count,
    open_page,
    page_links,
    run_app,
    run_map,
    tiles_of,
)
from test_app_actors import (  # noqa: F401  (the fixture of the Actors tests)
    actors_at,
    date_the_china_incident_before_the_scope,
    toggle,
    two_more_states,
)

MONTH_TABLE = "Incidents per month, by domain"
DOMAIN_TABLE = "Incidents per domain"


def named(at, name: str) -> list:
    """The tables of the page that have exactly this name."""
    return [t for t in at.dataframe if t.proto.alt == name]


def open_box(at, key: str, opened: bool):
    """Open or close an expander of the page through its key."""
    return toggle(at, key, opened)


@pytest.mark.parametrize(
    ("page", "group"), [("overview", ""), ("countries", ": Germany")]
)
def test_a_closed_expander_draws_no_table_and_an_open_one_draws_it_and_closing_undoes_it(
    sample_data_dir, page, group
):
    at = open_page(run_app(), page)
    closed = [t.proto.alt for t in at.dataframe]
    assert not [n for n in closed if n.startswith("Incidents per ")]

    open_box(at, "table_timeline", True)
    open_box(at, "table_domains", True)

    (months,) = named(at, f"{MONTH_TABLE}{group}")
    assert [t.proto.alt for t in at.dataframe if t.proto.alt not in closed] == [
        f"{MONTH_TABLE}{group}",
        f"{DOMAIN_TABLE}{group}",
    ]
    assert months.value.columns[0] == "Month"
    note = "An empty cell means no incident. A month with no incident has no row."
    assert [c for c in at.caption if c.value.startswith(note)]
    assert json.loads(months.proto.columns)["Month"]["pinned"] is True
    open_box(at, "table_timeline", False)
    open_box(at, "table_domains", False)
    assert [t.proto.alt for t in at.dataframe] == closed


def test_when_every_incident_leaves_the_bars_the_note_stands_in_for_the_timeline_until_the_filter_goes(
    two_more_states,  # noqa: F811
):
    date_the_china_incident_before_the_scope()
    at = run_app()
    before = [box.label for box in at.expander]

    at.multiselect(key="actors").set_value(["CN"]).run()

    assert incident_count(at) == 1
    assert "1 incident is left out of the bars" in captions(at)
    labels = [box.label for box in at.expander]
    assert "How to read the counts" not in labels
    assert "Incidents per month, as a table" not in labels
    assert len(at.get("plotly_chart")) == 1

    at.multiselect(key="actors").set_value([]).run()

    assert [box.label for box in at.expander] == before
    assert len(at.get("plotly_chart")) == 2


def draw_one_table(count: int) -> None:
    """Draw a chart table of `count` columns with a caption."""
    import pandas as pd

    from app.blocks import chart_table

    table = pd.DataFrame({f"column {n}": [n] for n in range(count)})
    chart_table(table, "A table", "A caption.")


@pytest.mark.parametrize(
    ("count", "caption"),
    [
        pytest.param(5, "A caption.", id="fits-a-phone"),
        pytest.param(
            6,
            "A caption. "
            "When the table is wider than the page, scroll it sideways to see every domain.",
            id="wider-than-a-phone",
        ),
    ],
)
def test_only_a_chart_table_wider_than_a_phone_says_to_scroll_sideways(count, caption):
    at = AppTest.from_function(draw_one_table, args=(count,)).run()

    assert [c.value for c in at.caption] == [caption]


def test_the_tables_of_the_overview_have_the_counts_of_the_bars(
    sample_data_dir,
):
    at = run_app()
    open_box(at, "table_timeline", True)
    open_box(at, "table_domains", True)

    (months,) = named(at, MONTH_TABLE)
    (domains,) = named(at, DOMAIN_TABLE)

    timeline_chart, domain_chart = (
        pio.from_json(c.proto.spec) for c in at.get("plotly_chart")
    )
    bars = {
        (pd.Timestamp(x).strftime("%Y-%m"), trace.name): int(y)
        for trace in timeline_chart.data
        for x, y in zip(trace.x, decoded(trace.y), strict=True)
    }
    shown = {
        (row[0], domain): int(value)
        for row in months.value.itertuples(index=False)
        for domain, value in zip(months.value.columns[1:], row[1:], strict=True)
        if pd.notna(value)
    }
    assert shown == bars
    assert dict(domains.value.itertuples(index=False)) == dict(
        zip(domain_chart.data[0].y, decoded(domain_chart.data[0].x), strict=True)
    )


@pytest.fixture
def state_without_country(two_more_states):  # noqa: F811
    """Link the Hanover incident to China, and give it no country."""
    eodi = read_events("eodi")
    row = eodi["event_id"] == "eodi:EODI-2025-00001"
    eodi.loc[row, ["actors", "attribution", "attributed_by", "countries"]] = [
        "CN",
        "claimed",
        "A group",
        "",
    ]
    eodi.to_csv(events_path("eodi"), index=False)


@pytest.mark.usefixtures("state_without_country")
def test_the_switch_of_a_group_draws_its_tables_and_only_it_and_a_group_with_no_country_has_no_countries_table():
    at = actors_at()
    toggle(at, "actor_RU", True)
    toggle(at, "actor_CN", True)
    before = [t.proto.alt for t in at.dataframe]
    assert not [n for n in before if n.startswith("Incidents per ")]

    toggle(at, "actor_CN_claimed_tables", True)

    drawn = [
        t.proto.alt for t in at.dataframe if t.proto.alt.startswith("Incidents per ")
    ]
    assert drawn == [
        "Incidents per month, by domain: China, Claimed by a group",
        "Incidents per domain: China, Claimed by a group",
    ]
    toggle(at, "actor_RU_official_tables", True)
    captions = [c.value for c in at.caption]
    assert (
        "Incidents per month. An empty cell means no incident. "
        "A month with no incident has no row." in captions
    )
    assert (
        "Incidents per country affected. An empty cell means no incident." in captions
    )
    assert any(
        t.proto.alt == "Incidents per country affected, by domain: "
        "Russian Federation, Attributed by an authority"
        for t in at.dataframe
    )
    toggle(at, "actor_CN_claimed_tables", False)
    toggle(at, "actor_RU_official_tables", False)
    assert [t.proto.alt for t in at.dataframe] == before


def test_the_card_of_the_points_map_links_to_the_incidents_at_a_place_with_the_filters_of_the_view(
    sample_data_dir,
):
    at = run_map()
    at.multiselect(key="sources").set_value(["eodi"]).run()
    (tile,) = [t for t in tiles_of(at) if t[0] == "At a place"]
    links = [item.proto for item in page_links(at) if item.proto.label == "At a place"]

    assert len(links) == 2
    assert links[0].query_string == tile[2] == links[1].query_string
    assert links[1].query_string == "sources=eodi&where=located"


def test_the_card_of_the_points_map_has_no_link_when_no_incident_has_a_point(
    sample_data_dir,
):
    at = run_map()
    at.multiselect(key="sources").set_value(["leiden"]).run()

    assert [i for i in page_links(at) if i.proto.label == "At a place"] == []
