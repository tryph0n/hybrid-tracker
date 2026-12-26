"""The counts by state and attribution level, on passing rows built by hand.

No row of the published data names two states and the fixtures have no `UA` row,
so these tests are the only proof of both cases.
"""

import pandas as pd
import pytest

from tracker.display.actors import (
    LEVELS,
    group_rows,
    no_state_named,
    no_state_place,
    sources_naming_groups,
    state_level,
    state_panels,
    top_states,
    with_no_state_row,
)
from tracker.display.views import passing_rows, scope_rows
from tracker.schema import ACTOR_COLUMNS, ORIGIN_NOTE
from tracker.sources import SOURCES

ALL = {
    "domains": ["air", "cyber"],
    "categories": ["x"],
    "statuses": ["confirmed", "dismissed"],
    "attributions": ["official", "assessed", "claimed", "none"],
}


def rows_of(*rows, **filters):
    """Passing rows from (cluster, attribution, actors, countries, domain, by, status)."""
    table = pd.DataFrame(
        [
            {
                "event_id": f"r{i}",
                "cluster_id": cluster,
                "source": "s",
                "date": pd.Timestamp("2025-10-01"),
                "date_precision": "day",
                "category": "x",
                "attribution": attribution,
                "actor_codes": actors.split(";") if actors else [],
                "country_codes": countries.split(";") if countries else [],
                "domain": domain,
                "domain_label": domain.title(),
                "attributed_by": by,
                "event_status": status,
            }
            for i, (cluster, attribution, actors, countries, domain, by, status) in (
                enumerate(rows)
            )
        ]
    )
    scope = scope_rows(table, sources=["s"], order=["s"])
    return passing_rows(scope, **(ALL | filters))


def row(
    cluster,
    attribution,
    actors="",
    countries="DE",
    domain="air",
    by="",
    status="confirmed",
):
    return (cluster, attribution, actors, countries, domain, by, status)


def test_the_panel_list_is_ranked_by_incidents_then_by_state_name_and_holds_ua():
    rows = rows_of(
        row("a", "official", "RU"),
        row("b", "assessed", "RU"),
        row("c", "claimed", "UA"),
        row("d", "official", "CN"),
        row("e", "official", "BY"),
        row("f", "official", "BY"),
        row("g", "none"),
    )

    table = state_panels(rows)

    assert list(zip(table["code"], table["incidents"], strict=True)) == [
        ("BY", 2),
        ("RU", 2),
        ("CN", 1),
        ("UA", 1),
    ]


def test_an_incident_with_a_row_of_two_states_is_in_both_panels():
    rows = rows_of(row("a", "official", "RU;BY"), row("b", "official", "RU"))

    table = state_panels(rows).set_index("code")

    assert table["incidents"].to_dict() == {"RU": 2, "BY": 1}
    assert state_level(rows, "BY", "official").counts.incidents == 1


def test_a_claimed_or_assessed_row_never_counts_as_official():
    rows = rows_of(
        row("a", "claimed", "RU"),
        row("b", "assessed", "RU"),
        row("c", "official", "RU"),
    )

    assert state_level(rows, "RU", "official").counts.incidents == 1
    assert state_level(rows, "RU", "assessed").counts.incidents == 1
    assert state_level(rows, "RU", "claimed").counts.incidents == 1


def test_an_incident_with_an_official_and_an_assessed_row_counts_once_under_each_level():
    rows = rows_of(row("a", "official", "RU"), row("a", "assessed", "RU"))

    assert state_level(rows, "RU", "official").counts.incidents == 1
    assert state_level(rows, "RU", "assessed").counts.incidents == 1
    assert state_panels(rows)["incidents"].tolist() == [1]


def test_a_level_takes_its_domains_and_countries_from_its_own_rows():
    rows = rows_of(
        row("a", "official", "RU", countries="DE", domain="air"),
        row("a", "assessed", "RU", countries="PL", domain="cyber"),
    )

    counts = state_level(rows, "RU", "official").counts

    assert counts.in_domain["value"].tolist() == ["Air"]
    assert counts.by_country["code"].tolist() == ["DE"]
    assert counts.by_country_domain.to_dict("records") == [
        {"code": "DE", "domain": "Air", "events": 1}
    ]


