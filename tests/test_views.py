"""Scope, passing rows, lines and counts of the dashboard, on frames built by hand."""

import dataclasses
import re
from datetime import date

import numpy as np
import pandas as pd
import pytest
from conftest import DATA_DIR, OPEN_SOURCES

from tracker.display import views
from tracker.display.labels import SOURCE_NAMES, shown_name
from tracker.display.texts import (
    as_written,
    count_title,
    country_only_caption,
    covered_sources,
    domain_note_text,
    last_30_sources,
    latest_caption,
    left_out_note,
    map_notes,
    month_note,
    no_country_note,
    outside_note,
    place_help,
    refresh_of,
    split_line,
    stop_text,
    tile_helps,
    timeline_notes,
    timeline_title,
    where_label,
)
from tracker.display.views import (
    FRESHNESS_LABELS,
    PANEL_WORDS,
    SOURCES_LABELS,
    CountryOnly,
    DomainEnd,
    DomainNote,
    Filters,
    SourceStop,
    WhereSplit,
    bars_table,
    bin_start,
    build_tables,
    cc_by_rows,
    coordinate_coverage,
    count_by_country,
    country_bars,
    country_hover,
    country_only,
    coverage_bars,
    date_text,
    date_texts,
    definitions_tables,
    first_covered_day,
    freshness_table,
    has_point,
    incident_lines,
    incident_panel,
    last_fetch,
    latest_dates,
    memberships,
    month_dated_in_windows,
    official_by_actor,
    open_bin_date,
    partial_first_bin_date,
    passing_rows,
    per_source_values,
    place_precision_table,
    places,
    prepare_events,
    published_sources,
    recent_counts,
    records_table,
    scope_rows,
    search_groups,
    search_incidents,
    source_date,
    source_shares,
    source_stops,
    sources_table,
    span_texts,
    split_by_scope,
    split_timeline,
    stop_mark,
    where_part,
    where_split,
    with_clusters,
    with_code_lists,
    with_no_point,
)
from tracker.schema import (
    ATTRIBUTIONS,
    CATEGORIES,
    DOMAINS,
    EVENT_STATUSES,
    PUBLISHED_COLUMNS,
    read_csv,
)
from tracker.sources import SOURCES

ORDER = ["eodi", "leiden"]
NAMES = {"eodi": "EODI", "leiden": "Leiden"}
COLUMNS = [
    "event_id",
    "source",
    "date",
    "domain",
    "category",
    "event_status",
    "attribution",
    "actors",
    "countries",
    "cluster_id",
    "title",
    "lat",
    "lon",
]

ALL = {
    "domains": ["air", "sabotage", "cyber", "espionage", "other"],
    "categories": [
        "drone_overflight",
        "airport_disruption",
        "arson",
        "intrusion",
        "reconnaissance",
        "unclassified",
    ],
    "statuses": ["confirmed", "unconfirmed", "dismissed"],
    "attributions": ["official", "assessed", "claimed", "none"],
}


def frame(rows):
    """A table from rows with a title, a place and a date typed.

    Each row is (event_id, source, date, domain, category, status, attribution,
    actors, countries, cluster_id).
    """
    table = pd.DataFrame(
        [
            (*row, f"title of {row[0]}", 1.0 if row[1] == "eodi" else None, 2.0)
            for row in rows
        ],
        columns=COLUMNS,
    )
    table["date"] = pd.to_datetime(table["date"])
    table["lon"] = table["lat"]
    table["place"] = "place"
    table["geo_precision"] = table["lat"].map(
        lambda lat: "country" if pd.isna(lat) else "exact"
    )
    table["end_date"] = pd.NaT
    table["date_precision"] = "day"
    return with_code_lists(table)


@pytest.fixture
def events():
    """Four incidents: three of one row, and `e1` that two sources record."""
    return frame(
        [
            (
                "e1",
                "eodi",
                "2025-10-04",
                "air",
                "drone_overflight",
                "dismissed",
                "none",
                "",
                "DE",
                "e1",
            ),
            (
                "l1",
                "leiden",
                "2025-10-01",
                "espionage",
                "reconnaissance",
                "confirmed",
                "official",
                "RU;BY",
                "DE;SE",
                "e1",
            ),
            (
                "e2",
                "eodi",
                "2025-11-01",
                "air",
                "airport_disruption",
                "confirmed",
                "official",
                "RU",
                "PL",
                "e2",
            ),
            (
                "l3",
                "leiden",
                "2025-12-01",
                "other",
                "unclassified",
                "confirmed",
                "claimed",
                "IR",
                "",
                "l3",
            ),
            (
                "l4",
                "leiden",
                "2025-12-05",
                "cyber",
                "intrusion",
                "unconfirmed",
                "assessed",
                "CN",
                "FR",
                "l4",
            ),
        ]
    )


def scope_of(events, sources=("eodi", "leiden")):
    return scope_rows(events, sources=sources, order=ORDER)


def listed(events, sources=("eodi", "leiden"), **filters):
    scope = scope_of(events, sources)
    return passing_rows(scope, **(ALL | filters))


def test_code_lists_of_empty_cells_are_empty(events):
    assert events["actor_codes"][0] == []
    assert events["country_codes"][3] == []
    assert events["actor_codes"][1] == ["RU", "BY"]


def test_the_source_filter_removes_the_rows_of_the_other_sources(events):
    scope = scope_of(events, ["leiden"])

    assert set(scope["source"]) == {"leiden"}
    assert list(scope["event_id"]) == ["l1", "l3", "l4"]


def test_the_line_row_is_the_first_row_in_the_source_order(events):
    reversed_rows = events.iloc[::-1]

    scope = scope_of(reversed_rows)

    line = scope[scope["is_line"]].set_index("cluster_id")
    assert line.loc["e1", "event_id"] == "e1"
    assert set(scope.loc[scope["cluster_id"] == "e1", "line_date"]) == {
        pd.Timestamp("2025-10-04")
    }


def test_the_line_row_moves_to_the_other_source_when_the_first_is_out_of_scope(events):
    scope = scope_of(events, ["leiden"])

    line = scope[scope["is_line"]].set_index("cluster_id")
    assert line.loc["e1", "event_id"] == "l1"
    assert set(scope.loc[scope["cluster_id"] == "e1", "line_date"]) == {
        pd.Timestamp("2025-10-01")
    }


@pytest.mark.parametrize(
    ("selection", "kept"),
    [
        ({}, None),
        ({"actors": ["BY"]}, ["l1"]),
        ({"attributions": ["none"]}, ["e1"]),
        ({"countries": ["SE"]}, ["l1"]),
    ],
    ids=["empty", "actor", "attribution", "country"],
)
def test_selection_keeps_the_rows_that_match(events, selection, kept):
    """An empty selection keeps every row; attribution only filters."""
    shown = listed(events, **selection)
    assert sorted(shown["event_id"]) == sorted(kept or events["event_id"])


def test_a_filter_tests_its_conditions_on_the_same_row(events):
    kept = listed(events, domains=["air"], statuses=["confirmed", "unconfirmed"])

    assert list(kept["event_id"]) == ["e2"]


def test_an_incident_stays_when_one_source_dismisses_it_and_another_does_not(events):
    kept = listed(events, statuses=["confirmed", "unconfirmed"])

    assert set(kept["cluster_id"]) == {"e1", "e2", "l3", "l4"}


@pytest.mark.parametrize(
    ("column", "actors", "expected"),
    [
        pytest.param("domain", "", "air", id="same-value"),
        pytest.param("actors", None, "", id="every-row-empty"),
    ],
)
def test_values_that_agree_show_once(column, actors, expected):
    rows = frame(
        [
            ("a", "eodi", "2025-10-04", "air", "x", "s", "none", actors, "DE", "a"),
            ("b", "leiden", "2025-10-04", "air", "x", "s", "none", actors, "DE", "a"),
        ]
    )

    values = per_source_values(scope_of(rows), column, NAMES)

    assert values["a"] == expected


def test_rows_with_no_incident_id_are_one_incident_for_the_lines_and_the_texts():
    rows = frame(
        [
            ("a", "eodi", "2025-10-04", "air", "x", "s", "none", None, "DE", None),
            ("b", "leiden", "2025-10-05", "sea", "x", "s", "none", None, "DE", None),
            ("c", "eodi", "2025-10-06", "air", "x", "s", "none", None, "DE", "k"),
        ]
    )

    scope = scope_of(rows)
    values = per_source_values(scope, "domain", NAMES)

    assert scope["is_line"].tolist() == [True, True, False]
    assert scope["line_date"].isna().tolist() == [True, False, True]
    assert values.tolist() == ["air (EODI); sea (Leiden)", "air"]


def test_values_that_differ_show_with_the_name_of_each_source(events):
    scope = scope_of(events)

    assert per_source_values(scope, "domain", NAMES)["e1"] == (
        "air (EODI); espionage (Leiden)"
    )


def test_a_text_keeps_the_order_of_the_rows_and_gives_a_repeated_value_of_a_source_once():
    scope = pd.DataFrame(
        {
            "cluster_id": ["z", "z", "z", "z", "a", "m"],
            "source": ["leiden", "eodi", "eodi", "eodi", "eodi", "leiden"],
            "domain": ["air", "air", "espionage", "air", "air", None],
        }
    )

    values = per_source_values(scope, "domain", NAMES)

    assert list(values.index) == ["z", "a", "m"]
    assert values["z"] == "air (Leiden); air (EODI); espionage (EODI)"
    assert values["a"] == "air"
    assert values["m"] == ""


@pytest.mark.parametrize(
    ("column", "expected"),
    [
        (
            pd.Series(["a", "b", "a", "c"], index=[7, 3, 5, 1]),
            {7: True, 3: False, 5: True, 1: True},
        ),
        (pd.Series([], dtype=str), {}),
    ],
    ids=["texts", "empty column"],
)
def test_member_marks_the_items_that_the_values_hold_and_keeps_the_index(
    column, expected
):
    marks = views.member(column, pd.Series(["a", "c", "c"]))

    assert marks.to_dict() == expected
    assert marks.dtype == bool


def test_first_of_each_keeps_the_first_row_of_each_combination_in_order():
    frame = pd.DataFrame(
        {"a": ["x", "y", "x", "x", "y"], "b": ["1", "1", "2", "1", "1"]},
        index=[10, 11, 12, 13, 14],
    )

    kept = views.first_of_each(frame, ["a", "b"])

    assert kept.index.tolist() == [10, 11, 12]
    assert kept.equals(frame.drop_duplicates(["a", "b"]))


def test_explode_lists_gives_one_row_for_each_item_and_keeps_the_index():
    frame = pd.DataFrame({"id": ["a", "b", "c"], "value": [["x", "y"], [], ["z"]]})

    out = views.explode_lists(frame, "value")

    assert out["id"].tolist() == ["a", "a", "c"]
    assert out["value"].tolist() == ["x", "y", "z"]
    assert out.index.tolist() == [0, 0, 2]


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        pytest.param(pd.Series(["xy", "z"], dtype="str"), ["xy", "z"], id="texts"),
        pytest.param(
            pd.Series([["x", "y"], "zw"], dtype=object),
            ["x", "y", "zw"],
            id="mixed lists and texts",
        ),
    ],
)
def test_explode_lists_reads_a_column_that_is_not_made_of_lists_like_explode(
    values, expected
):
    frame = pd.DataFrame({"value": values})

    out = views.explode_lists(frame, "value")

    assert out["value"].tolist() == expected


def test_count_pairs_counts_and_flags_the_lines_of_each_code_and_domain_in_order():
    pairs = pd.DataFrame(
        {
            "code": ["PL", "DE", "PL", "PL", "DE"],
            "domain": ["Air", "Sea", "Air", "Land", "Sea"],
        }
    )

    counts = views.count_pairs(pairs, np.array([True, False, False, True, True]))

    assert counts.to_dict("list") == {
        "code": ["DE", "PL", "PL"],
        "domain": ["Sea", "Air", "Land"],
        "total": [2, 2, 1],
        "flagged": [1, 1, 1],
    }


def test_a_link_column_keeps_the_first_url_of_the_source_for_an_incident():
    lines = pd.DataFrame({"cluster_id": ["c1", "c2", "c3", "c4"]})
    listed = pd.DataFrame(
        {
            "cluster_id": ["c1", "c1", "c1", "c2", "c3"],
            "source": ["eodi", "eodi", "leiden", "eodi", "other"],
            "url": ["u1", "u2", "u3", "u4", "u5"],
        }
    )

    views.add_link_columns(lines, listed, ["eodi", "leiden"])

    assert lines["link_eodi"].tolist() == ["u1", "u4", "", ""]
    assert lines["link_leiden"].tolist() == ["u3", "", "", ""]


def test_an_empty_value_stays_empty_for_its_source(events):
    scope = scope_of(events)

    assert per_source_values(scope, "actors", NAMES)["e1"] == "— (EODI); RU;BY (Leiden)"


