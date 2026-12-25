"""The GNSS interference layer file: the share of each cell over each period.

The app draws the layer on a small free instance, so it reads this file and no
month file of the table. The file has one row per period and cell: the share
of aircraft-hours with low navigation quality over the days of the period, the
first and last day with data in the period, the two sums behind the share and
the number of days with a row for the cell. The shapes of the cells are in a
static file of the app (`scripts/make_gnss_cells.py`), not in this file.

The share of a cell is the sum of its `low_quality_count` over the sum of its
`total_aircraft_count` (times 100, as `low_quality_percent` of the month files),
not the mean of the daily percentages. The month files are read one at a time
and summed per cell, so the whole table is never held in memory. The check of
the written file fails when a cell has no shape.
"""

import logging
from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from tracker import clock, gnss_cells
from tracker.errors import UserError
from tracker.layout import GNSS_LAYER_FILE
from tracker.periods import PERIODS, first_day

logger = logging.getLogger(__name__)

SCHEMA = pa.schema(
    [
        ("period", pa.string()),
        ("first_day", pa.date32()),
        ("last_day", pa.date32()),
        ("h3_index", pa.string()),
        ("low_quality_percent", pa.float64()),
        ("low_quality_count", pa.int64()),
        ("total_aircraft_count", pa.int64()),
        ("days_with_data", pa.int64()),
    ]
)
"""The columns of the file."""

READ = ["day", "h3_index", "low_quality_count", "total_aircraft_count"]
COUNTS = ["low_quality_count", "total_aircraft_count"]
DAYS = "days_with_data"


class Window:
    """The sums of the cells over the days of one period, month file by month file."""

    def __init__(self, start: date | None, end: date) -> None:
        self.start = start
        self.end = end
        self.sums = pd.DataFrame(
            {column: pd.Series(dtype="int64") for column in [*COUNTS, DAYS]}
        ).rename_axis("h3_index")
        self.days: tuple[date, date] | None = None

    def add(self, month: pa.Table) -> None:
        """Add the rows of one month file that are in the period."""
        keep = pc.less_equal(month["day"], pa.scalar(self.end, pa.date32()))
        if self.start is not None:
            keep = pc.and_(
                keep, pc.greater_equal(month["day"], pa.scalar(self.start, pa.date32()))
            )
        rows = month.filter(keep)
        if rows.num_rows == 0:
            return
        found = pc.min_max(rows["day"]).as_py()
        low, high = found["min"], found["max"]
        self.days = (
            (low, high)
            if self.days is None
            else (min(self.days[0], low), max(self.days[1], high))
        )
        added = (
            rows.group_by("h3_index")
            .aggregate([*((column, "sum") for column in COUNTS), ("day", "count")])
            .to_pandas()
            .rename(
                columns={
                    **{f"{column}_sum": column for column in COUNTS},
                    "day_count": DAYS,
                }
            )
            .set_index("h3_index")
        )
        self.sums = self.sums.add(added, fill_value=0).astype("int64")


def month_files(folder: Path) -> list[Path]:
    """The month files of a folder, oldest first (the names sort as the months)."""
    return sorted(folder.glob("*.parquet"))


def layer(folder: Path | None, today: date) -> pa.Table:
    """The layer table of the month files in `folder`, for each period.

    Args:
        folder: The folder of the month files, or `None` when there is none.
        today: The UTC day of the run, where each period ends.

    Returns:
        A table with the columns of `SCHEMA`: one row per period and cell, the
        periods in the order of `PERIODS`, the cells in order. A period with no
        day of data has no row, and a run with no month file gives no row.
    """
    windows = {
        name: Window(first_day(days, today), today) for name, days in PERIODS.items()
    }
    for path in month_files(folder) if folder is not None else []:
        month = pq.read_table(path, columns=READ)
        for window in windows.values():
            window.add(month)
        del month
    parts = []
    for name, window in windows.items():
        if window.days is None:
            continue
        sums = window.sums.sort_index()
        parts.append(
            pa.table(
                {
                    "period": [name] * len(sums),
                    "first_day": [window.days[0]] * len(sums),
                    "last_day": [window.days[1]] * len(sums),
                    "h3_index": list(sums.index),
                    "low_quality_percent": list(
                        sums["low_quality_count"] / sums["total_aircraft_count"] * 100
                    ),
                    **{column: list(sums[column]) for column in [*COUNTS, DAYS]},
                },
                schema=SCHEMA,
            )
        )
    return pa.concat_tables(parts) if parts else SCHEMA.empty_table()


def export(folder: Path, month_folder: Path | None) -> None:
    """Write the layer file to `folder` from the month files of `month_folder`."""
    table = layer(month_folder, clock.utc_today().date())
    pq.write_table(table, folder / GNSS_LAYER_FILE, compression="zstd")
    logger.info("%s: %d rows", GNSS_LAYER_FILE, table.num_rows)


def check(folder: Path) -> None:
    """Check the written layer file against its schema and the shapes file.

    plotly.js draws nothing for a cell with no shape and gives no error, so the
    run stops here, before the publish.

    Raises:
        UserError: The columns or their types differ from `SCHEMA`, or a cell
            is not in the shapes file.
    """
    schema = pq.read_schema(folder / GNSS_LAYER_FILE)
    if schema.remove_metadata() != SCHEMA:
        raise UserError(f"{GNSS_LAYER_FILE} breaks its schema: {schema.names}")
    cells = pq.read_table(folder / GNSS_LAYER_FILE, columns=["h3_index"])["h3_index"]
    missing = sorted(set(cells.unique().to_pylist()) - gnss_cells.cell_ids().keys())
    if missing:
        raise UserError(
            f"{GNSS_LAYER_FILE} has {len(missing)} cells that are not in the "
            f"shapes file, for example {', '.join(missing[:5])}"
        )