def test_attributed_by_counts_the_incidents_of_a_state_and_level():
    rows = rows_of(
        row("a", "official", "RU", by="Court"),
        row("a", "official", "RU", by="Court"),
        row("b", "official", "RU", by="Court"),
        row("c", "official", "RU", by="Ministry"),
        row("d", "official", "RU", by=""),
        row("e", "official", "BY", by="Ministry"),
        row("f", "assessed", "RU", by="Think tank"),
    )

    assert state_level(rows, "RU", "official").attributed_by == {
        "Court": 2,
        "Ministry": 1,
    }
    assert state_level(rows, "RU", "official").counts.incidents == 4


def test_no_state_named_holds_only_the_incidents_with_no_state_in_a_passing_row():
    rows = rows_of(
        row("a", "none", countries="DE", domain="air"),
        row("b", "none", countries="PL", domain="cyber"),
        row("b", "assessed", "RU"),
        row("c", "official", "UA"),
    )

    result = no_state_named(rows)

    assert result.incidents == 1
    assert result.in_domain["value"].tolist() == ["Air"]
    assert result.by_country["code"].tolist() == ["DE"]


def test_a_row_that_does_not_pass_the_filters_counts_nowhere():
    rows = rows_of(
        row("a", "official", "RU", status="dismissed"),
        row("b", "official", "BY"),
        statuses=["confirmed"],
    )

    assert state_panels(rows)["code"].tolist() == ["BY"]
    assert state_level(rows, "RU", "official").counts.incidents == 0
    assert no_state_named(rows).incidents == 0


@pytest.mark.parametrize(
    ("code", "level"),
    [("RU", "assessed"), ("UA", "official")],
    ids=["level-with-no-row", "state-with-no-row"],
)
def test_a_level_with_no_row_for_the_state_gives_no_incident(code, level):
    rows = rows_of(row("a", "official", "RU;BY"), row("b", "official", "RU"))

    result = state_level(rows, code, level)

    assert result.counts.incidents == 0
    assert result.counts.in_domain.empty
    assert result.counts.by_country.empty
    assert result.counts.by_country_domain.empty
    assert result.attributed_by == {}


@pytest.mark.parametrize(
    ("states", "none", "place"),
    [
        pytest.param([5, 3], 7, 0, id="more than each state: first"),
        pytest.param([9, 3, 1], 7, 1, id="between the states"),
        pytest.param([9, 7, 1], 7, 1, id="a state with the same count comes after"),
        pytest.param([9, 3], 0, 2, id="no incident: last"),
        pytest.param([], 4, 0, id="no state: the only place"),
    ],
)
def test_no_state_named_comes_after_the_states_with_more_incidents(states, none, place):
    panels = pd.DataFrame({"incidents": states}, dtype="int64")

    assert no_state_place(panels, none) == place


def test_the_top_states_keep_the_panel_order_and_each_level_count_is_the_one_of_the_state_page():
    rows = rows_of(
        row("a", "official", "RU"),
        row("a", "assessed", "RU"),
        row("b", "assessed", "RU;BY"),
        row("c", "claimed", "RU"),
        row("d", "official", "BY"),
        row("e", "claimed", "UA"),
        row("f", "none"),
    )
    panels = state_panels(rows)

    top = top_states(rows, panels)

    assert top["code"].tolist() == panels["code"].tolist() == ["RU", "BY", "UA"]
    assert top["incidents"].tolist() == panels["incidents"].tolist()
    for _, state in top.iterrows():
        for level in LEVELS:
            assert (
                state[level] == state_level(rows, state["code"], level).counts.incidents
            )
    assert top[list(LEVELS)].to_dict("records") == [
        {"official": 1, "assessed": 2, "claimed": 1},
        {"official": 1, "assessed": 1, "claimed": 0},
        {"official": 0, "assessed": 0, "claimed": 1},
    ]


def test_the_top_states_keep_every_state_with_ties_by_state_name():
    rows = rows_of(
        row("a", "official", "UA"),
        row("b", "official", "CN"),
        row("c", "official", "BY"),
        row("d", "official", "RU"),
        row("e", "official", "RU"),
    )

    top = top_states(rows, state_panels(rows))

    assert top["code"].tolist() == ["RU", "BY", "CN", "UA"]


def test_the_top_states_of_rows_that_name_no_state_are_empty_with_a_column_for_each_level():
    rows = rows_of(row("a", "none"))

    top = top_states(rows, state_panels(rows))

    assert top.empty
    assert set(LEVELS) <= set(top.columns)