def test_the_line_takes_title_and_date_from_the_first_row_and_values_from_all(events):
    events.loc[events["event_id"] == "e1", "geo_precision"] = "place"
    events.loc[events["event_id"] == "l1", "geo_precision"] = "exact"
    scope = scope_of(events)
    passing = passing_rows(scope, **ALL)

    lines = incident_lines(
        scope, passing, fields=["domain", "event_status"], names=NAMES
    ).set_index("cluster_id")

    line = lines.loc["e1"]
    assert line["title"] == "title of e1"
    assert line["date"] == pd.Timestamp("2025-10-04")
    assert line["line_source"] == "eodi"
    assert line["geo_precision"] == "place"
    assert line["domain"] == "air (EODI); espionage (Leiden)"
    assert line["event_status"] == "dismissed (EODI); confirmed (Leiden)"
    assert list(lines.index) == ["e1", "e2", "l3", "l4"]


def rows_of_one_incident(*rows):
    """The prepared rows of the incident `k`, each as (event_id, source, date, end_date)."""
    table = frame(
        [
            (i, s, day, "cyber", "intrusion", "confirmed", "none", "", "DE", "k")
            for i, s, day, _ in rows
        ]
    )
    table = table.reindex(columns=table.columns.union(PUBLISHED_COLUMNS))
    return prepare_events(
        table.assign(
            end_date=[end for *_, end in rows],
            n_sources=len({source for _, source, *_ in rows}),
        )
    )


THREE_ATTACKS = [
    ("c1", "cedb", "2026-08-04", None),
    ("c2", "cedb", "2026-08-02", None),
    ("c3", "cedb", "2026-08-07", None),
]
WITH_EUREPOC = [
    ("e1", "eurepoc", "2026-08-03", "2026-08-05"),
    ("c1", "cedb", "2026-08-07", None),
    ("c2", "cedb", "2026-08-02", None),
]


@pytest.mark.parametrize(
    ("rows", "sources", "line_row", "start", "end", "period"),
    [
        pytest.param(
            THREE_ATTACKS,
            ["eurepoc", "cedb"],
            "c2",
            "2026-08-02",
            "2026-08-07",
            ("2026-08-02", "2026-08-07"),
            id="the-lowest-id-is-not-the-earliest",
        ),
        pytest.param(
            [
                ("c1", "cedb", "2026-08-02", "2026-08-09"),
                ("c2", "cedb", "2026-08-04", None),
            ],
            ["eurepoc", "cedb"],
            "c1",
            "2026-08-02",
            "2026-08-09",
            ("2026-08-02", "2026-08-09"),
            id="an-end-date-after-the-last-row",
        ),
        pytest.param(
            [
                ("c1", "cedb", "2026-08-02", None),
                ("c2", "cedb", "2026-08-02", None),
            ],
            ["eurepoc", "cedb"],
            "c1",
            "2026-08-02",
            None,
            None,
            id="one-day-takes-the-lowest-id",
        ),
        pytest.param(
            WITH_EUREPOC,
            ["eurepoc", "cedb"],
            "e1",
            "2026-08-03",
            "2026-08-05",
            None,
            id="another-source-does-not-change-the-dates",
        ),
        pytest.param(
            WITH_EUREPOC,
            ["cedb"],
            "c2",
            "2026-08-02",
            "2026-08-07",
            ("2026-08-02", "2026-08-07"),
            id="the-first-source-is-out-of-scope",
        ),
    ],
)
def test_the_first_source_dates_the_incident_from_its_earliest_row_to_its_last_day(
    rows, sources, line_row, start, end, period
):
    scope = scope_rows(
        rows_of_one_incident(*rows), sources=sources, order=["eurepoc", "cedb"]
    )

    lines = incident_lines(scope, scope, fields=[], names={})

    (line,) = lines.to_dict("records")
    assert line["title"] == f"title of {line_row}"
    assert line["date"] == pd.Timestamp(start)
    assert (None if pd.isna(line["end_date"]) else line["end_date"]) == (
        end and pd.Timestamp(end)
    )
    assert set(memberships(scope, "domain")["line_date"]) == {pd.Timestamp(start)}
    assert incident_panel(lines, scope, [0]).period == period


def test_the_panel_counts_the_records_and_the_sources_of_the_cluster_out_of_scope_too():
    events = rows_of_one_incident(*WITH_EUREPOC)
    scope = scope_rows(events, sources=["cedb"], order=["eurepoc", "cedb"])

    panel = incident_panel(
        incident_lines(scope, scope, fields=[], names={}), scope, [0]
    )

    assert (panel.n_records, panel.n_sources) == (3, 2)
    assert [row["event_id"] for row in panel.rows] == ["c2", "c1"]


@pytest.mark.parametrize(
    "filters",
    [{"domains": ["espionage"]}, {"statuses": ["dismissed"]}],
    ids=["leaves-out-the-line-row", "leaves-out-the-other-row"],
)
def test_a_line_does_not_change_with_a_filter_other_than_the_source(events, filters):
    scope = scope_of(events)
    fields = ["domain", "event_status", "countries"]

    def line(**changes):
        passing = passing_rows(scope, **(ALL | changes))
        lines = incident_lines(scope, passing, fields=fields, names=NAMES)
        return lines.set_index("cluster_id").loc["e1"]

    assert line(**filters).equals(line())


def test_the_line_of_a_filtered_out_incident_is_not_listed(events):
    scope = scope_of(events)
    passing = passing_rows(scope, **(ALL | {"domains": ["cyber"]}))

    lines = incident_lines(scope, passing, fields=["domain"], names=NAMES)

    assert list(lines["cluster_id"]) == ["l4"]


def test_has_country_follows_the_passing_rows(events):
    scope = scope_of(events)
    passing = passing_rows(scope, **ALL)

    lines = incident_lines(scope, passing, fields=[], names=NAMES)

    assert dict(zip(lines["cluster_id"], lines["has_country"], strict=True)) == {
        "e1": True,
        "e2": True,
        "l3": False,
        "l4": True,
    }


def test_an_incident_counts_in_each_domain_of_its_passing_rows(events):
    both = memberships(listed(events), "domain")
    espionage_only = memberships(listed(events, domains=["espionage"]), "domain")

    assert sorted(zip(both["cluster_id"], both["value"], strict=True)) == [
        ("e1", "air"),
        ("e1", "espionage"),
        ("e2", "air"),
        ("l3", "other"),
        ("l4", "cyber"),
    ]
    assert list(
        zip(espionage_only["cluster_id"], espionage_only["value"], strict=True)
    ) == [("e1", "espionage")]


def test_an_incident_counts_once_in_a_country_that_two_sources_give():
    shared = frame(
        [
            (
                "a",
                "eodi",
                "2025-10-04",
                "air",
                "drone_overflight",
                "confirmed",
                "none",
                "",
                "DE",
                "a",
            ),
            (
                "b",
                "leiden",
                "2025-10-04",
                "air",
                "drone_overflight",
                "confirmed",
                "none",
                "",
                "DE;SE",
                "a",
            ),
        ]
    )

    found = memberships(listed(shared), "country_codes")

    assert sorted(found["value"]) == ["DE", "SE"]


def test_a_membership_carries_the_date_of_the_line(events):
    found = memberships(listed(events), "domain")

    dates = found.set_index(["cluster_id", "value"])["line_date"]
    assert dates[("e1", "espionage")] == pd.Timestamp("2025-10-04")


def test_the_official_count_by_state_uses_the_official_rows_only(events):
    rows = listed(events)

    assert official_by_actor(rows) == {"RU": 2, "BY": 1}
    assert official_by_actor(rows[rows["attribution"] == "none"]) == {}


def lines_of(events):
    scope = scope_of(events)
    passing = passing_rows(scope, **ALL)
    return incident_lines(scope, passing, fields=[], names=NAMES), scope


def test_coordinate_coverage_splits_the_sources(events):
    _, scope = lines_of(events)

    coverage = coordinate_coverage(scope)

    assert coverage.sources_with == ["eodi"]
    assert coverage.sources_without == ["leiden"]


def test_the_split_adds_up_to_the_incidents(events):
    events.loc[events["event_id"] == "l3", ["geo_precision", "place"]] = [
        "region",
        "EUROPE",
    ]
    lines, _ = lines_of(events)

    split = where_split(lines)

    assert (split.total, split.located, split.countries_only, split.no_country) == (
        4,
        2,
        1,
        1,
    )
    assert not split.at_sea
    assert split_line(split) == (
        "4 incidents: 2 at a place (map), 1 in a country only (bars), 1 with no country"
    )


def test_each_line_has_the_part_of_the_split_that_counts_it(events):
    events.loc[events["event_id"] == "l3", ["geo_precision", "place"]] = [
        "region",
        "EUROPE",
    ]
    lines, _ = lines_of(events)

    part = where_part(lines)

    assert part.value_counts().to_dict() == {"located": 2, "country": 1, "none": 1}
    assert part[has_point(lines)].eq("located").all()
    assert part[~has_point(lines) & lines["has_country"]].eq("country").all()
    assert part[~has_point(lines) & ~lines["has_country"]].eq("none").all()


def test_the_split_line_of_the_fixture_lines_is_the_text_of_the_first_box():
    fixtures = [read_csv(DATA_DIR / f"{name}.csv") for name in OPEN_SOURCES]
    events = pd.concat(fixtures, ignore_index=True)
    events["date"] = pd.to_datetime(events["date"])
    events = with_code_lists(with_clusters(events))
    published = published_sources(events, list(SOURCES))
    scope = scope_rows(events, sources=published, order=published)
    passing = passing_rows(
        scope,
        domains=DOMAINS,
        categories=CATEGORIES,
        statuses=["confirmed", "unconfirmed"],
        attributions=ATTRIBUTIONS,
    )
    names = SOURCE_NAMES

    lines = incident_lines(scope, passing, fields=[], names=names)

    assert split_line(where_split(lines)) == (
        "18 incidents: 8 at a place (map), 9 in a country only (bars), 1 at sea only"
    )


def where_split_of(**counts):
    return WhereSplit(at_sea=True, **counts)


def test_a_table_without_cluster_columns_counts_each_row_once():
    table = pd.DataFrame({"event_id": ["a", "b"]})

    result = with_clusters(table)

    assert list(result["cluster_id"]) == ["a", "b"]
    assert result["is_canonical"].all()
    assert (result["n_sources"] == 1).all()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-11-20", "2026-11-20"),
        ("2026-01-13T14:22:43Z", "2026-01-13 14:22 UTC"),
        ("2026-11-26T03:15:00+02:00", "2026-11-26 01:15 UTC"),
        ("2026-11-26T03:15:00", "2026-11-26 03:15 UTC"),
        ("not a date", "not a date"),
        (None, ""),
        (float("nan"), ""),
    ],
    ids=["day", "utc", "offset", "no-time-zone", "not-a-date", "none", "nan"],
)
def test_a_source_date_keeps_the_precision_of_the_source(value, expected):
    assert source_date(value) == expected


def test_the_latest_dates_come_from_the_newest_run_of_each_source():
    quality = pd.DataFrame(
        {
            "source": ["a", "a", "b"],
            "run_at": ["2026-11-02T00:00:00+00:00"] + ["2026-11-01T00:00:00+00:00"] * 2,
            "downloaded_at": ["2026-11-02T01:02:00+00:00", "x", None],
            "updated_by_source": ["2026-11-02", "y", None],
        }
    )
    assert latest_dates(quality) == {
        "a": ("2026-11-02 01:02 UTC", "2026-11-02"),
        "b": ("", ""),
    }
    assert latest_dates(quality.drop(columns="downloaded_at")) == {}
    assert latest_dates(None) == {}


def test_the_domains_of_each_country_come_from_the_rows_that_name_it_and_count_once():
    rows = pd.DataFrame(
        {
            "cluster_id": ["a", "a", "b", "b", "c"],
            "country_codes": [["DE"], ["PL", "FR"], ["DE", "PL"], ["DE"], []],
            "domain_label": ["Air", "Cyber", "Air", "Air", "Air"],
        }
    )

    table = views.count_by_country_domain(rows)

    assert table.sort_values(["code", "domain"]).to_dict("records") == [
        {"code": "DE", "domain": "Air", "events": 2},
        {"code": "FR", "domain": "Cyber", "events": 1},
        {"code": "PL", "domain": "Air", "events": 1},
        {"code": "PL", "domain": "Cyber", "events": 1},
    ]


def test_split_by_scope_separates_the_list_and_applies_the_filter():
    in_country = pd.DataFrame({"value": ["DE", "US", "UA", "FR", "US"]})
    on_list, outside = split_by_scope(in_country)
    assert on_list["value"].tolist() == ["DE", "FR"]
    assert outside["value"].tolist() == ["US", "UA", "US"]
    on_list, outside = split_by_scope(in_country, ["US", "DE"])
    assert on_list["value"].tolist() == ["DE"]
    assert outside["value"].tolist() == ["US", "US"]


