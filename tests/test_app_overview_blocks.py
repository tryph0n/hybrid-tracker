"""The domain card, the countries affected and the states named on the Overview, run with AppTest.

The rules of the counts and of their order are tested as plain functions
(`test_country_ranking.py`, `test_state_counts.py`, `test_views.py`). These tests
check the wiring: what the page draws, the scale and the colour of the bars, and
that each block agrees with the page that it sums up.
"""

import json

import pytest
from colour_helpers import config_theme
from conftest import events_path, read_events
from figure_helpers import decoded
from streamlit.testing.v1 import AppTest
from streamlit.util import calc_hash
from test_app import (  # noqa: F401  (the autouse fixtures of the app tests)
    chart,
    clear_streamlit_cache,
    fake_hub,
    open_page,
    overview_at,
    overview_links,
    table_with,
)
from test_app_actors import (  # noqa: F401
    actors_at,
    labels,
    origin_only_ukraine,
    two_more_states,
)

from tracker.display.labels import ATTRIBUTION_LABELS

COUNTRY_COLUMNS = {"country", "events"}
STATE_COLUMNS = {"state", "official", "assessed", "claimed", "origin_only"}


def countries_table(at: AppTest):
    return table_with(at, "countries affected block", COUNTRY_COLUMNS)


def states_table(at: AppTest):
    return table_with(at, "states named block", STATE_COLUMNS)


def column_config(table) -> dict:
    return json.loads(table.proto.columns)


def block_of(at: AppTest, heading_start: str):
    """The column of the Overview whose heading starts with this text."""
    (found,) = [
        column
        for column in at.columns
        if next(iter(column.children.values())).value.startswith(heading_start)
    ]
    return found


def markdown_of(block) -> list[str]:
    return [e.value for e in block.children.values() if e.type == "markdown"]


def rows_of(table, *columns: str) -> list[tuple]:
    """The rows of the table; an empty cell is None."""
    cells = table.value[list(columns)].astype(object)
    return list(cells.where(cells.notna(), None).itertuples(index=False, name=None))


@pytest.fixture
def nine_states(two_more_states):  # noqa: F811
    """Give six more states to six EODI incidents: the sample then names nine states."""
    eodi = read_events("eodi")
    free = eodi.loc[
        ~eodi["event_id"].isin(["eodi:EODI-2025-00001", "eodi:EODI-2025-00042"])
        & (eodi["attribution"] == "none"),
        "event_id",
    ]
    for event_id, state in zip(
        free, ["BY", "KP", "IR", "SY", "AF", "BA"], strict=False
    ):
        row = eodi["event_id"] == event_id
        eodi.loc[row, ["actors", "attribution", "attributed_by"]] = [
            state,
            "claimed",
            "A group",
        ]
    eodi.to_csv(events_path("eodi"), index=False)


def test_the_domain_bars_count_the_domains_of_the_selection_and_follow_the_domains_filter(
    sample_data_dir,
):
    at = overview_at()

    figure = chart(at, 1)
    assert [(list(t.y), decoded(t.x)) for t in figure.data] == [
        (["Air", "Sabotage", "Violence", "Information", "Espionage"], [11, 1, 1, 4, 1])
    ]
    at.multiselect(key="domains").set_value(["espionage"]).run()
    assert [(list(t.y), decoded(t.x)) for t in chart(at, 1).data] == [
        (["Espionage"], [1])
    ]
    at.multiselect(key="domains").set_value(at.multiselect(key="domains").options).run()
    assert [(list(t.y), decoded(t.x)) for t in chart(at, 1).data] == [
        (["Air", "Sabotage", "Violence", "Information", "Espionage"], [11, 1, 1, 4, 1])
    ]


def test_the_countries_block_lists_the_first_ranked_states_of_the_countries_page_with_the_same_counts(
    sample_data_dir,
):
    at = overview_at()
    assert list(column_config(countries_table(at)))[:2] == ["country", "events"]
    assert column_config(countries_table(at))["events"]["label"] == "Incidents"
    block = rows_of(countries_table(at), "country", "events")
    assert len(block) == 5
    assert "Countries affected: top 5" in [h.value for h in at.header]

    ranking = table_with(
        open_page(overview_at(), "countries"), "ranking", {"rank", "main_domain"}
    ).value
    first = ranking[ranking["events"] > 0].head(5)
    assert block == list(zip(first["country"], first["events"], strict=True))


def test_the_countries_block_follows_the_countries_filter_and_its_heading_counts_its_rows(
    sample_data_dir,
):
    at = overview_at()
    before = rows_of(countries_table(at), "country", "events")
    at.multiselect(key="countries").set_value(["DE", "PL"]).run()

    assert rows_of(countries_table(at), "country", "events") == [
        ("Germany", 4),
        ("Poland", 3),
    ]
    assert "Countries affected: top 2" in [h.value for h in at.header]
    at.multiselect(key="countries").set_value([]).run()
    assert rows_of(countries_table(at), "country", "events") == before


@pytest.mark.parametrize(
    ("address", "heading", "line"),
    [
        pytest.param(
            {"domains": "espionage"},
            "Countries affected",
            "No country named.",
            id="no-country-named",
        ),
        pytest.param(
            {"countries": "US"},
            "Countries affected",
            "The Countries filter selects states outside the list, not counted "
            "here: United States (1).",
            id="only-a-state-outside-the-list",
        ),
    ],
)
def test_the_countries_block_with_no_row_draws_no_table_and_a_heading_with_no_count_and_says_why(
    sample_data_dir, address, heading, line
):
    at = overview_at(**address)

    block = block_of(at, heading)
    assert next(iter(block.children.values())).value == heading
    assert not [e for e in block.children.values() if e.type == "dataframe"]
    assert line in markdown_of(block)


