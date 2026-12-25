from datetime import date

import h3
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from tracker import clock
from tracker.errors import UserError
from tracker.layout import GNSS_LAYER_FILE
from tracker.pipeline import gnss_layer
from tracker.sources import stanford

TODAY = date(2026, 12, 23)
PARIS = "841fb47ffffffff"
WARSAW = "841f535ffffffff"


def write_month(folder, month, rows):
    """A month file of the table from (day, cell, low, total) rows."""
    table = pa.table(
        {
            "day": pa.array([row[0] for row in rows], pa.date32()),
            "h3_index": pa.array([row[1] for row in rows], pa.large_string()),
            "low_quality_count": pa.array([row[2] for row in rows], pa.int64()),
            "total_aircraft_count": pa.array([row[3] for row in rows], pa.int64()),
            "low_quality_percent": pa.array(
                [row[2] / row[3] * 100 for row in rows], pa.float64()
            ),
        },
        schema=stanford.MONTH_SCHEMA,
    )
    folder.mkdir(exist_ok=True)
    pq.write_table(table, folder / f"{month}.parquet")


def rows_of(table):
    return {(row["period"], row["h3_index"]): row for row in table.to_pylist()}


def test_the_share_of_a_cell_is_the_sum_of_its_low_counts_over_the_sum_of_its_totals(
    tmp_path,
):
    write_month(
        tmp_path,
        "2026-12",
        [
            (date(2026, 12, 10), PARIS, 1, 2),
            (date(2026, 12, 11), PARIS, 99, 998),
            (date(2026, 12, 11), WARSAW, 3, 4),
        ],
    )

    rows = rows_of(gnss_layer.layer(tmp_path, TODAY))

    assert rows[("30d", PARIS)]["low_quality_percent"] == pytest.approx(10.0)
    assert rows[("30d", WARSAW)]["low_quality_percent"] == pytest.approx(75.0)


def test_the_share_over_a_period_that_spans_two_months_is_that_of_their_rows_together(
    tmp_path,
):
    write_month(tmp_path, "2026-11", [(date(2026, 11, 30), PARIS, 1, 2)])
    write_month(tmp_path, "2026-12", [(date(2026, 12, 1), PARIS, 99, 998)])

    rows = rows_of(gnss_layer.layer(tmp_path, TODAY))

    row = rows[("30d", PARIS)]
    assert row["low_quality_percent"] == pytest.approx(10.0)
    assert (row["first_day"], row["last_day"]) == (
        date(2026, 11, 30),
        date(2026, 12, 1),
    )


def test_each_period_gives_the_first_and_last_day_of_the_days_that_it_counts(tmp_path):
    write_month(
        tmp_path,
        "2026-10",
        [(date(2026, 10, 1), PARIS, 1, 10), (date(2026, 10, 30), PARIS, 1, 10)],
    )
    write_month(tmp_path, "2026-12", [(date(2026, 12, 21), PARIS, 1, 10)])

    rows = rows_of(gnss_layer.layer(tmp_path, TODAY))

    days = {
        period: (rows[(period, PARIS)]["first_day"], rows[(period, PARIS)]["last_day"])
        for period in ("all", "12m", "90d", "30d")
    }
    assert days == {
        "all": (date(2026, 10, 1), date(2026, 12, 21)),
        "12m": (date(2026, 10, 1), date(2026, 12, 21)),
        "90d": (date(2026, 10, 1), date(2026, 12, 21)),
        "30d": (date(2026, 12, 21), date(2026, 12, 21)),
    }


def test_a_day_on_the_first_day_of_a_period_is_in_it_and_the_day_before_is_not(
    tmp_path,
):
    write_month(
        tmp_path,
        "2026-11",
        [(date(2026, 11, 23), PARIS, 1, 2), (date(2026, 11, 24), WARSAW, 1, 2)],
    )

    rows = rows_of(gnss_layer.layer(tmp_path, TODAY))

    assert ("30d", PARIS) not in rows
    assert ("30d", WARSAW) in rows
    assert ("90d", PARIS) in rows