def fixture_rows_and_lines(**filters):
    fixtures = [read_csv(DATA_DIR / f"{name}.csv") for name in OPEN_SOURCES]
    events = pd.concat(fixtures, ignore_index=True)
    events["date"] = pd.to_datetime(events["date"])
    events = with_code_lists(with_clusters(events))
    events["domain_label"] = events["domain"].str.capitalize()
    published = published_sources(events, list(SOURCES))
    scope = scope_rows(events, sources=published, order=published)
    passing = passing_rows(
        scope,
        domains=DOMAINS,
        categories=CATEGORIES,
        statuses=["confirmed", "unconfirmed"],
        attributions=ATTRIBUTIONS,
        **filters,
    )
    names = SOURCE_NAMES
    return passing, incident_lines(scope, passing, fields=[], names=names)


def segments(bars):
    return {
        (row.code, row.domain): (row.solid, row.hatched)
        for row in bars.counts.itertuples()
    }


def test_country_only_counts_solid_and_hatched_parts_by_country_and_domain():
    rows, lines = fixture_rows_and_lines()

    bars = country_only(rows, lines)
    found = segments(bars)

    assert {code for code, _ in found}.isdisjoint({"US", "UA"})
    assert len({code for code, _ in found}) == 19
    assert found[("DE", "Information")] == (0, 3)
    assert found[("AT", "Information")] == (0, 1)
    assert found[("EE", "Information")] == (1, 0)
    assert found[("BG", "Sabotage")] == (1, 0)
    assert found[("BG", "Air")] == (0, 1)
    assert bars.counts[["solid", "hatched"]].to_numpy().sum() == 24
    assert bars.several == 4
    assert sorted(bars.outside["value"]) == ["UA", "US"]


def test_country_only_with_a_countries_filter_keeps_the_selected_states():
    rows, lines = fixture_rows_and_lines(countries=["DE"])
    germany = country_only(rows, lines, ["DE"])
    rows, lines = fixture_rows_and_lines(countries=["US"])
    states = country_only(rows, lines, ["US"])

    assert segments(germany) == {("DE", "Information"): (0, 3)}
    assert germany.several == 3
    assert states.counts.empty
    assert states.several == 0
    assert list(states.outside["value"]) == ["US"]


def test_country_only_gives_a_state_only_the_domains_of_the_rows_that_name_it():
    rows = pd.DataFrame(
        {
            "cluster_id": ["a", "a", "a", "b", "b", "c"],
            "country_codes": [["MT"], ["IE"], ["IE"], ["DE"], ["DE"], ["FR"]],
            "domain_label": ["Air", "Cyber", "Cyber", "Air", "Air", None],
            "line_date": pd.Timestamp("2026-01-01"),
            "line_precision": "day",
        }
    )
    lines = pd.DataFrame(
        {
            "cluster_id": ["a", "b", "c"],
            "lat": [None] * 3,
            "lon": [None] * 3,
            "has_country": [True] * 3,
        }
    )

    bars = country_only(rows, lines)

    assert segments(bars) == {
        ("MT", "Air"): (0, 1),
        ("IE", "Cyber"): (0, 1),
        ("DE", "Air"): (1, 0),
    }
    assert bars.several == 1


def test_no_point_counts_an_incident_with_two_domains_once_and_leaves_out_one_with_a_point():
    rows = pd.DataFrame(
        {
            "cluster_id": ["a", "a", "b", "p"],
            "country_codes": [["IE"], ["IE"], ["IE"], ["IE"]],
            "domain_label": ["Air", "Cyber", "Air", "Air"],
            "line_date": pd.Timestamp("2026-01-01"),
            "line_precision": "day",
        }
    )
    lines = pd.DataFrame(
        {
            "cluster_id": ["a", "b", "p"],
            "lat": [None, None, 53.3],
            "lon": [None, None, -6.2],
            "has_country": [True] * 3,
        }
    )

    bars = country_only(rows, lines)

    assert bars.no_point[["code", "events"]].to_dict("records") == [
        {"code": "IE", "events": 2}
    ]
    assert country_bars(bars.counts)["total"].iloc[0] == 3


def test_the_all_incidents_column_is_the_count_of_the_country_on_the_sample_data():
    rows, lines = fixture_rows_and_lines()
    bars = country_only(rows, lines)
    in_list, _ = split_by_scope(memberships(rows, "country_codes"))
    by_country = count_by_country(in_list)

    table = bars_table(country_bars(bars.counts), ["Air"], by_country)

    expected = by_country.set_index("country")["events"]
    column = table.set_index("Country")["All incidents of the country"]
    assert len(column) == 19
    assert column.to_dict() == expected.reindex(column.index).to_dict()
    no_point = with_no_point(by_country, bars).set_index("code")["no_point"]
    assert (no_point <= by_country.set_index("code")["events"]).all()


@pytest.mark.parametrize(
    ("events", "no_point", "text"),
    [
        (247, 199, "Germany<br>247 incidents, 199 with no point on the map"),
        (1, 1, "Germany<br>1 incident, 1 with no point on the map"),
        (12, 0, "Germany<br>12 incidents, 0 with no point on the map"),
    ],
)
def test_the_country_hover_gives_both_counts_also_a_count_of_one_or_zero(
    events, no_point, text
):
    assert country_hover("Germany", events, no_point) == text


def test_with_no_point_gives_zero_to_a_country_without_such_an_incident():
    by_country = pd.DataFrame({"code": ["DE", "FR"], "events": [5, 3]})
    bars = country_only_of(grid_counts())
    bars = CountryOnly(
        counts=bars.counts,
        outside=bars.outside,
        several=0,
        no_point=pd.DataFrame({"code": ["DE"], "events": [2]}),
    )

    assert with_no_point(by_country, bars)["no_point"].tolist() == [2, 0]


def grid_counts(*lines):
    return pd.DataFrame(lines, columns=["code", "domain", "solid", "hatched"])


def country_only_of(counts):
    return CountryOnly(
        counts=counts,
        outside=pd.DataFrame(columns=["cluster_id", "value"]),
        several=0,
        no_point=pd.DataFrame({"code": [], "events": []}),
    )


def test_the_bars_come_with_the_largest_total_first_and_ties_in_name_order():
    counts = grid_counts(
        ("FR", "Air", 1, 0),
        ("DE", "Air", 1, 0),
        ("DE", "Cyber", 0, 1),
        ("AT", "Air", 1, 0),
    )

    bars = country_bars(counts)

    assert list(bars.drop_duplicates("code")["country"]) == [
        "Germany",
        "Austria",
        "France",
    ]
    assert bars[["code", "count", "total"]].values.tolist() == [
        ["DE", 1, 2],
        ["DE", 1, 2],
        ["AT", 1, 1],
        ["FR", 1, 1],
    ]


@pytest.mark.parametrize(
    ("limit", "kept"),
    [
        pytest.param(None, ["DE", "AT", "FR"], id="no-limit"),
        pytest.param(3, ["DE", "AT", "FR"], id="limit-equal-to-the-countries"),
        pytest.param(2, ["DE", "AT"], id="the-cut-falls-on-a-tie-of-the-name-order"),
    ],
)
def test_the_limit_keeps_the_countries_with_the_most_incidents(limit, kept):
    counts = grid_counts(("FR", "Air", 1, 0), ("DE", "Air", 3, 1), ("AT", "Air", 0, 1))

    bars = country_bars(counts, limit)

    assert list(bars["code"]) == kept


def test_a_domain_count_is_the_solid_plus_the_hatched_count_and_a_missing_one_is_empty():
    counts = grid_counts(
        ("DE", "Information", 1, 2),
        ("DE", "Air", 1000, 234),
        ("FR", "Information", 0, 1),
    )

    by_country = pd.DataFrame({"code": ["FR", "DE", "PL"], "events": [4, 1300, 9]})

    table = bars_table(
        country_bars(counts), ["Air", "Cyber", "Information"], by_country
    )

    assert list(table.columns) == [
        "Country",
        "All incidents of the country",
        "No point, all domains",
        "Air",
        "Information",
    ]
    assert table["Country"].tolist() == ["Germany", "France"]
    assert table["All incidents of the country"].tolist() == [1300, 4]
    assert table["No point, all domains"].tolist() == [1237, 1]
    assert table["Air"].tolist()[0] == 1234
    assert table["Air"].isna().tolist() == [False, True]
    assert table["Information"].tolist() == [3, 1]


@pytest.mark.parametrize(
    ("counts", "grid_sentence"),
    [
        (grid_counts(("DE", "Air", 1, 0)), True),
        (grid_counts(), False),
    ],
    ids=["bars-shown", "no-bars"],
)
def test_the_bars_caption_explains_the_table_only_when_the_bars_show(
    counts, grid_sentence
):
    bars = country_only_of(counts)

    text = country_only_caption(1, bars, [])

    assert ("the table under the chart gives every count" in text) is grid_sentence
    assert ("linear scale" in text) is grid_sentence
    assert ("all the incidents of each country" in text) is grid_sentence
    assert "hatched key" not in text


def test_the_bars_caption_sums_the_bars_that_the_chart_draws():
    bars = country_only_of(grid_counts(("DE", "Air", 2, 0), ("FR", "Air", 1, 0)))

    assert "The bars add up to 3, more than the 1 incidents." in country_only_caption(
        1, bars, []
    )
    assert "The bars add up to 2, more than the 1 incidents." in country_only_caption(
        1, bars, [], limit=1
    )


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        (
            {"with_bars": True},
            "1 incident: 0 at a place, 1 in a country only (bars), 0 at sea only",
        ),
        (
            {"with_bars": False},
            "1 incident: 0 at a place, 1 in a country only, 0 at sea only",
        ),
    ],
    ids=["bars", "none"],
)
def test_the_split_line_puts_the_pointer_only_where_the_country_part_shows(
    options, expected
):
    split = where_split_of(total=1, located=0, countries_only=1, no_country=0)

    assert split_line(split, **options) == expected


FILTER_VALUES = {
    "days": None,
    "sources": ["eodi", "leiden"],
    "domains": ["air", "espionage"],
    "categories": ["reconnaissance", "airspace_violation"],
    "statuses": ["confirmed", "unconfirmed"],
    "attributions": ["assessed", "official"],
    "actors": ["RU", "BY"],
    "countries": ["SE", "BE"],
}


@pytest.mark.parametrize(
    ("changes", "same"),
    [
        ({}, True),
        ({"sources": ["leiden", "eodi"], "countries": ["BE", "SE"]}, True),
        ({"days": 30}, False),
        ({"actors": []}, False),
        ({"actors": ["BY", "RU", "SE"]}, False),
    ],
    ids=["same values", "other order", "other period", "empty", "more"],
)
def test_one_filter_state_gives_one_key(changes, same):
    first = Filters.of(**FILTER_VALUES)
    second = Filters.of(**FILTER_VALUES | changes)
    assert (first == second) == same
    assert (hash(first) == hash(second)) == same


TODAY = pd.Timestamp("2026-12-02")
STOP_ROWS = {
    "day-in-period": [("eurepoc", "2026-06-15", "day", "cyber")],
    "before-period": [("eurepoc", "2024-12-17", "day", "cyber")],
    "month": [("leiden", "2025-12-01", "month", "air")],
    "year-over-day": [
        ("eurepoc", "2024-12-17", "day", "cyber"),
        ("eurepoc", "2024-01-01", "year", "cyber"),
    ],
    "year": [("eurepoc", "2024-01-01", "year", "cyber")],
    "day-and-year-end-together": [
        ("eurepoc", "2024-12-31", "day", "cyber"),
        ("eurepoc", "2024-01-01", "year", "cyber"),
    ],
    "last-day-is-today": [("eurepoc", "2026-12-02", "day", "cyber")],
    "first-day-of-period": [("eurepoc", "2026-11-03", "day", "cyber")],
    "day-before-period": [("eurepoc", "2026-11-02", "day", "cyber")],
    "live": [("eodi", "2026-11-30", "day", "air")],
    "delayed": [("cedb", "2026-10-30", "day", "cyber")],
}


STOP_REASONS = {"leiden": "Frozen.", "eurepoc": "Frozen.", "cedb": "Late.", "eodi": ""}


