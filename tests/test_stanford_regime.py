"""The class of each day and the change days of the Stanford month files."""

import io
from datetime import date, timedelta

import brotli
import pandas as pd
import pytest
from stanford_helpers import FIXTURE, URL
from store_helpers import RecordingBackend

from tracker.layout import month_path
from tracker.sources import stanford
from tracker.store import Store

pytestmark = pytest.mark.disable_socket

END = date(2026, 8, 5)
"""The newest stored day of the tests: the 7 newest are 2026-07-30 to 2026-08-05."""


def new_store(tmp_path) -> Store:
    return Store(RecordingBackend(tmp_path / "store"))


def store_days(store: Store, days: list[date]) -> None:
    """Keep the raw payloads of `days`, as stored days."""
    for day in days:
        payload = stanford.make_payload(day, URL, 200, brotli.compress(FIXTURE), "br")
        store.save(payload)


def put_months(store: Store, cells: dict[date, tuple[int, int]]) -> None:
    """Write the month files: each day gets (all cells, cells with a total of 1)."""
    frames = []
    for day, (total, small) in cells.items():
        counts = [1] * small + [7] * (total - small)
        frames.append(
            pd.DataFrame(
                {
                    "day": [day] * total,
                    "h3_index": [f"c{n}" for n in range(total)],
                    "low_quality_count": 0,
                    "total_aircraft_count": counts,
                    "low_quality_percent": 0.0,
                }
            )
        )
    table = pd.concat(frames, ignore_index=True)
    files = {}
    for month in sorted({stanford.month_of(day) for day in cells}):
        part = table[[stanford.month_of(day) == month for day in table["day"]]]
        buffer = io.BytesIO()
        part.to_parquet(buffer, index=False)
        files[month_path(stanford.SOURCE, month)] = buffer.getvalue()
    store.backend.commit(files, "test")


def window(end: date = END, n: int = 10) -> list[date]:
    return [end - timedelta(days=k) for k in range(n - 1, -1, -1)]


@pytest.fixture
def store(tmp_path) -> Store:
    return new_store(tmp_path)


def test_a_cell_is_small_at_a_total_of_2_and_not_at_3(store):
    day = date(2026, 8, 5)
    buffer = io.BytesIO()
    pd.DataFrame(
        {"day": [day] * 5, "total_aircraft_count": [1, 2, 3, 4, 30]}
    ).to_parquet(buffer, index=False)
    store.backend.commit(
        {month_path(stanford.SOURCE, "2026-08"): buffer.getvalue()}, "t"
    )

    assert stanford.day_counts(store, ["2026-08", "2026-07"]) == {
        day: stanford.DayCounts(5, 2)
    }


@pytest.mark.parametrize(
    ("cells", "small", "expected"),
    [
        pytest.param(100, 1, True, id="exactly-1-percent"),
        pytest.param(101, 1, False, id="just-under-1-percent"),
        pytest.param(100, 0, False, id="none"),
    ],
)
def test_a_day_has_small_totals_from_exactly_one_percent(cells, small, expected):
    assert stanford.DayCounts(cells, small).small_totals is expected


def test_the_one_percent_limit_holds_on_month_files(store):
    days = window()
    store_days(store, days)
    cells = {day: (100, 0) for day in days[:-1]}
    cells[days[-1]] = (100, 1)
    put_months(store, cells)
    [change] = stanford.regime_changes(store)
    assert change.day == days[-1]

    cells[days[-1]] = (101, 1)
    put_months(store, cells)
    assert stanford.regime_changes(store) == []


@pytest.mark.parametrize(
    ("before", "after"),
    [
        pytest.param((200, 0), (210, 30), id="to-small-totals"),
        pytest.param((200, 30), (210, 0), id="to-no-small-totals"),
    ],
)
def test_a_change_in_each_direction_gives_its_day_and_the_counts_of_both_days(
    store, before, after
):
    days = window()
    store_days(store, days)
    cells = {day: before for day in days[:6]} | {day: after for day in days[6:]}
    put_months(store, cells)

    assert stanford.regime_changes(store) == [
        stanford.RegimeChange(
            days[6],
            days[5],
            stanford.DayCounts(*after),
            stanford.DayCounts(*before),
        )
    ]


def test_each_change_among_the_seven_days_is_listed_in_day_order(store):
    days = window()
    store_days(store, days)
    shape = [(200, 0)] * 4 + [(200, 20)] * 2 + [(200, 0)] * 4
    put_months(store, dict(zip(days, shape, strict=True)))

    assert [change.day for change in stanford.regime_changes(store)] == [
        days[4],
        days[6],
    ]


def test_the_day_before_is_the_previous_day_with_rows_across_gaps_and_empty_days(
    store,
):
    days = window()
    store_days(store, days)
    full = {day: (200, 0) for day in days[:5]} | {day: (200, 20) for day in days[7:]}
    put_months(store, full)
    plain = stanford.regime_changes(store)

    # days[5] and days[6] are stored and have no row; days[3] is missing.
    gaps = {day: counts for day, counts in full.items() if day != days[3]}
    put_months(store, gaps)

    assert plain[0].day == days[7]
    assert plain[0].previous_day == days[4]
    assert stanford.regime_changes(store) == plain


def test_the_day_before_comes_from_the_month_before_the_seven_days(store):
    days = [date(2026, 8, 5) - timedelta(days=k) for k in range(9, -1, -1)]
    last_july = date(2026, 7, 28)
    store_days(store, [last_july, *days[3:]])
    put_months(
        store,
        {last_july: (200, 0)} | {day: (200, 20) for day in days[3:]},
    )

    [change] = stanford.regime_changes(store)

    assert change.day == days[3]
    assert change.previous_day == last_july


def test_a_change_older_than_the_seven_newest_days_gives_nothing(store):
    days = window()
    store_days(store, days)
    shape = [(200, 0)] * 2 + [(200, 20)] * 8
    put_months(store, dict(zip(days, shape, strict=True)))
    assert stanford.regime_changes(store) == []


@pytest.mark.parametrize("stored", [0, 1])
def test_a_store_with_no_month_file_gives_no_change(store, stored):
    store_days(store, window(n=stored))
    assert stanford.regime_changes(store) == []


def test_one_day_with_rows_only_gives_no_change(store):
    days = window()
    store_days(store, days)
    put_months(store, {days[-1]: (200, 20)})
    assert stanford.regime_changes(store) == []
