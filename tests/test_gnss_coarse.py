"""The sums of the larger GNSS cells and the table that gives them."""

import json

import h3
import numpy as np
import pandas as pd

from tracker import gnss_cells
from tracker.display import gnss_coarse, gnss_look
from tracker.paths import STATIC_DIR

TABLE = gnss_cells.read_table()
# Larger cell 0 holds the small cells 0, 1 and 2; larger cell 1 holds 3 and 4.
PARENTS = np.array([0, 0, 0, 1, 1], dtype=np.int32)


def rows(*cells: tuple[int, int, int]) -> pd.DataFrame:
    columns = ["cell_id", *gnss_coarse.COLUMNS]
    return pd.DataFrame(cells, columns=columns, dtype="int64")


def test_each_small_cell_has_one_larger_cell_and_each_larger_cell_has_a_shape():
    coarse_shapes = json.loads((STATIC_DIR / TABLE["coarse_file"]).read_text())
    cells, coarse = TABLE["cells"], TABLE["coarse_cells"]
    assert len(TABLE["coarse_of"]) == len(cells)
    assert [shape["id"] for shape in coarse_shapes["features"]] == list(
        range(len(coarse))
    )
    assert [coarse[i] for i in TABLE["coarse_of"]] == [
        h3.cell_to_parent(cell, 3) for cell in cells
    ]
    assert set(TABLE["coarse_of"]) == set(range(len(coarse)))


def test_a_larger_cell_adds_the_counts_of_its_small_cells_so_its_share_is_not_an_average():
    # Shares 100% (3 of 3) and 0.1% (100 of 100,000): the average is 50%, the sum 0.1%.
    result = gnss_coarse.coarse_rows(
        rows((0, 3, 3), (1, 100, 100_000), (3, 5, 50)), PARENTS
    )
    assert result.to_dict("list") == {
        "cell_id": [0, 1],
        "low_quality_count": [103, 5],
        "total_aircraft_count": [100_003, 50],
    }
    codes, _ = gnss_look.cell_levels(
        result["low_quality_count"], result["total_aircraft_count"]
    )
    assert [gnss_look.LEVELS[code] for code in codes] == ["low", "high"]


def test_a_larger_cell_with_ten_aircraft_hours_in_all_gets_the_mark_and_one_with_eleven_does_not():
    ten = gnss_coarse.coarse_rows(rows((0, 1, 5), (1, 1, 5)), PARENTS)
    eleven = gnss_coarse.coarse_rows(rows((0, 1, 5), (1, 1, 6)), PARENTS)
    marks = [
        gnss_look.cell_levels(r["low_quality_count"], r["total_aircraft_count"])[1][0]
        for r in (ten, eleven)
    ]
    assert marks == [True, False]


def test_a_larger_cell_with_no_small_cell_with_data_has_no_row():
    result = gnss_coarse.coarse_rows(rows((3, 1, 2)), PARENTS)
    assert result["cell_id"].tolist() == [1]
    assert gnss_coarse.coarse_rows(rows(), PARENTS).empty