@pytest.mark.parametrize(
    ("rows", "sources", "domains", "expected", "days"),
    [
        pytest.param(
            "delayed",
            ["cedb"],
            ["cyber"],
            [("cedb", "2026-10-30", "day", True)],
            365,
            id="live-source-with-a-gap-reason-gets-a-stop",
        ),
        pytest.param(
            "day-in-period",
            ["eurepoc"],
            ["cyber"],
            [("eurepoc", "2026-06-15", "day", True)],
            365,
            id="last-day-inside-the-period-gets-a-mark",
        ),
        pytest.param(
            "before-period",
            ["eurepoc"],
            ["cyber"],
            [("eurepoc", "2024-12-17", "day", False)],
            365,
            id="last-day-before-the-period-gets-no-mark",
        ),
        pytest.param(
            "before-period",
            ["eodi"],
            ["cyber"],
            [],
            365,
            id="source-left-out-by-the-source-filter",
        ),
        pytest.param(
            "before-period",
            ["eurepoc"],
            ["air"],
            [],
            365,
            id="source-with-no-event-passing-the-domain-filter",
        ),
        pytest.param(
            "month",
            ["leiden"],
            ["air"],
            [("leiden", "2025-12-31", "month", True)],
            365,
            id="month-date-covers-the-whole-month",
        ),
        pytest.param(
            "live",
            ["eodi"],
            ["air"],
            [],
            365,
            id="live-source-is-not-concerned",
        ),
        pytest.param(
            "year-over-day",
            ["eurepoc"],
            ["cyber"],
            [("eurepoc", "2024-12-31", "year", False)],
            365,
            id="year-date-covers-more-than-a-day-of-the-same-year",
        ),
        pytest.param(
            "year",
            ["eurepoc"],
            ["cyber"],
            [("eurepoc", "2024-12-31", "year", False)],
            365,
            id="year-date-covers-the-whole-year",
        ),
        pytest.param(
            "day-and-year-end-together",
            ["eurepoc"],
            ["cyber"],
            [("eurepoc", "2024-12-31", "year", False)],
            365,
            id="widest-precision-wins-a-tie-on-the-last-day",
        ),
        pytest.param(
            "last-day-is-today",
            ["eurepoc"],
            ["cyber"],
            [],
            365,
            id="last-day-equal-to-today-gives-no-stop",
        ),
        pytest.param(
            "before-period",
            ["eurepoc"],
            ["cyber"],
            [("eurepoc", "2024-12-17", "day", True)],
            None,
            id="all-time-shows-a-last-day-before-any-period",
        ),
        pytest.param(
            "first-day-of-period",
            ["eurepoc"],
            ["cyber"],
            [("eurepoc", "2026-11-03", "day", True)],
            30,
            id="last-day-on-the-first-day-of-the-period-is-shown",
        ),
        pytest.param(
            "day-before-period",
            ["eurepoc"],
            ["cyber"],
            [("eurepoc", "2026-11-02", "day", False)],
            30,
            id="last-day-the-day-before-the-period-is-not-shown",
        ),
    ],
)
def test_source_stops(rows, sources, domains, expected, days):
    table = pd.DataFrame(
        STOP_ROWS[rows], columns=["source", "date", "date_precision", "domain"]
    )
    table["date"] = pd.to_datetime(table["date"])
    passing = table[table["source"].isin(sources) & table["domain"].isin(domains)]
    stops = source_stops(table, passing, reasons=STOP_REASONS, today=TODAY, days=days)
    assert [
        (s.source, s.last_day.strftime("%Y-%m-%d"), s.covers, s.shown) for s in stops
    ] == expected
    assert all(s.reason == STOP_REASONS[s.source] for s in stops)


@pytest.mark.parametrize(
    ("weekly", "expected"),
    [
        pytest.param(False, "2023-08-16 12:00", id="monthly-bins"),
        pytest.param(True, "2023-08-31 12:00", id="weekly-bins"),
    ],
)
def test_the_stop_mark_sits_in_the_middle_of_the_bin_of_the_last_day(weekly, expected):
    mark = stop_mark(pd.Timestamp("2023-08-31"), weekly)

    assert mark == pd.Timestamp(expected)


def timeline_rows(rows, **filters):
    """The memberships of the timeline for rows of (id, source, date, precision, cluster)."""
    table = frame(
        [
            (
                event_id,
                source,
                date,
                "air" if source == "eodi" else "espionage",
                "drone_overflight",
                "confirmed",
                "none",
                "",
                "DE",
                cluster,
            )
            for event_id, source, date, _, cluster in rows
        ]
    )
    table["date_precision"] = [precision for _, _, _, precision, _ in rows]
    return memberships(listed(table, **filters), "domain")


@pytest.mark.parametrize(
    ("rows", "filters", "weekly", "drawn"),
    [
        pytest.param(
            [("a", "eodi", "2022-01-01", "year", "a")],
            {},
            False,
            False,
            id="year-month",
        ),
        pytest.param(
            [("a", "eodi", "2022-03-01", "month", "a")],
            {},
            False,
            True,
            id="month-month",
        ),
        pytest.param(
            [("a", "eodi", "2022-03-01", "month", "a")],
            {},
            True,
            False,
            id="month-week",
        ),
        pytest.param(
            [("a", "eodi", "2022-01-01", "year", "a")], {}, True, False, id="year-week"
        ),
        pytest.param(
            [("a", "eodi", "2022-03-05", "day", "a")], {}, False, True, id="day-month"
        ),
        pytest.param(
            [("a", "eodi", "2022-03-05", "day", "a")], {}, True, True, id="day-week"
        ),
        pytest.param(
            [("a", "eodi", "2022-03-05", "approximate", "a")],
            {},
            False,
            True,
            id="approximate-month",
        ),
        pytest.param(
            [("a", "eodi", "2022-03-05", "approximate", "a")],
            {},
            True,
            True,
            id="approximate-week",
        ),
        pytest.param(
            [
                ("a", "eodi", "2022-01-01", "year", "a"),
                ("b", "leiden", "2022-03-05", "day", "a"),
            ],
            {},
            False,
            False,
            id="the-first-row-decides-year",
        ),
        pytest.param(
            [
                ("a", "eodi", "2022-03-05", "day", "a"),
                ("b", "leiden", "2022-01-01", "year", "a"),
            ],
            {"domains": ["espionage"]},
            False,
            True,
            id="the-line-row-decides-when-another-row-passes",
        ),
        pytest.param(
            [("a", "eodi", "2021-12-31", "day", "a")],
            {},
            False,
            False,
            id="a-day-before-the-scope",
        ),
        pytest.param(
            [("a", "eodi", "2022-01-01", "day", "a")],
            {},
            False,
            True,
            id="the-first-day-of-the-scope",
        ),
    ],
)
def test_the_timeline_leaves_out_a_date_coarser_than_the_bin_or_before_the_scope(
    rows, filters, weekly, drawn
):
    found = timeline_rows(rows, **filters)

    kept, left_out = split_timeline(found, weekly)

    assert (kept["cluster_id"].nunique(), left_out["cluster_id"].nunique()) == (
        (1, 0) if drawn else (0, 1)
    )


def left_out_of(dates, precisions, weekly):
    rows = [
        (f"e{n}", "eodi", date, precision, f"e{n}")
        for n, (date, precision) in enumerate(zip(dates, precisions, strict=True))
    ]
    return split_timeline(timeline_rows(rows), weekly)[1]


@pytest.mark.parametrize(
    ("dates", "precisions", "weekly", "present", "absent"),
    [
        pytest.param(
            ["2022-01-01", "2022-01-01", "2023-01-01"],
            ["year"] * 3,
            False,
            ["3 incidents", "2022: 2, 2023: 1", "year only", "monthly", "still count"],
            ["month only"],
            id="years-with-monthly-bins",
        ),
        pytest.param(
            ["2022-03-01"],
            ["month"],
            True,
            ["1 incident ", "2022: 1", "month only", "weekly", "still count"],
            ["year only"],
            id="months-with-weekly-bins",
        ),
        pytest.param(
            ["2022-03-01", "2022-01-01"],
            ["month", "year"],
            True,
            ["2 incidents", "the month or the year only", "weekly"],
            [],
            id="months-and-years-with-weekly-bins",
        ),
        pytest.param(
            ["2017-06-09", "2021-05-01"],
            ["day", "month"],
            False,
            ["2 incidents", "2017: 1, 2021: 1", "before 1 January 2022", "still count"],
            ["year only", "month only"],
            id="two-incidents-before-the-scope",
        ),
        pytest.param(
            ["2021-05-01", "2022-01-01"],
            ["month", "year"],
            False,
            ["before 1 January 2022", "year only", "2021: 1", "2022: 1"],
            [],
            id="a-year-only-date-and-a-date-before-the-scope",
        ),
        pytest.param([], [], False, [], ["incident", "bars"], id="none"),
    ],
)
def test_the_note_gives_the_figures_and_the_reason(
    dates, precisions, weekly, present, absent
):
    note = left_out_note(left_out_of(dates, precisions, weekly), weekly)

    assert all(text in note for text in present)
    assert not any(text in note for text in absent)
    assert note.count("still count") == bool(dates)


@pytest.mark.parametrize(
    ("countries_help", "delayed", "official", "key", "present", "absent"),
    [
        pytest.param(
            "Outside: Ukraine (1).",
            [],
            {},
            "Countries",
            ["Outside: Ukraine (1)."],
            [],
            id="countries-outside-the-selection",
        ),
        pytest.param(
            "",
            ["EuRepoC"],
            {},
            "Last 30 days",
            ["Leaves out EuRepoC"],
            [],
            id="delayed-source",
        ),
        pytest.param(
            "",
            [],
            {},
            "Last 30 days",
            ["30 days before"],
            ["Leaves out"],
            id="no-delayed-source",
        ),
        pytest.param(
            "",
            [],
            {},
            "Officially attributed",
            ["No incident of this selection"],
            ["by state"],
            id="no-official-attribution",
        ),
        pytest.param(
            "",
            [],
            {"RU": 1200},
            "Officially attributed",
            ["Russian Federation 1,200", "1,200 of 4,800 incidents"],
            ["No incident of this selection"],
            id="official-by-state",
        ),
    ],
)
def test_tile_helps_follow_the_selection(
    countries_help, delayed, official, key, present, absent
):
    helps = tile_helps(countries_help, delayed, official, sum(official.values()), 4800)

    assert all(text in helps[key] for text in present)
    assert not any(text in helps[key] for text in absent)


@pytest.mark.parametrize(
    ("weekly", "title"),
    [(True, "Incidents per week"), (False, "Incidents per month")],
)
def test_the_timeline_title_follows_the_size_of_the_bins(weekly, title):
    assert timeline_title(weekly) == title


def test_the_tile_helps_come_in_the_order_of_the_headline_figures():
    assert list(tile_helps("", [], {})) == [
        "Incidents",
        "Last 30 days",
        "Countries",
        "Officially attributed",
    ]


@pytest.mark.parametrize(
    ("stops", "left_out", "labels", "stop_sentence"),
    [
        pytest.param(
            ["A stops."],
            "",
            ["How to read the counts", "Where each source stops"],
            True,
            id="stops-with-no-left-out-text",
        ),
        pytest.param(
            [],
            "Left out.",
            ["How to read the counts"],
            False,
            id="left-out-text-with-no-stops",
        ),
    ],
)
def test_the_timeline_warning_and_blocks_follow_the_stops(
    stops, left_out, labels, stop_sentence
):
    notes = timeline_notes(stops, left_out)

    assert notes.visible.startswith("Counts follow source coverage")
    assert ("does not mean fewer incidents" in notes.visible) is stop_sentence
    assert [label for label, _ in notes.blocks] == labels
    reading = dict(notes.blocks)["How to read the counts"]
    assert (reading[-1] == "Left out.") is bool(left_out)
    assert len(reading) == 1 + bool(left_out)
    assert dict(notes.blocks).get("Where each source stops", ()) == tuple(stops)


def test_the_map_blocks_hold_the_details_and_no_warning():
    plain = map_notes(["A", "B"], [])
    shared = map_notes(["A"], ["C"])

    assert plain.visible == ""
    assert [label for label, _ in plain.blocks] == [
        "Markers and legend",
        "Sources with and without coordinates",
    ]
    assert len(dict(plain.blocks)["Markers and legend"]) == 3
    assert dict(plain.blocks)["Sources with and without coordinates"] == (
        "Sources with coordinates: A, B.",
    )
    assert dict(shared.blocks)["Markers and legend"][0].startswith(
        "Each incident is one point."
    )
    assert dict(shared.blocks)["Sources with and without coordinates"][1] == (
        "Sources with no coordinates: C."
    )


@pytest.mark.parametrize(
    ("precisions", "days", "named"),
    [
        pytest.param(
            [("leiden", "month"), ("eodi", "day")],
            365,
            ["Leiden"],
            id="a-month-line-names-its-source-and-no-other",
        ),
        pytest.param(
            [("leiden", "year"), ("eodi", "day")],
            365,
            ["Leiden"],
            id="a-year-line-alone-names-its-source",
        ),
        pytest.param(
            [("eodi", "month"), ("leiden", "day")],
            365,
            ["EODI"],
            id="follows-date-precision-not-the-source",
        ),
        pytest.param(
            [("leiden", "day"), ("eodi", "approximate")],
            365,
            [],
            id="no-month-or-year-line-gives-no-note",
        ),
        pytest.param(
            [("leiden", "month"), ("eodi", "month")],
            None,
            [],
            id="all-time-gives-no-note",
        ),
    ],
)
def test_month_note(precisions, days, named):
    lines = pd.DataFrame(precisions, columns=["line_source", "date_precision"])

    note = month_note(lines, days, NAMES)

    assert re.findall(r"month or year only \(([^)]*)\)", note) == named