@pytest.mark.parametrize(
    ("none", "limit", "shown"),
    [
        pytest.param(7, 5, ["RU", "", "CN", "UA"], id="between the states"),
        pytest.param(
            9, 3, ["", "RU", "CN"], id="tie: before the state; the last leaves"
        ),
        pytest.param(0, 5, ["RU", "CN", "UA", ""], id="0 incidents: last"),
        pytest.param(0, 3, ["RU", "CN", "UA"], id="place after the limit: no row"),
        pytest.param(
            9, None, ["", "RU", "CN", "UA"], id="no limit: every state and the row"
        ),
        pytest.param(
            1,
            2,
            ["RU", ""],
            id="last place inside the limit: the row is last and the tied states leave",
        ),
    ],
)
def test_the_no_state_row_takes_its_place_among_the_first_states_and_the_last_one_leaves(
    none, limit, shown
):
    rows = rows_of(
        *[row(f"r{i}", "official", "RU") for i in range(9)],
        row("c", "claimed", "CN"),
        row("u", "assessed", "UA"),
    )
    top = top_states(rows, state_panels(rows))

    result = with_no_state_row(top, none, limit, "No state named")

    assert result["code"].tolist() == shown
    line = result[result["code"] == ""]
    assert line["state"].tolist() in ([], ["No state named"])
    assert line["incidents"].tolist() in ([], [none])
    assert line[list(LEVELS)].isna().all().all()
    assert result[result["code"] != ""][list(LEVELS)].notna().all().all()


def test_with_no_state_in_the_rows_the_no_state_row_is_the_only_row_and_the_top_is_not_changed():
    rows = rows_of(row("a", "none"))
    top = top_states(rows, state_panels(rows))
    before = top.copy()

    result = with_no_state_row(top, 4, 5, "No state named")

    assert result[["state", "incidents"]].values.tolist() == [["No state named", 4]]
    assert result[list(LEVELS)].isna().all().all()
    pd.testing.assert_frame_equal(top, before)


def test_the_no_state_row_keeps_the_level_counts_of_the_states_as_integers():
    rows = rows_of(row("a", "official", "RU"), row("b", "claimed", "RU"))
    top = top_states(rows, state_panels(rows))

    result = with_no_state_row(top, 1, 5, "No state named")

    assert result[result["code"] == "RU"][list(LEVELS)].to_dict("records") == [
        {"official": 1, "assessed": 0, "claimed": 1}
    ]
    assert result[list(LEVELS)].dtypes.tolist() == ["Int64"] * 3


def test_the_origin_only_count_leaves_out_an_incident_with_another_row_and_the_no_state_row_is_empty():
    note = f"CEDB, {ORIGIN_NOTE}, source"
    rows = rows_of(
        row("a", "assessed", "RU", by=note),
        row("a", "assessed", "RU", by=note),
        row("b", "assessed", "RU", by=note),
        row("b", "official", "RU", by="Ministry"),
        row("c", "assessed", "RU", by="Media"),
        row("d", "assessed", "RU;UA", by=note),
        row("e", "none"),
    )
    top = top_states(rows, state_panels(rows))

    assert top.set_index("code")["origin_only"].to_dict() == {"RU": 2, "UA": 1}
    result = with_no_state_row(top, 1, None, "No state named")
    assert result.loc[result["code"] == "", "origin_only"].isna().all()
    assert result["origin_only"].dtype == "Int64"


def test_the_origin_only_count_is_zero_for_each_state_when_no_row_holds_the_words():
    rows = rows_of(row("a", "official", "RU", by=None), row("b", "claimed", "UA"))

    top = top_states(rows, state_panels(rows))

    assert top["origin_only"].tolist() == [0, 0]


def named_rows(*cells):
    """Passing rows from (cluster, source, actor_name) cells, in the order given."""
    rows = rows_of(*(row(cluster, "assessed", "RU") for cluster, _, _ in cells))
    rows["source"] = [source for _, source, _ in cells]
    rows["actor_name"] = [name for _, _, name in cells]
    return rows


def threat_table(*groups):
    """A `threat_actors` table from (actor, aliases, country, source, publisher, quote)."""
    table = pd.DataFrame(
        [
            dict.fromkeys(ACTOR_COLUMNS)
            | {
                "actor": actor,
                "aliases": aliases,
                "country": country,
                "country_source": by,
                "country_publisher": publisher,
                "country_quote": quote,
            }
            for actor, aliases, country, by, publisher, quote in groups
        ],
        columns=ACTOR_COLUMNS,
    )
    return table