def test_a_period_with_no_day_of_data_has_no_row_and_the_others_stay(tmp_path):
    write_month(tmp_path, "2026-01", [(date(2026, 1, 5), PARIS, 1, 2)])

    table = gnss_layer.layer(tmp_path, TODAY)

    assert sorted({row["period"] for row in table.to_pylist()}) == ["12m", "all"]


def test_a_run_with_no_month_file_gives_the_columns_and_no_row(tmp_path):
    assert gnss_layer.layer(None, TODAY).equals(gnss_layer.SCHEMA.empty_table())
    assert gnss_layer.layer(tmp_path, TODAY).num_rows == 0


def test_each_cell_is_a_valid_resolution_4_cell(tmp_path):
    write_month(tmp_path, "2026-12", [(date(2026, 12, 10), PARIS, 1, 2)])

    cell = gnss_layer.layer(tmp_path, TODAY).to_pylist()[0]["h3_index"]

    assert h3.is_valid_cell(cell)
    assert h3.get_resolution(cell) == 4


def test_the_counts_and_the_days_with_data_are_sums_over_the_days_of_the_period(
    tmp_path,
):
    write_month(
        tmp_path,
        "2026-11",
        [
            (date(2026, 11, 20), PARIS, 5, 50),
            (date(2026, 11, 30), PARIS, 1, 2),
            (date(2026, 11, 30), WARSAW, 2, 3),
        ],
    )
    write_month(
        tmp_path,
        "2026-12",
        [(date(2026, 12, 1), PARIS, 99, 998), (date(2026, 12, 3), PARIS, 4, 5)],
    )

    table = gnss_layer.layer(tmp_path, TODAY)
    rows = rows_of(table)

    assert "boundary" not in table.column_names
    counts = {
        key: (
            row["low_quality_count"],
            row["total_aircraft_count"],
            row["days_with_data"],
        )
        for key, row in rows.items()
        if key[0] in ("30d", "90d")
    }
    assert counts == {
        ("30d", PARIS): (104, 1005, 3),
        ("30d", WARSAW): (2, 3, 1),
        ("90d", PARIS): (109, 1055, 4),
        ("90d", WARSAW): (2, 3, 1),
    }


def test_the_written_file_has_the_columns_and_types_that_the_check_reads(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(clock, "utc_today", lambda: pd.Timestamp(TODAY))
    write_month(tmp_path / "months", "2026-12", [(date(2026, 12, 10), PARIS, 1, 2)])

    gnss_layer.export(tmp_path, tmp_path / "months")

    assert pq.read_schema(tmp_path / GNSS_LAYER_FILE).names == [
        "period",
        "first_day",
        "last_day",
        "h3_index",
        "low_quality_percent",
        "low_quality_count",
        "total_aircraft_count",
        "days_with_data",
    ]
    assert pq.read_table(tmp_path / GNSS_LAYER_FILE).num_rows == 4
    gnss_layer.check(tmp_path)


def test_a_layer_file_with_other_columns_fails_the_check(tmp_path):
    pq.write_table(pa.table({"period": ["all"]}), tmp_path / GNSS_LAYER_FILE)

    with pytest.raises(UserError, match="gnss_layer.parquet breaks its schema"):
        gnss_layer.check(tmp_path)


def test_a_layer_file_with_a_cell_that_has_no_shape_fails_the_check_and_names_it(
    tmp_path,
):
    outside = h3.latlng_to_cell(-30.0, 140.0, 4)
    write_month(
        tmp_path / "months",
        "2026-12",
        [(date(2026, 12, 10), PARIS, 1, 2), (date(2026, 12, 10), outside, 1, 2)],
    )
    pq.write_table(
        gnss_layer.layer(tmp_path / "months", TODAY), tmp_path / GNSS_LAYER_FILE
    )

    with pytest.raises(UserError, match=outside):
        gnss_layer.check(tmp_path)