@pytest.mark.parametrize(
    ("covers", "last_day", "when"),
    [
        pytest.param("day", "2026-09-26", "26 September 2026", id="day"),
        pytest.param("day", "2026-09-05", "5 September 2026", id="day-one-digit"),
        pytest.param("month", "2023-08-31", "August 2023", id="month"),
        pytest.param("year", "2023-12-31", "2023", id="year"),
    ],
)
def test_stop_text_names_the_last_covered_day_and_the_reason(covers, last_day, when):
    stop = SourceStop("leiden", pd.Timestamp(last_day), covers, True, "Frozen.")

    text = stop_text(stop, "Leiden")

    assert text.startswith(f"Leiden covers events up to {when}. Frozen. ")
    assert "does not mean fewer incidents" in text


def test_stop_text_puts_the_gap_reason_of_the_registry_in_the_language_of_the_session(
    marked_french_catalogue, language
):
    language("fr")
    stop = SourceStop(
        "leiden",
        pd.Timestamp("2023-08-31"),
        "month",
        True,
        SOURCES["leiden"].gap_reason,
    )

    text = stop_text(stop, "Leiden")

    assert "[fr] The dataset covers 2022 to 2025. After" in text


def test_the_sources_table_texts_follow_the_language_of_the_session(
    marked_french_catalogue, language
):
    language("fr")
    events = pd.DataFrame(
        {
            "source": ["cedb"],
            "date": pd.to_datetime(["2026-02-01"]),
            "date_precision": "day",
        }
    )

    table = sources_table(events, None, ["cedb"], {}, SOURCES, SOURCE_NAMES)

    assert table["Update"].tolist() == ["[fr] Monthly refresh"]
    assert table["Licence"].tolist() == [
        "[fr] Non-commercial use, by written permission of 2 December 2026"
    ]


@pytest.mark.parametrize(
    ("precision", "expected"),
    [
        pytest.param("day", "2025-03-04", id="day"),
        pytest.param("approximate", "2025-03-04~", id="approximate"),
        pytest.param("month", "2025-03", id="month"),
        pytest.param("year", "2025", id="year"),
    ],
)
def test_a_date_shows_at_its_precision(precision, expected):
    assert date_text(pd.Timestamp("2025-03-04"), precision) == expected


def test_a_missing_date_gives_an_empty_text_whatever_the_precision():
    assert date_text(pd.NaT, "month") == ""


def test_the_texts_of_dates_of_every_precision_sort_by_text_in_the_order_of_the_dates():
    dates = pd.to_datetime(["2025-03-04", "2025-03-04", "2025-03-01", "2025-01-01"])
    precisions = pd.Series(["approximate", "day", "month", "year"])

    texts = date_texts(pd.Series(dates), precisions)

    assert sorted(texts) == ["2025", "2025-03", "2025-03-04", "2025-03-04~"]


def test_the_date_texts_of_a_column_keep_the_index_and_the_order_of_the_dates():
    dates = pd.Series(pd.to_datetime(["2025-03-01", pd.NaT]), index=[7, 3])

    texts = date_texts(dates, pd.Series(["year", "day"], index=[7, 3]))

    assert texts.to_dict() == {7: "2025", 3: ""}


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param(
            [("2022-01-01", "month"), ("2022-01-01", "day"), ("2023-05-02", "day")],
            ("2022-01-01", "2023-05-02"),
            id="a-day-and-a-month-row-at-the-first-date-give-the-day",
        ),
        pytest.param(
            [("2022-01-01", "day"), ("2023-05-01", "day"), ("2023-05-01", "month")],
            ("2022-01-01", "2023-05"),
            id="a-day-and-a-month-row-at-the-newest-date-give-the-month",
        ),
        pytest.param(
            [("2022-01-01", "month"), ("2022-01-01", "year"), ("2023-01-01", "year")],
            ("2022-01", "2023"),
            id="a-year-row-is-coarser-than-a-month-row",
        ),
        pytest.param(
            [("2022-01-01", "approximate"), ("2022-01-01", "year")],
            ("2022-01-01~", "2022"),
            id="an-approximate-row-is-finer-than-a-year-row",
        ),
        pytest.param(
            [("2017-06-09", "day"), ("2022-03-01", "month"), ("2023-01-01", "day")],
            ("2022-03", "2023-01-01"),
            id="a-row-before-the-scope-does-not-start-the-span",
        ),
    ],
)
def test_the_first_and_newest_date_of_a_source_show_the_finest_and_the_coarsest_precision(
    rows, expected
):
    own = pd.DataFrame(rows, columns=["date", "date_precision"])
    own["date"] = pd.to_datetime(own["date"])

    assert span_texts(own) == expected


def test_a_source_with_no_row_in_the_quality_table_has_blank_dates():
    events = pd.DataFrame(
        {
            "source": ["eodi"],
            "date": pd.to_datetime(["2026-02-01"]),
            "date_precision": ["day"],
        }
    )
    quality = pd.DataFrame(
        {
            "source": ["leiden"],
            "run_at": ["2026-11-26T03:00:00+00:00"],
            "downloaded_at": ["2026-11-26T02:15:00+00:00"],
            "updated_by_source": ["2026-11-20"],
        }
    )

    table = sources_table(events, quality, ["eodi"], {}, SOURCES, SOURCE_NAMES)

    assert table.loc[0, ["Downloaded", "Updated by source"]].tolist() == ["", ""]


def test_the_sources_table_keeps_the_days_of_the_coverage_chart_beside_the_texts():
    events = pd.DataFrame(
        {
            "source": ["leiden", "leiden"],
            "date": pd.to_datetime(["2022-01-01", "2023-05-01"]),
            "date_precision": ["month", "month"],
        }
    )

    table = sources_table(events, None, ["leiden"], {}, SOURCES, SOURCE_NAMES)

    assert table.loc[0, ["From", "To"]].tolist() == [date(2022, 1, 1), date(2023, 5, 1)]
    assert table.loc[0, ["From text", "To text"]].tolist() == ["2022-01", "2023-05"]
    bars, _ = coverage_bars(table)
    assert bars.loc[0, ["From", "To"]].tolist() == [date(2022, 1, 1), date(2023, 5, 1)]


def test_the_outside_note_with_a_filter_and_a_counted_state_of_the_list_says_also():
    outside = pd.DataFrame({"value": ["US"]})

    note = outside_note(outside, ("DE", "US"), on_list_empty=False)

    assert note.startswith("The incidents also name states outside the list")


def test_the_outside_note_without_a_countries_filter_lists_states_by_count_then_name():
    outside = pd.DataFrame({"value": ["UA", "US", "BR", "US"]})

    note = outside_note(outside, (), on_list_empty=True)

    assert note == (
        "The incidents also name states outside the list, not counted here: "
        "United States (2), Brazil (1), Ukraine (1)."
    )


@pytest.mark.parametrize(
    ("outside", "selected", "expected"),
    [
        pytest.param([], (), "No country named.", id="no state at all"),
        pytest.param(
            ["UA", "UA"],
            (),
            "The incidents also name states outside the list, not counted here: "
            "Ukraine (2).",
            id="states outside the list only",
        ),
    ],
)
def test_the_line_for_no_country_row_says_no_country_named_unless_a_state_outside_the_list_is_named(
    outside, selected, expected
):
    assert no_country_note(pd.DataFrame({"value": outside}), selected) == expected


@pytest.mark.parametrize(
    ("short_name", "title", "expected"),
    [
        pytest.param(
            "EODI",
            "European Observatory of Drone Incidents",
            "EODI — European Observatory of Drone Incidents",
            id="title-without-the-short-name",
        ),
        pytest.param(
            "EuRepoC",
            "EuRepoC, Global Dataset of Cyber Incidents",
            "EuRepoC — Global Dataset of Cyber Incidents",
            id="short-name-then-comma",
        ),
        pytest.param(
            "Stanford",
            "Stanford GNSS interference",
            "Stanford — GNSS interference",
            id="short-name-then-space",
        ),
        pytest.param(
            "Leid",
            "Leiden data",
            "Leid — Leiden data",
            id="first-word-only-begins-with-the-short-name",
        ),
    ],
)
def test_shown_name_puts_the_short_name_first_without_repeating_it(
    short_name, title, expected
):
    assert shown_name(short_name, title) == expected


def test_prepare_events_keeps_an_unknown_actor_code_and_names_no_actor_for_an_empty_cell():
    events = pd.DataFrame(
        {
            "event_id": ["a", "b"],
            "date": ["2026-01-02", "2026-01-03"],
            "end_date": [None, None],
            "domain": ["air", "other"],
            "category": ["drone_overflight", "unclassified"],
            "attribution": ["official", "none"],
            "event_status": ["confirmed", "dismissed"],
            "drone_presence": ["ruled_out", None],
            "attributed_by": [None, "Ministry"],
            "actors": ["RU;ZZ", None],
            "countries": ["PL;XK", ""],
        }
    )

    result = prepare_events(events)

    assert result["actor_names"].tolist() == ["Russian Federation, ZZ", ""]
    assert result["country_names"].tolist() == ["Poland, Kosovo", ""]
    assert result["domain_label"].tolist() == ["Air", "Other"]
    assert result["drone_presence_label"].tolist() == ["Ruled out", ""]
    assert result["attributed_by_label"].tolist() == ["", "Ministry"]


@pytest.mark.parametrize(
    ("where", "expected"),
    [
        ("located", "[fr] 2 incidents at a place"),
        (
            "country",
            "[fr] 2 incidents in a country only (no point on the map)",
        ),
    ],
    ids=["located", "country-only"],
)
def test_a_count_heading_of_each_kind_comes_out_in_the_language_of_the_session(
    marked_french_catalogue, language, where, expected
):
    language("fr")

    assert count_title(2, where) == expected


@pytest.mark.parametrize(
    ("age_days", "last_30", "previous_30"),
    [
        pytest.param(0, 1, 0, id="today-counts-in-the-last-30-days"),
        pytest.param(29, 1, 0, id="29-days-count-in-the-last-30-days"),
        pytest.param(30, 0, 1, id="30-days-count-in-the-30-days-before"),
        pytest.param(59, 0, 1, id="59-days-count-in-the-30-days-before"),
        pytest.param(60, 0, 0, id="60-days-count-in-neither"),
    ],
)
def test_recent_counts_window_limits(age_days, last_30, previous_30):
    today = pd.Timestamp("2026-12-01")
    passing = pd.DataFrame(
        {
            "source": ["eodi"],
            "cluster_id": ["c1"],
            "line_date": [today - pd.Timedelta(days=age_days)],
        }
    )

    assert recent_counts(passing, today) == (last_30, previous_30)


def test_recent_counts_counts_an_incident_of_two_rows_once():
    today = pd.Timestamp("2026-12-01")
    day = today - pd.Timedelta(days=5)
    passing = pd.DataFrame(
        {
            "source": ["eodi", "leiden"],
            "cluster_id": ["c1", "c1"],
            "line_date": [day, day],
        }
    )

    assert recent_counts(passing, today) == (1, 0)


@pytest.mark.parametrize(
    ("precision", "date", "expected"),
    [
        pytest.param("month", "2026-11-01", True, id="month-inside-the-windows"),
        pytest.param("year", "2026-01-01", True, id="year-reaching-the-windows"),
        pytest.param("month", "2026-09-01", False, id="month-ended-before-the-windows"),
        pytest.param(
            "month",
            "2026-10-01",
            True,
            id="month-reaching-only-the-previous-window",
        ),
        pytest.param("day", "2026-11-25", False, id="day-date"),
        pytest.param("approximate", "2026-11-25", False, id="approximate-is-a-day"),
    ],
)
def test_month_dated_in_windows_tells_a_month_or_year_date_that_reaches_the_figure(
    precision, date, expected
):
    today = pd.Timestamp("2026-12-01")
    passing = pd.DataFrame(
        {
            "source": ["eodi"],
            "cluster_id": ["c1"],
            "line_date": [pd.Timestamp(date)],
            "line_precision": [precision],
        }
    )

    assert month_dated_in_windows(passing, today) is expected


def test_last_fetch_is_the_newest_fetch_of_the_newest_rows_or_empty():
    assert last_fetch(quality_runs()) == "2026-11-26 02:30 UTC"
    assert last_fetch(None) == ""
    assert last_fetch(quality_runs().drop(columns="last_fetch_at")) == ""
    assert last_fetch(quality_runs().assign(last_fetch_at=None)) == ""


@pytest.mark.parametrize(
    ("quality", "sources", "expected"),
    [
        pytest.param(
            lambda: quality_runs(),
            5,
            "Last refreshed 2026-11-26 02:30 UTC. Data from 5 sources.",
            id="known-time",
        ),
        pytest.param(
            lambda: None,
            1,
            "Refresh time unknown (no quality table). Data from 1 source.",
            id="no-quality-table",
        ),
        pytest.param(
            lambda: quality_runs().assign(last_fetch_at=None),
            2,
            "Refresh time unknown. Data from 2 sources.",
            id="table-without-a-time",
        ),
    ],
)
def test_the_refresh_line_gives_the_time_or_says_it_is_unknown(
    quality, sources, expected
):
    assert refresh_of(quality(), sources) == expected