def test_a_group_counts_each_incident_once_with_its_sources_in_registry_order():
    first, second = list(SOURCES)[:2]
    rows = named_rows(
        ("a", second, "APT28"),
        ("a", first, "APT28"),
        ("b", first, "APT28; Sandworm"),
        ("c", first, "Sandworm"),
        ("d", first, None),
        ("e", first, ""),
    )

    result = group_rows(rows, None, "MISP galaxy")

    assert result.to_dict("records") == [
        {
            "group": "APT28",
            "incidents": 2,
            "sources": f"{SOURCES[first].short_name}, {SOURCES[second].short_name}",
        },
        {"group": "Sandworm", "incidents": 2, "sources": SOURCES[first].short_name},
    ]


def test_the_groups_are_ranked_by_incidents_then_by_name_ignoring_case_and_accents():
    rows = named_rows(
        ("a", "cedb", "APT1"),
        ("f", "cedb", "Altahrea Team"),
        ("g", "cedb", "\u00c9quipe"),
        ("h", "cedb", "Zeta"),
        ("b", "cedb", "Sandworm"),
        ("c", "cedb", "Sandworm"),
        ("d", "cedb", "APT28"),
        ("e", "cedb", "APT28"),
    )

    assert group_rows(rows, None, "MISP galaxy")["group"].tolist() == [
        "APT28",
        "Sandworm",
        "Altahrea Team",
        "APT1",
        "\u00c9quipe",
        "Zeta",
    ]


def test_the_values_of_the_table_are_shown_as_recorded():
    rows = named_rows(
        ("a", "cedb", "Killnet"),
        ("b", "cedb", "APT28"),
        ("b2", "cedb", "APT28"),
        ("c", "cedb", "Anonymous Sudan"),
        ("d", "cedb", "NoName057(16)"),
        ("e", "cedb", "Unlisted"),
    )
    table = threat_table(
        ("APT28", ["Sofacy", "FANCY BEAR"], "RU", "misp-galaxy", None, None),
        ("Killnet", [], "RU", "curation", "Flashpoint", "pro-Russian"),
        ("Anonymous Sudan", ["Storm-1359"], None, None, None, None),
        ("NoName057(16)", ["NoName"], "RU", "curation", "Eurojust", "likely based"),
    )

    result = group_rows(rows, table, "MISP galaxy").set_index("group")

    assert result.loc[
        "APT28", ["aliases", "country", "country_by", "words"]
    ].tolist() == [
        ["Sofacy", "FANCY BEAR"],
        "Russian Federation",
        "MISP galaxy",
        "",
    ]
    assert result.loc["Killnet", ["aliases", "country_by", "words"]].tolist() == [
        [],
        "Flashpoint",
        "pro-Russian",
    ]
    assert result.loc["NoName057(16)", ["country_by", "words"]].tolist() == [
        "Eurojust",
        "likely based",
    ]
    assert result.loc[
        "Anonymous Sudan", ["aliases", "country", "country_by", "words"]
    ].tolist() == [
        ["Storm-1359"],
        "",
        "",
        "",
    ]
    assert result.loc[
        "Unlisted", ["aliases", "country", "country_by", "words"]
    ].tolist() == [
        [],
        "",
        "",
        "",
    ]
    assert list(result.columns) == [
        "incidents",
        "sources",
        "aliases",
        "country",
        "country_by",
        "words",
    ]


def test_rows_that_name_no_group_give_no_row():
    rows = named_rows(("a", "cedb", None))

    assert group_rows(rows, None, "MISP galaxy").empty
    assert group_rows(rows, threat_table(), "MISP galaxy").empty


def test_the_sources_that_name_a_group_are_those_of_the_rows_with_a_group_in_registry_order():
    first, second, third = list(SOURCES)[:3]
    events = named_rows(
        ("a", third, ""),
        ("b", second, "APT28"),
        ("c", first, "Sandworm"),
        ("d", second, None),
    )

    assert sources_naming_groups(events) == [
        SOURCES[first].short_name,
        SOURCES[second].short_name,
    ]
    assert sources_naming_groups(events.iloc[[0, 3]]) == []


def test_on_a_french_page_the_states_of_one_count_come_in_french_name_order(language):
    language("fr")
    rows = rows_of(
        ("c1", "official", "US", "", "air", "x", "confirmed"),
        ("c2", "official", "UA", "", "air", "x", "confirmed"),
        ("c3", "official", "BR", "", "air", "x", "confirmed"),
    )

    assert state_panels(rows)["state"].tolist() == ["Brésil", "États-Unis", "Ukraine"]
