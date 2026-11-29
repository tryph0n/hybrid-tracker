"""The rules of tracker.schema.validate on the stored-format samples."""

import re

import pandas as pd
import pytest
from conftest import ROOT, read_all_events

from tracker.schema import (
    CATEGORIES,
    CATEGORY_DOMAINS,
    COLUMNS,
    DOMAINS,
    DRONE_PRESENCES,
    EUROPEAN_STATES,
    make_event_id,
    validate,
    validate_published,
)


@pytest.fixture
def events(sample_data_dir) -> pd.DataFrame:
    return read_all_events()


def test_samples_are_valid(events):
    validate(events)


def reorder_columns(events):
    return events[events.columns[::-1]]


def drop_all_rows(events):
    return events.iloc[0:0]


def set_blank(column, value):
    def change(events):
        events.loc[events.index[0], column] = value
        return events

    return change


def duplicate_id(events):
    events.loc[events.index[1], "event_id"] = events["event_id"].iloc[0]
    return events


def unknown_category(events):
    events.loc[events.index[0], "category"] = "balloon"
    return events


def bad_date(events):
    events.loc[events.index[0], "date"] = "2025-13-01"
    return events


def lat_without_lon(events):
    events.loc[events.index[0], "lon"] = None
    return events


def lat_out_of_range(events):
    events.loc[events.index[0], "lat"] = 91.0
    return events


def lon_out_of_range(events):
    events.loc[events.index[0], "lon"] = 181.0
    return events


def set_countries(value):
    def change(events):
        events.loc[events.index[0], "countries"] = value
        return events

    return change


def set_cells(**cells):
    def change(events):
        for column, value in cells.items():
            events[column] = events[column].astype(object)
            events.loc[events.index[0], column] = value
        return events

    return change


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (reorder_columns, "Unexpected columns"),
        (drop_all_rows, "No events"),
        (set_blank("title", None), "without title"),
        (set_blank("title", ""), "without title"),
        (set_blank("title", "\t"), "without title"),
        (set_blank("url", "  "), "without url"),
        (set_blank("date", ""), "without date"),
        (duplicate_id, "Duplicate event_id"),
        (unknown_category, "Unknown category"),
        (bad_date, "doesn't match format"),
        (lat_without_lon, "both set or both empty"),
        (lat_out_of_range, "lat out of range"),
        (lon_out_of_range, "lon out of range"),
        (set_countries("Germany"), r"Invalid countries values: \['Germany'\]"),
        (set_countries("de"), r"Invalid countries values: \['de'\]"),
        (set_countries("DE,FR"), r"Invalid countries values: \['DE,FR'\]"),
        (set_countries("DE;"), r"Invalid countries values: \['DE;'\]"),
        (
            set_cells(category="arson"),
            r"category not in domain: \[\('arson', 'air'\)\]",
        ),
        (
            set_cells(actors="Russia", attribution="assessed"),
            r"Invalid actors values: \['Russia'\]",
        ),
        (
            set_cells(actors="RU,CN", attribution="assessed"),
            r"Invalid actors values: \['RU,CN'\]",
        ),
        (
            set_cells(actors="", attribution="official"),
            "attribution other than none needs actors",
        ),
        (
            set_cells(actors="RU", attribution="none"),
            "attribution none needs empty actors",
        ),
        (
            set_cells(drone_presence="probable"),
            r"Unknown drone_presence values: \['probable'\]",
        ),
        (set_cells(end_date="2025/01/01"), "doesn't match format"),
        (set_cells(date="2025-02-10", end_date="2025-02-09"), "end_date before date"),
    ],
)
def test_validate_rejects(events, change, message):
    with pytest.raises(ValueError, match=message):
        validate(change(events.copy()))


def test_drone_presence_has_the_four_values_of_eodi():
    assert DRONE_PRESENCES == [
        "confirmed",
        "not_confirmed",
        "not_substantiated",
        "ruled_out",
    ]
    assert "drone_presence" in COLUMNS


@pytest.mark.parametrize("value", [*DRONE_PRESENCES, "", None])
def test_validate_accepts_each_drone_presence_and_an_empty_cell(events, value):
    validate(set_cells(drone_presence=value)(events))


def test_validate_accepts_several_country_codes(events):
    events.loc[events.index[0], "countries"] = "DE;PL"
    validate(events)


def test_validate_accepts_attribution_with_several_actors(events):
    change = set_cells(actors="RU;BY", attribution="claimed")
    events = change(events)
    validate(events)


def test_validate_accepts_a_campaign_end_date(events):
    events = set_cells(end_date=events["date"].iloc[0])(events)
    validate(events)


def test_every_category_has_one_domain_of_the_list():
    assert sorted(CATEGORY_DOMAINS) == sorted(CATEGORIES)
    assert set(CATEGORY_DOMAINS.values()) == set(DOMAINS)


def test_make_event_id_keeps_native_id():
    assert make_event_id("eodi", "EODI-2025-00233") == "eodi:EODI-2025-00233"


def test_make_event_id_normalises_the_key():
    first = make_event_id("leiden", key=("2022", " March ", "Some  event", "Poland"))
    second = make_event_id("leiden", key=("2022", "march", "some event", "POLAND"))
    assert first == second
    assert re.fullmatch(r"leiden:[0-9a-f]{12}", first)


def test_make_event_id_needs_an_id_or_a_key():
    with pytest.raises(ValueError, match="native id or a key"):
        make_event_id("leiden")


def clustered(events):
    return events.assign(cluster_id=events["event_id"], n_sources=1, is_canonical=True)


def without_cluster_id(frame):
    frame["cluster_id"] = frame["cluster_id"].astype(object)
    frame.loc[frame.index[0], "cluster_id"] = None
    return frame


def merge_two_rows_of_one_source(frame):
    first, second = frame.index[:2]
    assert frame.loc[first, "source"] == frame.loc[second, "source"]
    frame.loc[second, "cluster_id"] = frame.loc[first, "event_id"]
    frame.loc[second, "is_canonical"] = False
    frame["n_sources"] = 1
    return frame


def test_a_clean_table_has_no_cluster_columns(events):
    assert not {"cluster_id", "n_sources", "is_canonical"} & set(events.columns)
    validate(events)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda frame: frame.drop(columns="is_canonical"), "Unexpected columns"),
        (lambda frame: frame.assign(is_canonical=False), "exactly one canonical"),
        (lambda frame: frame.assign(n_sources=2), "n_sources differs"),
        (lambda frame: frame.assign(cluster_id="eodi:none"), "not the event_id"),
        (without_cluster_id, "Rows without cluster_id"),
        (merge_two_rows_of_one_source, "A cluster has two rows of one source"),
    ],
)
def test_validate_published_rejects(events, change, message):
    validate_published(clustered(events))
    with pytest.raises(ValueError, match=message):
        validate_published(change(clustered(events)))


def test_european_states_equal_the_list_of_decision_record_0002():
    record = (ROOT / "docs" / "decisions" / "0002-schema-v2.md").read_text()
    section = record.split("### European list")[1].split("- Ukraine")[0]
    codes = re.search(r"ISO codes:(.*?)\.\n", section, re.DOTALL).group(1)
    assert EUROPEAN_STATES == set(codes.split())
    assert len(EUROPEAN_STATES) == 43