@pytest.mark.parametrize(
    ("quality", "expected"),
    [
        pytest.param(
            lambda: quality_runs(),
            "Last refreshed 2026-11-26 02:30 UTC. Data from 2 sources: EODI (drones), Leiden (Russian operations).",
            id="known-time",
        ),
        pytest.param(
            lambda: quality_runs().assign(last_fetch_at=None),
            "Refresh time unknown. Data from 2 sources: EODI (drones), Leiden (Russian operations).",
            id="table-without-a-time",
        ),
        pytest.param(
            lambda: None,
            "Refresh time unknown (no quality table). Data from 2 sources: EODI (drones), Leiden (Russian operations).",
            id="no-quality-table",
        ),
    ],
)
def test_the_refresh_line_with_names_ends_with_the_sources_in_the_order_given_with_what_they_cover(
    quality, expected
):
    names = covered_sources(["eodi", "leiden"])

    assert refresh_of(quality(), 2, names) == expected


def test_a_source_of_events_with_no_covers_text_fails_and_never_gives_an_empty_bracket():
    with pytest.raises(TypeError, match="no covers text"):
        dataclasses.replace(SOURCES["eodi"], covers="")


@pytest.mark.parametrize(
    ("count", "rough", "expected"),
    [
        pytest.param(
            5,
            False,
            "The 5 incidents with the newest dates, newest first, one line for each incident.",
            id="days-only",
        ),
        pytest.param(1, False, "The incident with the newest date.", id="one-day"),
        pytest.param(
            5,
            True,
            "The 5 incidents with the newest dates, newest first, one line for each incident. An incident with a date known to the month or year only shows the month or the year, and stands at the 1st of the month or 1 January in the order.",
            id="month-or-year",
        ),
    ],
)
def test_the_caption_of_the_latest_incidents_explains_the_rough_dates_only_when_one_is_listed(
    count, rough, expected
):
    assert latest_caption(count, rough) == expected


def fixture_events():
    fixtures = [read_csv(DATA_DIR / f"{name}.csv") for name in OPEN_SOURCES]
    return prepare_events(pd.concat(fixtures, ignore_index=True))


def table_filters(**changes):
    values = {
        "days": None,
        "sources": list(OPEN_SOURCES),
        "domains": DOMAINS,
        "categories": CATEGORIES,
        "statuses": ["confirmed", "unconfirmed"],
        "attributions": ATTRIBUTIONS,
        "actors": [],
        "countries": [],
    }
    return Filters.of(**values | changes)


def build_fixture_tables(filters, delayed=(), events=None):
    if events is None:
        events = fixture_events()
    order = published_sources(events, list(SOURCES))
    return order, build_tables(
        events,
        pd.Timestamp("2026-12-01"),
        filters,
        order,
        short_names=SOURCE_NAMES,
        gap_reasons={name: "late" if name in delayed else "" for name in SOURCES},
        kinds={name: source.kind for name, source in SOURCES.items()},
    )


def test_the_tables_keep_one_entry_for_each_source_and_date_precision():
    _, tables = build_fixture_tables(table_filters())

    pairs = tables.month_sources[["line_source", "date_precision"]]
    assert len(pairs) > 1
    assert not pairs.duplicated().any()


def test_the_tables_build_the_lines_of_the_page_once(monkeypatch):
    calls = []
    real = views.incident_lines
    monkeypatch.setattr(
        views, "incident_lines", lambda *a, **k: calls.append(k) or real(*a, **k)
    )

    build_fixture_tables(table_filters())

    assert len(calls) == 1


def test_the_tables_name_the_delayed_and_linked_sources_of_the_selection():
    _, tables = build_fixture_tables(
        table_filters(sources=["leiden"]), delayed=["eodi", "leiden"]
    )

    assert tables.shown.link_sources == ["leiden"]
    assert tables.shown.delayed_names == ["Leiden"]
    assert tables.shown.no_delay_sources == []


def test_the_last_30_days_date_an_incident_by_its_first_row_among_the_sources_with_no_delay():
    events = fixture_events()
    delayed_row = events[events["source"] == "eodi"].iloc[[0]]
    timely_row = events[events["source"] == "leiden"].iloc[[0]]
    twin = pd.concat(
        [
            delayed_row.assign(cluster_id="twin", date=pd.Timestamp("2026-01-10")),
            timely_row.assign(cluster_id="twin", date=pd.Timestamp("2026-11-25")),
        ],
        ignore_index=True,
    )

    _, tables = build_fixture_tables(table_filters(), delayed=["eodi"], events=twin)
    _, incidents_page = build_fixture_tables(
        table_filters(sources=["leiden"], days=30), events=twin
    )

    assert tables.shown.no_delay_sources == ["leiden"]
    assert tables.shown.last_30 == 1
    assert len(incidents_page.shown.lines) == tables.shown.last_30


def test_the_month_note_of_the_last_30_days_counts_only_the_sources_with_no_delay():
    events = fixture_events()
    delayed_row = events[events["source"] == "eodi"].iloc[[0]]
    timely_row = events[events["source"] == "leiden"].iloc[[0]]
    rows = pd.concat(
        [
            delayed_row.assign(
                cluster_id="month",
                date=pd.Timestamp("2026-11-01"),
                date_precision="month",
            ),
            timely_row.assign(
                cluster_id="day",
                date=pd.Timestamp("2026-11-25"),
                date_precision="day",
            ),
        ],
        ignore_index=True,
    )

    _, tables = build_fixture_tables(table_filters(), delayed=["eodi"], events=rows)

    assert tables.shown.no_delay_sources == ["leiden"]
    assert tables.shown.last_30 == 1
    assert tables.shown.last_30_month_dated is False


def test_the_official_count_is_the_incidents_with_an_official_row():
    events = fixture_events()
    official = events[events["attribution"] == "official"]
    twin = official.assign(event_id=official["event_id"] + "-twin")
    events = pd.concat([events, twin], ignore_index=True)

    _, tables = build_fixture_tables(table_filters(), events=events)

    assert (tables.shown.rows["attribution"] == "official").sum() == 2
    assert tables.shown.official_count == 1


def test_the_tables_hold_no_shown_part_when_no_event_passes():
    _, tables = build_fixture_tables(table_filters(statuses=[]))

    assert tables.shown is None


@pytest.mark.parametrize(
    ("lat", "lon", "expected"),
    [
        pytest.param(50.0, 8.0, True, id="both"),
        pytest.param(50.0, None, False, id="latitude-only"),
        pytest.param(None, 8.0, False, id="longitude-only"),
        pytest.param(None, None, False, id="neither"),
    ],
)
def test_a_row_has_a_point_only_with_a_latitude_and_a_longitude(lat, lon, expected):
    rows = pd.DataFrame({"lat": [lat], "lon": [lon]}, dtype="float64")

    assert has_point(rows).tolist() == [expected]


def test_places_group_the_incidents_by_point_and_count_each_domain_of_a_place():
    located = pd.DataFrame(
        {
            "cluster_id": ["a", "b", "c", "d"],
            "lat": [50.0, 50.0, 50.0, 51.0],
            "lon": [8.0, 8.0, 8.0, 9.0],
            "date": pd.to_datetime(
                ["2025-01-01", "2025-03-01", "2025-02-01", "2025-01-05"]
            ),
            "title": ["old", "new", "mid", "alone"],
        }
    )
    in_domain = pd.DataFrame(
        {
            "cluster_id": ["a", "b", "b", "c", "d"],
            "value": ["Air", "Air", "Sabotage", "Sabotage", "Violence"],
        }
    )

    found = places(located, in_domain, ["Air", "Sabotage", "Violence"])

    assert [(p.lat, p.lon, p.count) for p in found] == [(50.0, 8.0, 3), (51.0, 9.0, 1)]
    assert found[0].domain_counts == {"Air": 2, "Sabotage": 2}
    assert list(found[0].incidents["title"]) == ["new", "mid", "old"]
    assert found[1].domain_counts == {"Violence": 1}
    assert sum(p.count for p in found) == len(located)


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("OF L1", {"e1"}),
        ("harbour", {"e1"}),
        ("title of", {"e1", "e2"}),
        ("", {"e1", "e2", "l3", "l4"}),
        ("   ", {"e1", "e2", "l3", "l4"}),
        ("(", {"l3"}),
        ("no such word", set()),
    ],
    ids=[
        "title-of-the-second-source-any-case",
        "place-of-the-second-source",
        "title-of-two-incidents",
        "empty-text",
        "spaces-only",
        "paren-is-plain-text",
        "no-match",
    ],
)
def test_the_search_keeps_the_incidents_with_the_text_in_a_title_or_a_place(
    events, text, found
):
    events.loc[events["event_id"] == "l1", "place"] = "Harbour of Riga"
    events.loc[events["event_id"] == "l3", "title"] = "Drone (large)"
    events.loc[events["event_id"] == "l4", "place"] = None
    events.loc[events["event_id"] == "l4", "title"] = "Port *"
    scope = scope_of(events)

    assert search_incidents(scope, text) == found


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("fancy bear", ["APT28"]),
        ("057(", ["NoName057(16)"]),
        ("   ", ["APT28", "APT29", "NoName057(16)", "Killnet"]),
        ("sofacy fancy", []),
        ("[", []),
        ("killnet", ["Killnet"]),
    ],
    ids=[
        "alias-in-another-case",
        "paren-is-plain-text",
        "spaces-only",
        "text-spanning-two-aliases",
        "bracket-of-an-array-text",
        "name-of-a-group-with-no-alias",
    ],
)
def test_the_group_search_matches_a_name_or_one_alias_alone(text, found):
    groups = pd.DataFrame(
        {
            "group": ["APT28", "APT29", "NoName057(16)", "Killnet"],
            "aliases": [["Sofacy", "FANCY BEAR"], ["Nobelium", "aptitude"], [], []],
        }
    )

    assert list(search_groups(groups, text)["group"]) == found


def test_the_group_search_without_aliases_matches_the_names_only():
    groups = pd.DataFrame({"group": ["APT28", "Killnet"]})

    assert list(search_groups(groups, "fancy")["group"]) == []
    assert list(search_groups(groups, "KILL")["group"]) == ["Killnet"]


def test_the_cc_by_rows_are_the_open_rows_with_the_count_of_open_sources_of_the_loaded_data():
    loaded = pd.DataFrame(
        {
            "event_id": ["a", "b", "c", "d", "e", "f"],
            "source": ["eodi", "cedb", "cedb", "eodi", "leiden", "cedb"],
            "cluster_id": ["a", "a", "c", "d", "d", "d"],
            "n_sources": [2, 2, 1, 3, 3, 3],
        }
    )
    in_scope = loaded[loaded["event_id"] != "e"]

    rows = cc_by_rows(in_scope, loaded, ["eodi", "leiden"])

    assert list(rows["event_id"]) == ["a", "d"]
    assert list(rows["n_sources"]) == [1, 2]
    assert list(rows["cluster_id"]) == ["a", "d"]


def panel_frames():
    """Lines in the order a table shows them, and the rows in scope that they list.

    The incident `b` comes first in the table, and its rows come last in the rows.
    The EODI row of `b` has no end date, no coordinates and no actor name.
    """
    columns = [*PUBLISHED_COLUMNS, *PANEL_WORDS.values()]
    rows = pd.DataFrame(
        [
            {c: f"{c}-a1" for c in columns}
            | {
                "source": "eodi",
                "cluster_id": "a",
                "n_sources": 2,
                "n_records": 2,
                "date": pd.Timestamp("2025-03-01"),
                "end_date": pd.Timestamp("2025-05-01"),
                "date_precision": "month",
                "geo_precision": "exact",
            },
            {c: f"{c}-a2" for c in columns}
            | {
                "source": "leiden",
                "cluster_id": "a",
                "n_sources": 2,
                "n_records": 2,
                "date": pd.Timestamp("2025-03-04"),
                "end_date": pd.Timestamp("2025-03-06"),
                "date_precision": "approximate",
                "geo_precision": "region",
            },
            {c: f"{c}-b1" for c in columns}
            | {
                "source": "eodi",
                "cluster_id": "b",
                "n_sources": 1,
                "n_records": 1,
                "date": pd.Timestamp("2025-10-04"),
                "end_date": pd.NaT,
                "date_precision": "day",
                "geo_precision": "",
                "lat": float("nan"),
                "actor_name": None,
                "is_canonical": True,
            },
        ]
    )
    lines = pd.DataFrame({"cluster_id": ["b", "a"]})
    return lines, rows


def test_the_panel_gives_the_in_scope_rows_of_the_chosen_line():
    lines, rows = panel_frames()

    panel = incident_panel(lines, rows, [1])

    assert [row["source"] for row in panel.rows] == ["eodi", "leiden"]
    assert [row["event_id"] for row in panel.rows] == ["event_id-a1", "event_id-a2"]
    assert all(list(row) == PUBLISHED_COLUMNS for row in panel.rows)
    assert panel.rows[1]["attributed_by"] == "attributed_by-a2"