@pytest.mark.usefixtures("two_more_states")
def test_the_states_block_lists_the_states_and_the_row_no_state_named_with_the_incidents_of_each_level():
    at = overview_at()

    table = states_table(at)
    assert list(table.value.columns) == [
        "state",
        "incidents",
        "official",
        "assessed",
        "claimed",
        "origin_only",
    ]
    assert rows_of(
        table, "state", "incidents", "official", "assessed", "claimed", "origin_only"
    ) == [
        ("Russian Federation", 9, 1, 8, 0, 0),
        ("No state named", 7, None, None, None, None),
        ("China", 1, 0, 0, 1, 0),
        ("Ukraine", 1, 0, 1, 0, 0),
    ]
    assert "States named by the sources: top 4" in [h.value for h in at.header]
    assert "No state named: 7 incidents" in labels(actors_at())
    assert not [
        line
        for line in markdown_of(block_of(at, "States named"))
        if line.startswith("No state named")
    ]


@pytest.mark.usefixtures("origin_only_ukraine")
def test_the_states_block_of_the_overview_has_the_origin_column_of_the_actors_page():
    overview = rows_of(states_table(overview_at()), "state", "incidents", "origin_only")
    actors = rows_of(states_table(actors_at()), "state", "incidents", "origin_only")

    assert ("Ukraine", 1, 1) in overview
    assert overview == actors


def test_with_no_state_named_the_states_block_has_the_one_row_no_state_named(
    sample_data_dir,
):
    at = overview_at(attributions="none")

    table = states_table(at)
    assert rows_of(table, "state", "incidents", "origin_only") == [
        ("No state named", 9, None)
    ]
    assert "States named by the sources: top 1" in [h.value for h in at.header]
    assert not [
        line
        for line in markdown_of(block_of(at, "States named"))
        if line.startswith("No state named")
    ]


@pytest.mark.usefixtures("nine_states")
def test_the_states_block_shows_the_first_five_entries_of_the_actors_page_with_no_state_named_at_its_place():
    actors = actors_at()
    entries = list(states_table(actors).value["state"])
    assert len(entries) == 10
    assert entries == [label.split(":")[0] for label in labels(actors)]

    at = overview_at()

    assert list(states_table(at).value["state"]) == entries[:5]
    assert "States named by the sources: top 5" in [h.value for h in at.header]


@pytest.mark.usefixtures("two_more_states")
def test_the_state_column_is_first_and_pinned_and_the_level_headers_are_short_with_the_full_label_as_help():
    config = column_config(states_table(overview_at()))

    assert list(config)[:2] == ["state", "incidents"]
    assert config["state"]["pinned"] is True
    assert config["state"]["width"] == "medium"
    assert [
        (config[level]["label"], config[level]["help"])
        for level in ("official", "assessed", "claimed")
    ] == [
        ("Official", "Attributed by an authority"),
        ("Assessed", str(ATTRIBUTION_LABELS["assessed"])),
        ("Claimed", "Claimed by a group"),
    ]


@pytest.mark.usefixtures("two_more_states")
@pytest.mark.parametrize("dark", [False, True], ids=["light", "dark"])
def test_the_bars_of_both_tables_run_to_the_incidents_of_the_selection_in_the_text_colour_of_the_theme(
    dark,
):
    at = overview_at(theme="dark" if dark else "light")
    incidents = 18

    for table in (countries_table(at), states_table(at)):
        bar = column_config(table)["events" if "events" in table.value else "incidents"]
        assert bar["type_config"] == {
            "type": "progress",
            "format": "%,d",
            "min_value": 0,
            "max_value": incidents,
            "color": config_theme(dark).ink,
        }
    states = column_config(states_table(at))
    assert [
        states[level]["type_config"]["format"]
        for level in ("official", "assessed", "claimed")
    ] == ["%,d"] * 3
    assert next(m for m in at.metric if m.label == "Incidents").value == str(incidents)


def test_the_bars_follow_the_incidents_of_the_filters_and_not_a_fixed_scale(
    sample_data_dir,
):
    at = overview_at(domains="espionage")

    bar = column_config(states_table(at))["incidents"]["type_config"]
    assert bar["max_value"] == 1


def test_each_block_links_to_its_page_with_the_filters_and_lang_only_from_the_address(
    sample_data_dir,
):
    def links(at: AppTest) -> dict[str, tuple]:
        wanted = {calc_hash("countries"), calc_hash("actors")}
        return {
            item.label: (item.page_script_hash, item.icon, item.query_string)
            for item in overview_links(at)
            if item.page_script_hash in wanted
        }

    assert links(overview_at(sources="eodi")) == {
        "Rank countries": (
            calc_hash("countries"),
            ":material/leaderboard:",
            "sources=eodi",
        ),
        "See all states named": (
            calc_hash("actors"),
            ":material/groups:",
            "sources=eodi",
        ),
    }
    assert {
        label: link[2]
        for label, link in links(overview_at(sources="eodi", lang="en")).items()
    } == {
        "Rank countries": "sources=eodi&lang=en",
        "See all states named": "sources=eodi&lang=en",
    }


def test_a_rerun_with_the_same_filters_counts_the_states_once_and_new_filters_count_them_again(
    sample_data_dir, derived_runs
):
    at = overview_at()
    at.run()
    assert len(derived_runs["top_states"]) == 1

    at.multiselect(key="domains").set_value(["espionage"]).run()
    assert len(derived_runs["top_states"]) == 2
