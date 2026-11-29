"""Rows of the source with no aircraft: the table leaves them out."""

import io
import json
import re
from datetime import date, timedelta

import pandas as pd
import pyarrow.parquet as pq
import pytest
from test_stanford import DAY, FIXTURE, fetcher, month_table, seed
from test_stanford_quality import DAYS, LAST, quality_rows, run_day
from test_stanford_quality import store as quality_store

from tracker import cli, clock, quality, stanford
from tracker.errors import UserError
from tracker.store import LocalBackend, Store

pytestmark = pytest.mark.disable_socket

store = quality_store

IN_AREA_ZERO = (
    b'"lowQualityCount":0,"totalAircraftCount":35',
    b'"lowQualityCount":0,"totalAircraftCount":0',
)
OUT_OF_AREA_ZERO = (
    b'"lowQualityCount":2,"totalAircraftCount":39',
    b'"lowQualityCount":0,"totalAircraftCount":0',
)
ZERO_CELL = "8439a3bffffffff"


@pytest.fixture
def command_store(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACKER_STORE", "local")
    monkeypatch.setenv("TRACKER_STORE_DIR", str(tmp_path / "store"))
    summary = tmp_path / "summary.md"
    monkeypatch.setenv(quality.SUMMARY_VAR, str(summary))
    now = pd.Timestamp("2026-11-24 04:17:00", tz="UTC")
    monkeypatch.setattr(clock, "utc_now", lambda: now)
    return Store(LocalBackend(tmp_path / "store")), summary


def name_of(day: date) -> str:
    return stanford.payload_name(day)


def some_zero() -> bytes:
    """The fixture with one cell in the area and one outside it at 0 aircraft."""
    return FIXTURE.replace(*IN_AREA_ZERO).replace(*OUT_OF_AREA_ZERO)


def all_zero() -> bytes:
    """The fixture with every row at 0 aircraft."""
    document = json.loads(FIXTURE)
    for row in document["data"]:
        row["lowQualityCount"] = row["totalAircraftCount"] = 0
    return json.dumps(document).encode()


def listed_days(text: str) -> list[str]:
    return re.findall(r"^- \d{4}-\d{2}-\d{2}: \d+$", text, re.MULTILINE)


def in_area_rows() -> int:
    return len(stanford.reduce_day(DAY, FIXTURE).table)


def test_a_day_with_rows_of_no_aircraft_gives_the_other_rows_and_keeps_its_payload(
    store,
):
    day = LAST + timedelta(days=1)
    seed(store, {day: some_zero()})

    table, left_out = stanford.context_table(stanford.decoded_files(store))

    on_day = table[table["day"] == day]
    assert ZERO_CELL not in set(on_day["h3_index"])
    assert len(on_day) == in_area_rows() - 1
    assert on_day["h3_index"].tolist() == [
        cell
        for cell in stanford.reduce_day(DAY, FIXTURE).table["h3_index"]
        if cell != ZERO_CELL
    ]
    assert left_out == {day: 1}
    stanford.write_months(store, {stanford.month_of(day)})
    stored = stanford.decoded_files(store, {stanford.month_of(day)})
    assert stored[name_of(day)] == some_zero()


def test_a_day_of_rows_of_no_aircraft_gives_no_row_and_its_month_file_is_written(
    command_store,
):
    held, _ = command_store
    empty_day = DAYS[-1] + timedelta(days=1)
    seed(held, {day: FIXTURE for day in DAYS} | {empty_day: all_zero()})
    month_name = stanford.month_of(empty_day)

    written = stanford.write_months(held, {month_name})

    month = month_table(held, month_name)
    assert written == [stanford.month_path(month_name)]
    assert empty_day not in set(month["day"])
    assert set(month["day"]) == set(DAYS)
    assert len(month) == in_area_rows() * len(DAYS)


def test_the_newest_day_of_rows_of_no_aircraft_is_the_latest_event_date(
    store, monkeypatch
):
    empty_day = LAST + timedelta(days=1)
    served = {day: FIXTURE for day in DAYS} | {empty_day: all_zero()}

    run_day(store, monkeypatch, 1, served)

    row = quality_rows(store).iloc[-1]
    assert row["latest_event_date"] == str(empty_day)
    assert row["rows"] == in_area_rows() * len(DAYS)
    new_day = stanford.new_day_stored_at(store)
    assert new_day == clock.utc_now()
    assert pd.isna(row["cause"])


@pytest.mark.parametrize(
    ("replacement", "stops"),
    [
        (b'"lowQualityCount":3,"totalAircraftCount":0', True),
        (b'"lowQualityCount":0,"totalAircraftCount":0', False),
    ],
)
def test_a_row_with_no_aircraft_stops_the_table_only_with_low_quality_aircraft(
    replacement, stops
):
    file = FIXTURE.replace(IN_AREA_ZERO[0], replacement)
    files = {name_of(DAY): file}
    if stops:
        with pytest.raises(UserError, match=f"{DAY} cell {ZERO_CELL}"):
            stanford.context_table(files)
    else:
        assert stanford.context_table(files).left_out == {DAY: 1}


def test_a_month_of_days_with_no_row_has_the_column_types_of_another_month(store):
    empty_day = date(2026, 12, 3)
    seed(store, {empty_day: all_zero()})

    stanford.write_months(store, {"2026-12"})

    path = stanford.month_path("2026-12")
    assert month_table(store, "2026-12").empty
    other = store.backend.read(stanford.month_path(stanford.month_of(LAST)))
    empty = store.backend.read(path)
    assert pq.read_schema(io.BytesIO(empty)).types == (
        pq.read_schema(io.BytesIO(other)).types
    )
    assert "2026-12" not in stanford.months_without_file(store)


def test_a_month_with_rows_keeps_the_bytes_that_the_write_without_schema_gave(
    command_store,
):
    held, _ = command_store
    seed(held, {day: FIXTURE for day in DAYS})
    month_name = stanford.month_of(LAST)

    stanford.write_months(held, {month_name})

    table, _ = stanford.context_table(stanford.decoded_files(held, {month_name}))
    before = io.BytesIO()
    table.to_parquet(before, index=False)
    assert not table.empty
    assert held.backend.read(stanford.month_path(month_name)) == before.getvalue()


def test_the_ingest_lists_the_day_with_rows_of_no_aircraft(command_store, monkeypatch):
    held, summary = command_store
    seed(held, {day: FIXTURE for day in DAYS})
    zero_day = DAYS[-2]
    served = {day: FIXTURE for day in DAYS} | {zero_day: some_zero()}
    monkeypatch.setattr(
        stanford, "fetch_days", lambda requested, **_: fetcher(served)(requested)
    )

    cli.main(["ingest", "stanford"])

    text = summary.read_text()
    assert listed_days(text) == [f"- {zero_day}: 1"]


def test_the_rebuild_gives_the_same_table_with_or_without_a_source(command_store):
    held, summary = command_store
    zero_day = DAYS[3]
    seed(held, {day: FIXTURE for day in DAYS} | {zero_day: some_zero()})
    month = stanford.month_path(stanford.month_of(LAST))

    cli.main(["rebuild", "stanford"])
    first = held.backend.read(month)
    text = summary.read_text()
    (held.backend.root / month).unlink()
    summary.unlink()
    cli.main(["rebuild"])

    assert listed_days(text) == [f"- {zero_day}: 1"]
    assert held.backend.read(month) == first
    assert listed_days(summary.read_text()) == [f"- {zero_day}: 1"]


def test_the_history_lists_the_day_with_rows_of_no_aircraft(command_store, monkeypatch):
    held, summary = command_store
    first_stored = date(2022, 7, 20)
    seed(held, {first_stored: FIXTURE})
    zero_day = date(2022, 3, 1)
    days = {first_stored - timedelta(days=n): FIXTURE for n in range(1, 200)}
    days[zero_day] = some_zero()
    monkeypatch.setattr(
        stanford, "fetch_days", lambda requested, **_: fetcher(days)(requested)
    )

    cli.main(["history"])

    text = summary.read_text()
    assert listed_days(text) == [f"- {zero_day}: 1"]