def test_the_panel_gives_the_words_of_the_table_beside_the_stored_codes():
    lines, rows = panel_frames()

    panel = incident_panel(lines, rows, [1])

    assert panel.words[1] == {
        "domain": "domain_label-a2",
        "category": "category_label-a2",
        "event_status": "status_label-a2",
        "drone_presence": "drone_presence_label-a2",
        "attribution": "attribution_label-a2",
        "countries": "country_names-a2",
        "actors": "actor_names-a2",
        "lat": "lat-a2",
        "lon": "lon-a2",
        "date": "2025-03-04~",
        "end_date": "2025-03-06~",
        "geo_precision": "Region",
        "date_precision": "Approximate",
    }
    assert panel.rows[1]["event_status"] == "event_status-a2"


def test_the_panel_words_give_each_date_at_its_precision_beside_the_stored_days():
    lines, rows = panel_frames()

    month = incident_panel(lines, rows, [1])
    day = incident_panel(lines, rows, [0])

    assert (month.words[0]["date"], month.words[0]["end_date"]) == (
        "2025-03",
        "2025-05",
    )
    assert (month.rows[0]["date"], month.rows[0]["end_date"]) == (
        "2025-03-01",
        "2025-05-01",
    )
    assert (day.words[0]["date"], day.words[0]["end_date"]) == ("2025-10-04", "")


def test_the_panel_of_a_row_shows_a_missing_field_as_an_empty_text_and_a_date_as_a_day():
    lines, rows = panel_frames()

    (row,) = incident_panel(lines, rows, [0]).rows

    assert row["date"] == "2025-10-04"
    assert row["is_canonical"] == "True"
    assert {row[c] for c in ("end_date", "lat", "actor_name")} == {""}


@pytest.mark.parametrize(
    "positions", [[], [2]], ids=["no selection", "position beyond the last line"]
)
def test_the_panel_is_none_without_a_line_to_show(positions):
    lines, rows = panel_frames()

    assert incident_panel(lines, rows, positions) is None


def sources_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Short name": ["A", "B", "C"],
            "From": [date(2022, 1, 1), None, date(2023, 5, 2)],
            "To": [date(2025, 3, 4), None, date(2023, 5, 2)],
        }
    )


def test_coverage_bars_keep_each_dated_source_and_name_each_source_with_no_dates():
    bars, undated = coverage_bars(sources_frame())

    assert bars.to_dict("list") == {
        "Short name": ["A", "C"],
        "From": [date(2022, 1, 1), date(2023, 5, 2)],
        "To": [date(2025, 3, 4), date(2023, 5, 2)],
    }
    assert undated == ["B"]


def quality_runs() -> pd.DataFrame:
    """Two runs of eodi and leiden, an older run of cedb that is not listed."""
    columns = ["run_at", "source", "rows", "rows_added", "rows_removed"]
    rows = [
        (
            "2026-11-25T03:00:00+00:00",
            "eodi",
            10,
            1,
            0,
            "2026-11-20",
            "2026-11-25T02:00:00+00:00",
        ),
        (
            "2026-11-26T03:00:00+00:00",
            "eodi",
            12,
            3,
            1,
            "2026-11-24",
            "2026-11-26T02:00:00+00:00",
        ),
        (
            "2026-11-26T03:00:00+00:00",
            "leiden",
            5,
            0,
            0,
            "2023-08-31",
            "2026-11-26T02:30:00+00:00",
        ),
        (
            "2026-11-25T03:00:00+00:00",
            "leiden",
            4,
            4,
            0,
            "2023-08-30",
            "2026-11-25T02:30:00+00:00",
        ),
        (
            "2026-11-26T03:00:00+00:00",
            "cedb",
            99,
            9,
            9,
            "2026-11-01",
            "2026-11-26T01:00:00+00:00",
        ),
    ]
    return pd.DataFrame(
        rows,
        columns=[*columns, "latest_event_date", "last_fetch_at"],
    )


def test_the_freshness_table_shows_the_newest_row_of_each_listed_source_only():
    table = freshness_table(quality_runs(), ["leiden", "eodi"], SOURCE_NAMES)

    assert table is not None
    assert table.to_dict("records") == [
        {
            "Short name": SOURCES["leiden"].short_name,
            "Rows": 5,
            "Added": 0,
            "Removed": 0,
            "Newest event": "2023-08-31",
            "Last fetch": "2026-11-26 02:30 UTC",
        },
        {
            "Short name": SOURCES["eodi"].short_name,
            "Rows": 12,
            "Added": 3,
            "Removed": 1,
            "Newest event": "2026-11-24",
            "Last fetch": "2026-11-26 02:00 UTC",
        },
    ]


def test_the_freshness_table_is_none_without_the_quality_table_or_a_column():
    assert freshness_table(None, ["eodi"], SOURCE_NAMES) is None
    assert (
        freshness_table(quality_runs().drop(columns="rows"), ["eodi"], SOURCE_NAMES)
        is None
    )


def test_definitions_give_a_meaning_to_each_domain_attribution_and_status():
    fields = definitions_tables()

    assert {field.column: field.table["Code"].tolist() for field in fields} == {
        "domain": DOMAINS,
        "attribution": ATTRIBUTIONS,
        "event_status": EVENT_STATUSES,
    }
    meanings = pd.concat([field.table for field in fields])["Meaning"]
    assert meanings.str.strip().ne("").all()


def test_a_domain_is_defined_by_its_categories_and_a_status_by_its_meaning():
    rows = pd.concat([field.table for field in definitions_tables()]).set_index("Code")

    assert rows.loc["air", "Meaning"] == (
        "Categories: Drone overflight, Airport disruption, Airspace incursion, "
        "Airspace disruption."
    )
    assert rows.loc["dismissed", "Label"] == "Dismissed by the source"
    assert rows.loc["dismissed", "Meaning"] == (
        "The source or an authority denies that the incident happened."
    )


@pytest.mark.parametrize(
    ("day", "weekly", "start"),
    [
        pytest.param("2026-12-16", True, "2026-12-14", id="wednesday-to-its-monday"),
        pytest.param("2026-12-20", True, "2026-12-14", id="sunday-to-its-monday"),
        pytest.param("2026-12-01", False, "2026-12-01", id="first-of-month"),
        pytest.param("2026-12-31", False, "2026-12-01", id="last-of-month"),
        pytest.param("", True, None, id="empty-date"),
    ],
)
def test_the_start_of_the_bin_of_a_date(day, weekly, start):
    expected = None if start is None else pd.Timestamp(start)
    assert bin_start(day, weekly) == expected


def test_the_reading_block_adds_the_lighter_bar_sentence_with_a_date():
    reading = dict(timeline_notes([], "", "2026-12-17").blocks)[
        "How to read the counts"
    ]

    assert reading[-1] == (
        "The lighter last bar counts the incidents up to 2026-12-17, the date of "
        "the data: its period is not over."
    )
    assert len(reading) == 2


@pytest.mark.parametrize(
    ("data_date", "expected"),
    [
        pytest.param("2026-12-17", "2026-12-17", id="a-bar-in-the-bin"),
        pytest.param("2027-02-10", "", id="no-drawn-bar-in-the-bin"),
        pytest.param("", "", id="empty-date"),
    ],
)
def test_the_date_of_the_data_is_given_only_when_a_drawn_bar_is_in_its_bin(
    data_date, expected
):
    dates = pd.Series(pd.to_datetime(["2026-11-03", "2026-12-02"]))

    assert open_bin_date(dates, data_date, False) == expected


@pytest.mark.parametrize(
    ("code", "at_sea", "needle"),
    [
        pytest.param("located", False, "a point on the map", id="located"),
        pytest.param("country", False, "a country and no point", id="country"),
        pytest.param("none", False, "no point on the map and no country", id="none"),
        pytest.param("none", True, "only a sea and no country", id="none at sea"),
    ],
)
def test_each_place_tile_has_its_own_help(code, at_sea, needle):
    assert needle in place_help(code, at_sea)


def test_the_help_of_the_tile_all_incidents_is_the_help_of_the_figure_incidents():
    assert place_help("all", False) == tile_helps("", [], {})["Incidents"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            r":red[x]{i=0} *b* _c_ $5 a\b",
            r"\:red\[x\]\{i\=0\} \*b\* \_c\_ \$5 a\\b",
        ),
        ("Plain text 12 Zürich — été", "Plain text 12 Zürich — été"),
    ],
    ids=["every kind of mark", "kept text"],
)
def test_as_written_escapes_each_ascii_punctuation_mark_and_keeps_other_text(
    text, expected
):
    assert as_written(text) == expected


def test_on_a_french_page_the_bars_and_the_outside_note_break_a_tie_in_french_order(
    language,
):
    language("fr")
    bars = country_bars(grid_counts(("CH", "Air", 1, 0), ("SE", "Air", 1, 0)))
    outside = pd.DataFrame({"value": ["UA", "US", "BR"]})

    assert list(bars["country"]) == ["Suède", "Suisse"]
    assert outside_note(outside, (), on_list_empty=True).endswith(
        "Brésil (1), États-Unis (1), Ukraine (1)."
    )


@pytest.mark.parametrize(
    ("code", "at_sea", "expected"),
    [
        ("located", True, "At a place"),
        ("located", False, "At a place"),
        ("country", True, "In a country only"),
        ("country", False, "In a country only"),
        ("none", True, "At sea only"),
        ("none", False, "With no country"),
    ],
)
def test_the_label_of_a_part_says_at_sea_only_for_none_when_all_are_at_sea(
    code, at_sea, expected
):
    assert where_label(code, at_sea) == expected


def test_each_column_that_the_page_shows_has_a_label_in_views():
    events = pd.DataFrame(
        {
            "source": ["leiden"],
            "date": pd.to_datetime(["2022-01-01"]),
            "date_precision": ["day"],
        }
    )
    sources = sources_table(events, None, ["leiden"], {}, SOURCES, SOURCE_NAMES)
    freshness = freshness_table(quality_runs(), ["leiden"], SOURCE_NAMES)

    assert freshness is not None
    assert set(sources.columns) - {"Key", "From", "To"} == set(SOURCES_LABELS)
    assert list(freshness.columns) == list(FRESHNESS_LABELS)


def test_the_read_of_the_events_parses_the_dates_and_leaves_its_input_unchanged():
    raw = pd.concat(
        [read_csv(DATA_DIR / f"{name}.csv") for name in OPEN_SOURCES],
        ignore_index=True,
    ).drop(columns="drone_presence")
    before = raw.copy()

    events = prepare_events(raw)

    pd.testing.assert_frame_equal(raw, before)
    assert pd.api.types.is_datetime64_any_dtype(events["date"])
    assert pd.api.types.is_datetime64_any_dtype(events["end_date"])
    assert events["drone_presence"].isna().all()


def test_the_csv_of_the_fixture_rows_reads_back_as_the_published_files(tmp_path):
    published = pd.concat(
        [read_csv(DATA_DIR / f"{name}.csv") for name in OPEN_SOURCES],
        ignore_index=True,
    )
    path = tmp_path / "selection.csv"
    path.write_text(views.published_csv(prepare_events(published)))

    back = read_csv(path)

    columns = [name for name in PUBLISHED_COLUMNS if name in published]
    assert list(back.columns) == PUBLISHED_COLUMNS
    assert published["end_date"].isna().any()
    pd.testing.assert_frame_equal(back[columns], published[columns], check_dtype=False)


@pytest.mark.parametrize(
    ("dates", "days", "expected"),
    [
        pytest.param(["2026-11-20", "2026-12-05"], None, "2026-11-20", id="all-time"),
        pytest.param(
            ["2026-01-05", "2026-12-05"], 90, "2026-09-03", id="period-starts-later"
        ),
        pytest.param(
            ["2026-10-20", "2026-12-05"], 90, "2026-10-20", id="data-starts-later"
        ),
        pytest.param([None], None, "", id="no-date"),
        pytest.param(
            ["2017-06-09", "2022-02-03"], None, "2022-02-03", id="before-the-scope"
        ),
    ],
)
def test_the_first_covered_day_is_the_later_of_the_period_start_and_the_first_date(
    dates, days, expected
):
    series = pd.Series(pd.to_datetime(dates))

    assert first_covered_day(series, pd.Timestamp("2026-12-01"), days) == expected


@pytest.mark.parametrize(
    ("first_day", "weekly", "expected"),
    [
        pytest.param("2026-11-03", False, "2026-11-03", id="month-with-a-bar"),
        pytest.param("2026-12-16", True, "2026-12-16", id="week-with-a-bar"),
        pytest.param("2026-11-01", False, "", id="whole-month"),
        pytest.param("2026-12-14", True, "", id="whole-week"),
        pytest.param("2026-10-15", False, "", id="no-bar-in-the-bin"),
        pytest.param("", False, "", id="empty-date"),
    ],
)
def test_the_first_day_is_given_only_when_a_drawn_bar_is_in_a_short_first_bin(
    first_day, weekly, expected
):
    dates = pd.Series(pd.to_datetime(["2026-11-04", "2026-12-15"]))

    assert partial_first_bin_date(dates, first_day, weekly) == expected


