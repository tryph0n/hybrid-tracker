"""The rules of tracker.schema.validate on the stored-format samples."""

import re
from datetime import date

import pandas as pd
import pytest
from conftest import ROOT, read_all_events

from app.filter_query import categories_of
from tracker.schema import (
    CATEGORIES,
    CATEGORY_DOMAINS,
    COARSE_PRECISIONS,
    COLUMNS,
    DATE_PRECISIONS,
    DOMAINS,
    EUROPEAN_STATES,
    PERIOD_END,
    PRECISION_COVERS,
    code_list,
    last_covered_day,
    last_covered_days,
    make_event_id,
    read_csv,
    validate,
    validate_published,
)


@pytest.fixture
def events(sample_data_dir) -> pd.DataFrame:
    return read_all_events()


def test_samples_are_valid(events):
    validate(events)
    validate_published(clustered(events))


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
        (duplicate_id, "Duplicate event_id"),
        (unknown_category, "Unknown category"),
        (bad_date, "doesn't match format"),
        (lat_without_lon, "both set or both empty"),
        (lat_out_of_range, "lat out of range"),
        (lon_out_of_range, "lon out of range"),
        (set_countries("de"), r"Invalid countries values: \['de'\]"),
        (set_countries("DE,FR"), r"Invalid countries values: \['DE,FR'\]"),
        (
            set_cells(category="arson"),
            r"category not in domain: \[\('arson', 'air'\)\]",
        ),
        (
            set_cells(actors="Russia", attribution="assessed"),
            r"Invalid actors values: \['Russia'\]",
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


def campaign_end_date(events):
    return set_cells(end_date=events["date"].iloc[0])(events)


@pytest.mark.parametrize(
    "change",
    [
        set_cells(drone_presence="confirmed"),
        set_cells(drone_presence=""),
        set_cells(drone_presence=None),
        set_cells(countries="DE;PL"),
        campaign_end_date,
        set_cells(geo_precision="region", countries=""),
        set_cells(lat=90.0, lon=180.0),
    ],
    ids=[
        "one drone presence",
        "empty drone presence",
        "missing drone presence",
        "several countries",
        "campaign end date",
        "region with no country",
        "coordinates at the limits",
    ],
)
def test_validate_accepts(events, change):
    validate(change(events))


def test_read_csv_keeps_the_namibia_code(tmp_path):
    row = (
        "eodi:X,eodi,2025-01-01,,day,NA,Windhoek,,,place,other,unclassified,x,"
        "Title,confirmed,,,,none,,https://e\n"
    )
    path = tmp_path / "eodi.csv"
    path.write_text(",".join(COLUMNS) + "\n" + row, encoding="utf-8")
    events = read_csv(path)
    assert events.loc[0, "countries"] == "NA"
    assert pd.isna(events.loc[0, "lat"])


def test_every_category_has_one_domain_of_the_list():
    assert sorted(CATEGORY_DOMAINS) == sorted(CATEGORIES)
    assert set(CATEGORY_DOMAINS.values()) == set(DOMAINS)


def test_the_filter_lists_the_undetermined_cyber_category_under_cyber():
    assert "undetermined_cyber_event" in categories_of(["cyber"])
    assert "undetermined_cyber_event" not in categories_of(["air", "other"])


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


@pytest.mark.parametrize(
    ("change", "message"),
    [
        pytest.param(
            lambda frame: frame.drop(columns="is_canonical"),
            "Unexpected columns",
            id="missing column",
        ),
        pytest.param(
            lambda frame: frame.assign(is_canonical=False),
            "exactly one canonical",
            id="no canonical row",
        ),
        pytest.param(
            lambda frame: frame.assign(n_sources=2),
            "n_sources differs",
            id="wrong n_sources",
        ),
        pytest.param(
            lambda frame: frame.assign(cluster_id="eodi:none"),
            "not the event_id",
            id="cluster of another event",
        ),
        pytest.param(without_cluster_id, "Rows without cluster_id", id="no cluster_id"),
        pytest.param(
            lambda frame: frame.assign(subcategory=""),
            "subcategory holds an empty text",
            id="empty text in a null-when-empty column",
        ),
        pytest.param(
            merge_two_rows_of_one_source,
            "A cluster has two rows of one source",
            id="two rows of one source",
        ),
    ],
)
def test_validate_published_rejects(events, change, message):
    with pytest.raises(ValueError, match=message):
        validate_published(change(clustered(events)))


def test_two_cedb_rows_of_a_cluster_are_one_source(events):
    joined = merge_two_rows_of_one_source(clustered(events.assign(source="cedb")))
    validate_published(joined)

    joined.loc[joined["cluster_id"].duplicated(keep=False), "n_sources"] = 2
    with pytest.raises(ValueError, match="n_sources differs"):
        validate_published(joined)


def test_european_states_equal_the_list_of_decision_record_0002():
    record = (ROOT / "docs" / "decisions" / "0002-schema-v2.md").read_text()
    section = record.split("### European list")[1].split("- Ukraine")[0]
    codes = re.search(r"ISO codes:(.*?)\.\n", section, re.DOTALL).group(1)
    assert EUROPEAN_STATES == set(codes.split())


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        pytest.param("FR;DE", ["FR", "DE"], id="two codes keep their order"),
        pytest.param("FR;;DE", ["FR", "DE"], id="empty code dropped"),
        pytest.param("", [], id="empty string"),
        pytest.param(float("nan"), [], id="nan"),
        pytest.param(None, [], id="none"),
    ],
)
def test_code_list(cell, expected):
    assert code_list(cell) == expected


LAST_COVERED = [
    pytest.param("2024-03-15", "day", "2024-03-15", id="day"),
    pytest.param("2024-03-15", "approximate", "2024-03-15", id="approximate"),
    pytest.param("2024-02-01", "month", "2024-02-29", id="month-of-29-days"),
    pytest.param("2024-01-01", "year", "2024-12-31", id="year"),
]


@pytest.mark.parametrize(("day", "precision", "expected"), LAST_COVERED)
def test_last_covered_day_ends_a_month_or_year_date_on_the_last_day_of_its_period(
    day, precision, expected
):
    assert last_covered_day(date.fromisoformat(day), precision) == date.fromisoformat(
        expected
    )


def test_last_covered_days_gives_the_same_days_for_a_column():
    days, precisions, expected = zip(*(p.values for p in LAST_COVERED), strict=True)
    result = last_covered_days(
        pd.Series(pd.to_datetime(list(days))), pd.Series(list(precisions))
    )
    assert result.dt.strftime("%Y-%m-%d").tolist() == list(expected)


def test_the_precision_rules_agree_with_the_date_precisions():
    assert list(PRECISION_COVERS) == DATE_PRECISIONS
    assert list(PERIOD_END) == COARSE_PRECISIONS
