"""The links under the four headline figures of the Overview, run with AppTest.

The rules that give the counts are tested as plain functions (`test_views.py`):
a "List ..." link opens as many incidents as its figure counts. These tests check
the wiring: each figure has its link at the bottom of its tile, the links that
change filters set them on a same-tab click and open the Events page, and a
figure of 0 has no link.
"""

import re
from urllib.parse import parse_qs

import pytest
from streamlit.util import calc_hash
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    BROGEL_EODI,
    clear_streamlit_cache,
    event_table,
    fake_hub,
    follow_link,
    incident_count,
    link_incidents,
    link_with_label,
    open_page,
    overview_at,
    read_events,
    set_today,
)

LIST_ALL = "List all the incidents"
LAST_30 = "List the incidents of the last 30 days"
OFFICIAL = "List the incidents with an official attribution"


@pytest.fixture
def recent_incidents(sample_data_dir, monkeypatch):
    """Two EODI incidents in the last 30 days and one Leiden incident, which the figure leaves out."""
    set_today(monkeypatch, "2026-12-02")
    spare = [
        event_id
        for event_id in read_events("eodi")["event_id"]
        if event_id != BROGEL_EODI
    ]
    leiden_only = read_events("leiden")["event_id"].iloc[0]
    link_incidents(
        **{
            BROGEL_EODI: {"date": "2026-11-27"},
            spare[0]: {"date": "2026-11-20"},
            leiden_only: {"date": "2026-11-25"},
        }
    )


def figure_cells(at):
    """The children of each tile of the row of the four headline figures."""
    grid = next(grid for grid in at.grid if grid.get("metric"))
    return [list(cell.children.values()) for cell in grid.children.values()]


def official_count(at) -> int:
    """The incidents with an official attribution, from the help of the figure."""
    figure = next(m for m in at.metric if m.label == "Officially attributed")
    return int(re.match(r"([\d,]+) of ", figure.help).group(1).replace(",", ""))


def test_each_figure_has_its_link_at_the_bottom_of_its_tile_with_its_label_icon_and_page(
    recent_incidents,
):
    cells = figure_cells(overview_at(sources="eodi"))

    assert [[child.type for child in cell] for cell in cells] == [
        ["metric", "page_link"],
        ["metric", "page_link"],
        ["metric", "page_link"],
        ["metric", "page_link"],
    ]
    links = [cell[1] for cell in cells]
    assert [(link.proto.label, link.proto.icon) for link in links] == [
        (LIST_ALL, ":material/list:"),
        (LAST_30, ":material/list:"),
        ("Rank the countries", ":material/leaderboard:"),
        (OFFICIAL, ":material/list:"),
    ]
    assert links[0].proto.page_script_hash == calc_hash("events")
    assert links[2].proto.page_script_hash == calc_hash("countries")


def test_the_two_page_links_carry_the_filters_and_lang_only_from_the_address(
    recent_incidents,
):
    cells = figure_cells(overview_at(sources="eodi", lang="en"))

    assert cells[0][1].proto.query_string == "sources=eodi&lang=en&where=all"
    assert cells[2][1].proto.query_string == "sources=eodi&lang=en"


def test_following_the_last_30_days_link_opens_as_many_incidents_as_the_figure_with_the_sources_with_no_delay(
    recent_incidents,
):
    at = overview_at()
    figure = next(m for m in at.metric if m.label == "Last 30 days")
    assert figure.value == "2"
    at.selectbox(key="period").set_value("12m").run()

    follow_link(at, LAST_30)

    assert at.query_params["where"] == "all"
    assert at.query_params["period"] == "30d"
    assert at.query_params["sources"] == "eodi"
    assert at.multiselect(key="sources").value == ["eodi"]
    assert [t.value for t in at.title] == ["Events"]
    assert len(event_table(at)) == 2


def test_following_the_official_link_opens_as_many_incidents_as_the_help_of_the_figure_with_that_attribution_only(
    recent_incidents,
):
    at = overview_at()
    expected = official_count(at)
    assert 0 < expected < incident_count(at)

    follow_link(at, OFFICIAL)

    assert at.query_params["where"] == "all"
    assert at.query_params["attributions"] == "official"
    assert at.multiselect(key="attributions").value == ["official"]
    assert [t.value for t in at.title] == ["Events"]
    assert len(event_table(at)) == expected


def test_after_a_filter_link_is_followed_the_address_holds_the_parameters_of_the_link_in_its_order(
    recent_incidents,
):
    at = overview_at(lang="en")
    query = link_with_label(at, LAST_30).proto.query_string
    assert query == "period=30d&sources=eodi&lang=en&go=1&where=all"

    follow_link(at, LAST_30)

    assert list(at.query_params.items()) == [
        (key, values if len(values) > 1 else values[0])
        for key, values in parse_qs(query).items()
    ]


def test_each_run_that_draws_a_filter_link_gives_it_a_token_that_the_session_has_not_used(
    recent_incidents,
):
    at = overview_at()
    assert "go=1&" in link_with_label(at, LAST_30).proto.query_string

    follow_link(at, LAST_30)
    open_page(at, "overview")

    assert "go=2&" in link_with_label(at, LAST_30).proto.query_string


@pytest.mark.parametrize(
    ("cells", "address"),
    [
        pytest.param(
            [
                ["metric", "page_link"],
                ["metric"],
                ["metric", "page_link"],
                ["metric", "page_link"],
            ],
            None,
            id="last-30-days-is-zero",
        ),
        pytest.param(
            [
                ["metric", "page_link"],
                ["metric", "page_link"],
                ["metric", "page_link"],
                ["metric"],
            ],
            {"attributions": ["assessed", "claimed", "none"]},
            id="official-is-zero",
        ),
    ],
)
def test_a_figure_of_zero_has_no_link_but_the_page_links_stay(
    sample_data_dir, monkeypatch, cells, address
):
    set_today(monkeypatch, "2026-12-02")
    if address:
        spare = read_events("eodi")["event_id"].iloc[:2]
        link_incidents(
            **{
                spare.iloc[0]: {"date": "2026-11-27", "attribution": "none"},
                spare.iloc[1]: {"date": "2026-11-20", "attribution": "none"},
            }
        )

    at = overview_at(**(address or {}))

    assert [[child.type for child in cell] for cell in figure_cells(at)] == cells