def test_a_domain_filter_that_removes_the_first_events_does_not_move_the_first_day():
    _, everything = build_fixture_tables(table_filters())
    _, air_only = build_fixture_tables(table_filters(domains=["air"]))
    _, eodi = build_fixture_tables(table_filters(sources=["eodi"]))

    assert everything.shown.first_day == "2022-01-01"
    assert air_only.shown.first_day == "2022-01-01"
    assert eodi.shown.first_day == "2024-12-23"


def test_the_reading_block_adds_the_lighter_first_bar_sentence_before_the_last_bar_one():
    reading = dict(
        timeline_notes([], "", "2026-12-17", first_bin_date="2026-11-03").blocks
    )["How to read the counts"]

    assert reading[1:] == (
        (
            "The lighter first bar counts the incidents from 2026-11-03, the first "
            "day of the period or of the data."
        ),
        (
            "The lighter last bar counts the incidents up to 2026-12-17, the date of "
            "the data: its period is not over."
        ),
    )


def test_a_period_filter_starts_the_first_covered_day_at_the_first_day_that_it_keeps():
    _, tables = build_fixture_tables(table_filters(days=90, sources=["eodi"]))

    assert tables.shown.first_day == "2026-09-03"
    assert tables.shown.rows["line_date"].min() > pd.Timestamp("2026-09-02")


@pytest.mark.parametrize(
    ("counted", "left_out", "line"),
    [
        pytest.param(["eodi"], ["Leiden"], "EODI only", id="counted-with-left-out"),
        pytest.param(["eodi", "leiden"], [], "", id="none-left-out"),
        pytest.param(
            [],
            ["EODI", "Leiden"],
            "No selected source is counted: each one publishes with a delay or has stopped.",
            id="none-counted",
        ),
    ],
)
def test_the_line_of_the_last_30_days_names_the_counted_sources_only_when_it_leaves_one_out(
    counted, left_out, line
):
    assert last_30_sources(counted, left_out) == line


def test_the_records_table_counts_each_source_by_domain_and_leaves_missing_cells_blank():
    events = pd.DataFrame(
        {
            "source": ["leiden", "leiden", "leiden", "extra", "extra"],
            "domain": ["sabotage", "sabotage", "violence", "cyber", "cyber"],
            "date": pd.to_datetime(["2022-01-01"] * 3 + ["2023-05-01"] * 2),
            "date_precision": ["day"] * 3 + ["month"] * 2,
        }
    )
    registry = {**SOURCES, "extra": SOURCES["cedb"]}
    names = {**SOURCE_NAMES, "extra": "Extra"}
    listed = ["leiden", "extra", "stanford"]
    context = {"stanford": (date(2026, 1, 1), date(2026, 2, 1))}
    table = sources_table(events, None, listed, context, registry, names)

    records = records_table(events, table)

    assert records["Short name"].tolist() == [SOURCE_NAMES["leiden"], "Extra"]
    assert records[["From text", "To text"]].values.tolist() == [
        ["2022-01-01", "2022-01-01"],
        ["2023-05", "2023-05"],
    ]
    assert list(records.columns[3:]) == DOMAINS
    shown = records.set_index("Short name")[DOMAINS].astype(object)
    assert shown.where(shown.notna(), None).values.tolist() == [
        [None, 2, 1, None, None, None, None, None],
        [None, None, None, None, 2, None, None, None],
    ]
    assert records[DOMAINS].sum(axis=1).tolist() == table["Rows"].dropna().tolist()


def test_the_shares_of_a_source_cover_each_value_and_leave_out_a_source_with_no_event():
    events = pd.DataFrame(
        {
            "source": ["leiden", "eodi", "leiden", "leiden", "eodi", "leiden"],
            "date_precision": ["month", "day", "month", "year", "approximate", "month"],
        }
    )

    shares = source_shares(
        events,
        ["eodi", "leiden", "stanford"],
        "date_precision",
        ["day", "approximate", "month", "year"],
    )

    assert shares.to_dict("records") == [
        {
            "Short name": "EODI",
            "day": 0.5,
            "approximate": 0.5,
            "month": 0.0,
            "year": 0.0,
        },
        {
            "Short name": "Leiden",
            "day": 0.0,
            "approximate": 0.0,
            "month": 0.75,
            "year": 0.25,
        },
    ]


def test_the_place_table_counts_each_source_at_each_level_and_leaves_out_one_with_no_event():
    events = pd.DataFrame(
        {
            "source": ["leiden", "eodi", "eodi", "eodi", "leiden", "cedb"],
            "geo_precision": ["sea", "exact", "place", "exact", "country", "region"],
        }
    )

    table = place_precision_table(events, ["eodi", "leiden", "stanford", "cedb"])

    assert list(table.columns) == [
        "Short name",
        "Exact",
        "Place",
        "Country",
        "Sea",
        "Region",
    ]
    assert table.astype(object).where(table.notna(), None).values.tolist() == [
        ["EODI", 2, 1, None, None, None],
        ["Leiden", None, None, 1, 1, None],
        ["CEDB", None, None, None, None, 1],
    ]


def test_a_registry_source_with_no_published_row_is_not_published_unless_it_has_its_own_table():
    events = pd.DataFrame({"source": ["leiden", "leiden"]})

    assert published_sources(events, list(SOURCES)) == ["leiden"]
    assert published_sources(events, list(SOURCES), ["stanford"]) == [
        "leiden",
        "stanford",
    ]


NOTE_KINDS = {"leiden": "static", "eurepoc": "static", "cedb": "live", "eodi": "live"}
NOTE_ORDER = ["eodi", "leiden", "cedb", "eurepoc"]

LEIDEN_ROWS = [
    ("leiden", "2025-12-01", "month", "sabotage"),
    ("leiden", "2025-09-01", "month", "information"),
    ("leiden", "2025-05-01", "month", "violence"),
]
EUREPOC_ROWS = [
    ("eurepoc", "2024-12-17", "day", "cyber"),
    ("eurepoc", "2024-01-01", "year", "cyber"),
]
CEDB_ROWS = [("cedb", "2026-11-30", "day", "cyber")]
EODI_ROWS = [("eodi", "2026-11-30", "day", "air")]


def note_facts(rows, sources=NOTE_ORDER, domains=DOMAINS, today=TODAY):
    """The domain note of the rows: (cyber, cyber only, [(day, covers, domains)])."""
    table = pd.DataFrame(rows, columns=["source", "date", "date_precision", "domain"])
    table["date"] = pd.to_datetime(table["date"])
    passing = table[table["source"].isin(sources) & table["domain"].isin(domains)]
    note = views.domain_note(
        table, passing, order=NOTE_ORDER, kinds=NOTE_KINDS, today=today
    )
    if note is None:
        return None
    return (
        note.cyber,
        note.cyber_only,
        [(e.last_day.strftime("%Y-%m-%d"), e.covers, e.domains) for e in note.ends],
    )


@pytest.mark.parametrize(
    ("rows", "kwargs", "expected"),
    [
        pytest.param(
            LEIDEN_ROWS + EUREPOC_ROWS + CEDB_ROWS + EODI_ROWS,
            {},
            (
                ("cedb", "eurepoc"),
                ("cedb", "eurepoc"),
                [("2025-12-31", "month", ("sabotage", "violence", "information"))],
            ),
            id="cyber-sources-in-source-order-and-live-cyber-source-keeps-cyber-out",
        ),
        pytest.param(
            LEIDEN_ROWS + EUREPOC_ROWS + EODI_ROWS,
            {},
            (
                ("eurepoc",),
                ("eurepoc",),
                [
                    ("2024-12-31", "year", ("cyber",)),
                    ("2025-12-31", "month", ("sabotage", "violence", "information")),
                ],
            ),
            id="no-live-cyber-source-puts-cyber-in-its-own-earlier-group",
        ),
        pytest.param(
            LEIDEN_ROWS + EUREPOC_ROWS + [("eodi", "2026-11-30", "day", "sabotage")],
            {},
            (
                ("eurepoc",),
                ("eurepoc",),
                [
                    ("2024-12-31", "year", ("cyber",)),
                    ("2025-12-31", "month", ("violence", "information")),
                ],
            ),
            id="live-source-with-a-row-in-a-domain-removes-it",
        ),
        pytest.param(
            LEIDEN_ROWS + EUREPOC_ROWS + CEDB_ROWS + EODI_ROWS,
            {"sources": ["eodi"]},
            None,
            id="only-a-live-air-source-gives-no-note",
        ),
        pytest.param(
            LEIDEN_ROWS + EUREPOC_ROWS + CEDB_ROWS + EODI_ROWS,
            {"domains": ["cyber"]},
            (("cedb", "eurepoc"), ("cedb", "eurepoc"), []),
            id="domain-filter-on-cyber-names-no-domain-because-cedb-is-live",
        ),
        pytest.param(
            LEIDEN_ROWS + EUREPOC_ROWS + EODI_ROWS,
            {"sources": ["leiden"]},
            (
                (),
                (),
                [("2025-12-31", "month", ("sabotage", "violence", "information"))],
            ),
            id="source-filter-names-only-domains-of-the-selected-source",
        ),
        pytest.param(
            LEIDEN_ROWS
            + [
                ("leiden", "2025-06-01", "month", "cyber"),
                ("eurepoc", "2026-06-01", "month", "cyber"),
            ],
            {},
            (
                ("leiden", "eurepoc"),
                ("eurepoc",),
                [
                    ("2025-12-31", "month", ("sabotage", "violence", "information")),
                    ("2026-06-30", "month", ("cyber",)),
                ],
            ),
            id="frozen-source-with-a-later-end-moves-the-date-of-its-domain",
        ),
        pytest.param(
            LEIDEN_ROWS + [("leiden", "2025-06-01", "month", "cyber")],
            {"domains": ["cyber"]},
            (("leiden",), (), [("2025-12-31", "month", ("cyber",))]),
            id="filter-does-not-change-what-a-source-records-nor-its-end",
        ),
        pytest.param(
            LEIDEN_ROWS,
            {"today": pd.Timestamp("2025-12-31")},
            None,
            id="end-equal-to-today-names-no-domain",
        ),
    ],
)
def test_the_domain_note_gives_the_sources_of_cyber_and_the_end_of_frozen_domains(
    rows, kwargs, expected
):
    assert note_facts(rows, **kwargs) == expected


def end(day, covers, *domains):
    return DomainEnd(pd.Timestamp(day), covers, domains)


@pytest.mark.parametrize(
    ("note", "expected"),
    [
        pytest.param(
            DomainNote(
                ("eurepoc", "cedb"),
                ("eurepoc", "cedb"),
                (end("2025-12-31", "month", "sabotage", "violence"),),
            ),
            f"Cyber comes from {SOURCE_NAMES['eurepoc']}, {SOURCE_NAMES['cedb']}, "
            "which record only cyber. "
            "After December 2025, no source records these domains: Sabotage, Violence.",
            id="all-cyber-sources-record-only-cyber",
        ),
        pytest.param(
            DomainNote(("eurepoc",), ("eurepoc",), ()),
            f"Cyber comes from {SOURCE_NAMES['eurepoc']}, which records only cyber.",
            id="one-source-and-no-end",
        ),
        pytest.param(
            DomainNote(("leiden", "eurepoc"), ("eurepoc",), ()),
            f"Cyber comes from {SOURCE_NAMES['leiden']}, {SOURCE_NAMES['eurepoc']}. "
            f"{SOURCE_NAMES['eurepoc']} records only cyber.",
            id="only-some-cyber-sources-record-only-cyber",
        ),
        pytest.param(
            DomainNote(
                (),
                (),
                (end("2024-12-31", "year", "cyber"), end("2025-08-17", "day", "other")),
            ),
            "After 2024, no source records this domain: Cyber. "
            "After 17 August 2025, no source records this domain: Other.",
            id="no-cyber-source-and-two-groups-in-date-order",
        ),
    ],
)
def test_the_domain_note_text_states_each_fact_only_when_it_has_content(note, expected):
    assert domain_note_text(note) == expected


def test_an_incident_before_the_scope_is_listed_and_counted_but_not_drawn_and_does_not_start_the_first_day():
    events = fixture_events()
    row = events.index[0]
    early = pd.Timestamp("2017-06-09")
    events.loc[row, ["date", "date_precision"]] = [early, "day"]
    _, tables = build_fixture_tables(table_filters(), events=events)

    shown = tables.shown
    in_lines = shown.lines[shown.lines["date"] == early]
    left_out = shown.left_out[shown.left_out["line_date"] == early]
    assert len(in_lines) == 1
    assert len(left_out) >= 1
    assert (shown.timeline["line_date"] >= pd.Timestamp("2022-01-01")).all()
    assert shown.first_day == "2022-01-01"
    assert shown.rows["cluster_id"].nunique() == len(shown.lines)
