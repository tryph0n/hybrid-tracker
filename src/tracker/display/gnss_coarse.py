"""The larger cells of the GNSS interference layer, summed from the small ones.

Zoomed out, the map draws cells of about 120 km (H3 resolution 3) in place of the
cells of about 45 km (resolution 4). The published layer holds the small cells
only, so the app sums them with the table that `scripts/make_gnss_cells.py`
writes. The sums are the counts of the small cells added: the share of a larger
cell comes from these sums and is never an average of the shares, which would
give a cell with 3 aircraft-hours the weight of one with 100,000. The levels and
the mark of a larger cell come from `gnss_look.cell_levels` on the sums, the same
rule as for a small cell. The module has no Streamlit code and no plotly code.
"""

import functools

import numpy as np
import numpy.typing as npt
import pandas as pd

from tracker import gnss_cells

COLUMNS = ["low_quality_count", "total_aircraft_count"]
"""The two counts of a cell, the columns that are summed."""


@functools.cache
def coarse_of() -> npt.NDArray[np.int32]:
    """The id of the larger cell of each small cell, by the id of the small cell."""
    return np.asarray(gnss_cells.read_table()["coarse_of"], dtype=np.int32)


def coarse_count() -> int:
    """The number of larger cells: each has a small cell, so the highest id gives it."""
    return int(coarse_of().max()) + 1


def coarse_rows(
    rows: pd.DataFrame, parents: npt.NDArray[np.int32] | None = None
) -> pd.DataFrame:
    """The rows of the larger cells: the counts of their small cells, added.

    Args:
        rows: The rows of the small cells with data, with `cell_id` and the two
            counts (`COLUMNS`), one row for each cell.
        parents: The id of the larger cell of each small cell; the table of the
            shapes by default.

    Returns:
        The rows of the larger cells that have aircraft-hours, with `cell_id`
        (the id of the cell in the larger shapes file), in the order of the ids,
        and the two counts as `int64`.
    """
    parents = coarse_of() if parents is None else parents
    parent = parents[rows["cell_id"].to_numpy()]
    size = int(parents.max()) + 1 if len(parents) else 0
    sums = {
        column: np.bincount(parent, weights=rows[column].to_numpy(), minlength=size)
        for column in COLUMNS
    }
    total = sums["total_aircraft_count"]
    keep = np.flatnonzero(total)
    return pd.DataFrame(
        {"cell_id": keep.astype(np.int32)}
        | {
            column: np.rint(values[keep]).astype(np.int64)
            for column, values in sums.items()
        }
    )


def larger_around(
    rows: pd.DataFrame,
    larger: pd.DataFrame,
    parents: npt.NDArray[np.int32] | None = None,
) -> pd.DataFrame:
    """The two counts of the larger cell around each small cell.

    Args:
        rows: The rows of the small cells with data, as for `coarse_rows`.
        larger: The result of `coarse_rows` for these rows.
        parents: The id of the larger cell of each small cell; the table of the
            shapes by default.

    Returns:
        The two counts (`COLUMNS`) of the larger cell, one row for each row of
        `rows`, in the same order.
    """
    parents = coarse_of() if parents is None else parents
    around = parents[rows["cell_id"].to_numpy()]
    return larger.set_index("cell_id").loc[around, COLUMNS].reset_index(drop=True)
